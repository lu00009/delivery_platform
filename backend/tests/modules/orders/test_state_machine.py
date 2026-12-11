"""``state_machine.transition``: every pair of statuses, tried by every role.

Each pair runs every role's attempt in its own savepoint, rolled back after,
so all roles see the order in the same ``from`` status.
"""

import itertools

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.errors import Forbidden
from app.db.ids import uuid7
from app.modules.couriers.models import CourierStatus
from app.modules.merchants.models import MerchantStaff, MerchantStaffRole
from app.modules.orders import state_machine
from app.modules.orders.errors import (
    CourierNotAssigned,
    InvalidTransition,
    OrderNotFound,
    ReasonRequired,
)
from app.modules.orders.models import ActorRole, DispatchStatus, Order, OrderEvent, OrderStatus
from app.modules.orders.state_machine import (
    FINAL_STATUSES,
    REASON_REQUIRED_STATUSES,
    TRANSITIONS,
    Actor,
    transition,
)
from app.modules.users.models import UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import insert_merchant
from tests.modules.couriers.helpers import insert_courier
from tests.modules.orders.helpers import (
    REASON,
    Parties,
    advance,
    event_rows,
    history_rows,
    insert_order,
    insert_parties,
)

S = OrderStatus
ALL_PAIRS = list(itertools.product(OrderStatus, OrderStatus))


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
async def order(db_session: AsyncSession, parties: Parties) -> Order:
    """A placed order whose courier dispatch has already assigned."""
    return await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )


# ---------------------------------------------------------------------------
# The table


def test_the_table_covers_every_status() -> None:
    assert set(TRANSITIONS) == set(OrderStatus)
    for moves in TRANSITIONS.values():
        assert moves.keys() <= set(OrderStatus)
        assert all(roles for roles in moves.values())


def test_final_statuses_have_no_way_out() -> None:
    assert {S.DELIVERED, S.CANCELLED, S.REJECTED, S.FAILED} == FINAL_STATUSES


def test_every_status_is_reachable_from_pending_payment() -> None:
    reached = {S.PENDING_PAYMENT}
    frontier = [S.PENDING_PAYMENT]
    while frontier:
        for nxt in TRANSITIONS[frontier.pop()]:
            if nxt not in reached:
                reached.add(nxt)
                frontier.append(nxt)
    assert reached == set(OrderStatus)


def test_customer_may_cancel_only_before_the_merchant_accepts() -> None:
    may_cancel = {
        status
        for status in OrderStatus
        if state_machine.is_allowed(status, S.CANCELLED, ActorRole.CUSTOMER)
    }
    assert may_cancel == {S.PENDING_PAYMENT, S.PAYMENT_CONFIRMED}


def test_customers_can_do_nothing_but_cancel() -> None:
    for moves in TRANSITIONS.values():
        for target, roles in moves.items():
            if ActorRole.CUSTOMER in roles:
                assert target == S.CANCELLED


# ---------------------------------------------------------------------------
# Every pair, every role


@pytest.mark.parametrize(("current", "target"), ALL_PAIRS, ids=[f"{a}->{b}" for a, b in ALL_PAIRS])
async def test_transition(
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    current: OrderStatus,
    target: OrderStatus,
) -> None:
    order_id = order.id  # a rolled-back savepoint expires ``order``
    await advance(db_session, parties, order_id, current)
    history_before = len(await history_rows(db_session, order_id))
    events_before = len(await event_rows(db_session, order_id))
    version_before = (await db_session.get_one(Order, order_id)).version

    for role in ActorRole:
        actor = parties.actor(role)
        savepoint = await db_session.begin_nested()
        try:
            if state_machine.is_allowed(current, target, role):
                changed = await transition(
                    db_session, order_id, target, actor, reason=REASON, meta={"role": role.value}
                )
                assert changed.status == target
                assert changed.version == version_before + 1
                if target in REASON_REQUIRED_STATUSES:
                    assert changed.cancel_reason == REASON

                history = await history_rows(db_session, order_id)
                assert len(history) == history_before + 1
                last = history[-1]
                assert (last.from_status, last.to_status) == (current, target)
                assert (last.actor_role, last.actor_user_id) == (role, actor.user_id)
                assert last.reason == REASON
                assert last.meta == {"role": role.value}

                events = await event_rows(db_session, order_id)
                assert len(events) == events_before + 1
                payload = events[-1].payload
                assert events[-1].event_type == "order.status_changed"
                assert events[-1].processed_at is None
                assert payload["event_id"] == str(events[-1].id)
                assert (payload["from_status"], payload["to_status"]) == (current, target)
                assert payload["actor_role"] == role
                assert payload["version"] == version_before + 1
            else:
                with pytest.raises(InvalidTransition) as raised:
                    await transition(db_session, order_id, target, actor, reason=REASON)
                assert raised.value.http_status == 409
                assert raised.value.details == {
                    "current_status": current.value,
                    "requested_status": target.value,
                    "allowed_next_statuses": [
                        s.value for s in state_machine.allowed_next_statuses(current, role)
                    ],
                }
                unchanged = await db_session.get_one(Order, order_id)
                assert unchanged.status == current
                assert len(await history_rows(db_session, order_id)) == history_before
        finally:
            await savepoint.rollback()


# ---------------------------------------------------------------------------
# Checks around the table


@pytest.mark.parametrize("target", sorted(REASON_REQUIRED_STATUSES))
@pytest.mark.parametrize("reason", [None, "", "   "])
async def test_reason_is_required_to_end_an_order_badly(
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    target: OrderStatus,
    reason: str | None,
) -> None:
    with pytest.raises(ReasonRequired) as raised:
        await transition(db_session, order.id, target, Actor.system(), reason=reason)
    assert raised.value.http_status == 422
    assert raised.value.details == {"requested_status": target.value}


async def test_reason_is_stored_stripped(
    db_session: AsyncSession, parties: Parties, order: Order
) -> None:
    changed = await transition(
        db_session, order.id, S.CANCELLED, parties.actor(ActorRole.CUSTOMER), reason="  Too slow  "
    )
    assert changed.cancel_reason == "Too slow"
    assert (await history_rows(db_session, order.id))[-1].reason == "Too slow"


async def test_reason_is_optional_elsewhere(
    db_session: AsyncSession, parties: Parties, order: Order
) -> None:
    changed = await transition(db_session, order.id, S.PAYMENT_CONFIRMED, Actor.system())
    assert changed.cancel_reason is None
    assert (await history_rows(db_session, order.id))[-1].reason is None


async def test_unknown_order_is_not_found(db_session: AsyncSession) -> None:
    with pytest.raises(OrderNotFound) as raised:
        await transition(db_session, uuid7(), S.PAYMENT_CONFIRMED, Actor.system())
    assert raised.value.http_status == 404


async def test_another_customer_is_forbidden(
    db_session: AsyncSession, user_factory: UserFactory, order: Order
) -> None:
    stranger = await user_factory(role=UserRole.CUSTOMER)
    with pytest.raises(Forbidden):
        await transition(db_session, order.id, S.CANCELLED, Actor.from_user(stranger), REASON)


async def test_staff_of_another_merchant_is_forbidden(
    db_session: AsyncSession, user_factory: UserFactory, parties: Parties, order: Order
) -> None:
    await advance(db_session, parties, order.id, S.PAYMENT_CONFIRMED)
    other_owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    await insert_merchant(db_session, other_owner, name="Other shop")
    with pytest.raises(Forbidden):
        await transition(db_session, order.id, S.ACCEPTED, Actor.from_user(other_owner))


async def test_another_courier_is_forbidden(
    db_session: AsyncSession, user_factory: UserFactory, parties: Parties, order: Order
) -> None:
    await advance(db_session, parties, order.id, S.COURIER_ASSIGNED)
    other_user = await user_factory(role=UserRole.COURIER)
    await insert_courier(
        db_session, other_user, status=CourierStatus.APPROVED, with_documents=False
    )
    with pytest.raises(Forbidden):
        await transition(db_session, order.id, S.PICKED_UP, Actor.from_user(other_user))


async def test_courier_is_forbidden_before_one_is_assigned(
    db_session: AsyncSession, parties: Parties
) -> None:
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, order.id, S.READY_FOR_PICKUP)
    with pytest.raises(Forbidden):
        await transition(db_session, order.id, S.PICKED_UP, parties.actor(ActorRole.COURIER))


async def test_courier_assigned_needs_an_assigned_courier(
    db_session: AsyncSession, parties: Parties
) -> None:
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, order.id, S.READY_FOR_PICKUP)
    with pytest.raises(CourierNotAssigned) as raised:
        await transition(db_session, order.id, S.COURIER_ASSIGNED, Actor.system())
    assert raised.value.http_status == 409


async def test_the_courier_search_runs_alongside_preparation(
    db_session: AsyncSession, parties: Parties
) -> None:
    """A courier assigned during prep leaves the status alone and picks up straight from ready."""
    order = await insert_order(db_session, parties.customer, parties.merchant)
    await advance(db_session, parties, order.id, S.PREPARING)
    await insert_order(db_session, parties.customer, parties.merchant)  # unrelated noise
    assigned = await db_session.get_one(Order, order.id)
    assigned.courier_id = parties.courier.id  # what dispatch does; status is untouched
    assigned.dispatch_status = DispatchStatus.ASSIGNED
    await db_session.flush()

    for target, role in [
        (S.READY_FOR_PICKUP, ActorRole.MERCHANT),
        (S.PICKED_UP, ActorRole.COURIER),
        (S.ON_THE_WAY, ActorRole.COURIER),
        (S.DELIVERED, ActorRole.COURIER),
    ]:
        await transition(db_session, order.id, target, parties.actor(role))

    statuses = [h.to_status for h in await history_rows(db_session, order.id)]
    assert statuses == [
        S.PENDING_PAYMENT,
        S.PAYMENT_CONFIRMED,
        S.ACCEPTED,
        S.PREPARING,
        S.READY_FOR_PICKUP,
        S.PICKED_UP,
        S.ON_THE_WAY,
        S.DELIVERED,
    ]


async def test_creation_is_recorded(
    db_session: AsyncSession, parties: Parties, order: Order
) -> None:
    (created,) = await history_rows(db_session, order.id)
    assert created.from_status is None
    assert created.to_status == S.PENDING_PAYMENT
    assert (created.actor_role, created.actor_user_id) == (ActorRole.CUSTOMER, parties.customer.id)
    (event,) = await event_rows(db_session, order.id)
    assert event.event_type == "order.created"
    assert event.payload["from_status"] is None
    assert event.payload["to_status"] == "pending_payment"
    assert event.payload["version"] == 1


async def test_record_created_refuses_an_order_past_creation(
    db_session: AsyncSession, parties: Parties, order: Order
) -> None:
    moved = await advance(db_session, parties, order.id, S.PAYMENT_CONFIRMED)
    with pytest.raises(ValueError, match="pending_payment"):
        await state_machine.record_created(db_session, moved, Actor.system())


def test_system_actor_has_no_user_and_others_need_one() -> None:
    with pytest.raises(ValueError, match="system"):
        Actor(role=ActorRole.SYSTEM, user_id=uuid7())
    with pytest.raises(ValueError, match="system"):
        Actor(role=ActorRole.ADMIN, user_id=None)


async def test_merchant_staff_act_as_merchant(
    db_session: AsyncSession, user_factory: UserFactory, parties: Parties, order: Order
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    db_session.add(
        MerchantStaff(
            merchant_id=parties.merchant.id, user_id=staff.id, role=MerchantStaffRole.STAFF
        )
    )
    await db_session.flush()
    await advance(db_session, parties, order.id, S.PAYMENT_CONFIRMED)

    await transition(db_session, order.id, S.ACCEPTED, Actor.from_user(staff))

    last = (await history_rows(db_session, order.id))[-1]
    assert (last.actor_role, last.actor_user_id) == (ActorRole.MERCHANT, staff.id)


async def test_events_are_written_unprocessed_and_in_order(
    db_session: AsyncSession, parties: Parties, order: Order
) -> None:
    await advance(db_session, parties, order.id, S.PREPARING)
    events = (
        await db_session.scalars(
            select(OrderEvent).where(OrderEvent.order_id == order.id).order_by(OrderEvent.id)
        )
    ).all()
    assert [e.payload["to_status"] for e in events] == [
        "pending_payment",
        "payment_confirmed",
        "accepted",
        "preparing",
    ]
    assert [e.payload["version"] for e in events] == [1, 2, 3, 4]
    assert all(e.processed_at is None for e in events)


async def test_transition_asks_for_a_relay_after_commit(
    db_sessionmaker: async_sessionmaker[AsyncSession],
    parties: Parties,
    order: Order,
    relay_requests: list[None],
) -> None:
    async with db_sessionmaker() as session:
        await transition(session, order.id, S.PAYMENT_CONFIRMED, Actor.system())
        assert relay_requests == []
        await session.commit()
    assert len(relay_requests) == 1

    async with db_sessionmaker() as session:
        await transition(session, order.id, S.ACCEPTED, parties.actor(ActorRole.MERCHANT))
        await session.rollback()
        await session.commit()  # nothing left to commit: no request
    assert len(relay_requests) == 1
