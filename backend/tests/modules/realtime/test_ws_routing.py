"""Role-based routing over a real relay and Redis: each user gets their own orders only."""

import json
from datetime import datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dispatch.geo import CourierGeo
from app.modules.orders import attention, state_machine
from app.modules.orders.models import OrderStatus
from app.modules.orders.outbox import ORDER_EVENTS_CHANNEL
from app.modules.orders.state_machine import Actor
from app.modules.platform_settings.models import DEFAULT_VALUES
from app.modules.realtime.schemas import DIRECT_CHANNEL
from tests.modules.dispatch.helpers import (
    accepted_order,
    assign_through_offer,
    later,
    put_on_shift,
    run,
)
from tests.modules.orders.helpers import (
    REASON,
    Parties,
    confirm_paid,
    event_rows,
    insert_order,
)
from tests.modules.realtime.conftest import Connect, relay

S = OrderStatus
OFFER_TIMEOUT = int(str(DEFAULT_VALUES["courier_offer_timeout_sec"]))


async def test_customer_a_never_receives_customer_b_events(
    db_session: AsyncSession, redis: Redis, parties: Parties, other: Parties, connect: Connect
) -> None:
    async with connect(parties.customer) as mine, connect(other.customer) as theirs:
        order = await insert_order(db_session, parties.customer, parties.merchant)
        await confirm_paid(db_session, [order.id])
        assert await relay(db_session, redis) == 2

        created, paid = await mine.events(2)
        await theirs.assert_silent()

    rows = await event_rows(db_session, order.id)
    assert [created["event_id"], paid["event_id"]] == [str(row.id) for row in rows]
    assert created["type"] == paid["type"] == "order.updated"
    assert paid["data"] == {
        "order_id": str(order.id),
        "short_code": order.short_code,
        "status": "payment_confirmed",
        "dispatch_status": order.dispatch_status.value,
        "version": rows[1].payload["version"],
        "event": "order.status_changed",
    }
    assert paid["ts"] is not None


async def test_merchant_staff_get_their_merchant_orders_once_paid(
    db_session: AsyncSession, redis: Redis, parties: Parties, other: Parties, connect: Connect
) -> None:
    async with connect(parties.owner) as merchant, connect(other.owner) as other_merchant:
        unpaid = await insert_order(db_session, parties.customer, parties.merchant)
        await state_machine.transition(
            db_session, unpaid.id, S.CANCELLED, Actor.from_user(parties.customer), reason=REASON
        )
        await relay(db_session, redis)
        # Created and cancelled before payment: the merchant never sees the order.
        await merchant.assert_silent()

        order = await insert_order(db_session, parties.customer, parties.merchant)
        await confirm_paid(db_session, [order.id])
        await relay(db_session, redis)

        paid = await merchant.receive_event()
        await merchant.assert_silent()
        await other_merchant.assert_silent()

    assert paid["data"]["order_id"] == str(order.id)
    assert paid["data"]["status"] == "payment_confirmed"


async def test_courier_gets_offers_and_their_withdrawal_and_nobody_else_does(
    db_session: AsyncSession,
    redis: Redis,
    geo: CourierGeo,
    now: datetime,
    parties: Parties,
    other: Parties,
    connect: Connect,
) -> None:
    order = await accepted_order(db_session, parties)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    async with (
        connect(parties.courier_user) as courier,
        connect(other.courier_user) as bystander,
        connect(parties.customer) as customer,
    ):
        await relay(db_session, redis)
        await customer.events(3)  # created, payment_confirmed, accepted
        await courier.assert_silent()

        offer = (await run(db_session, geo, order.id, now)).offer
        assert offer is not None
        await relay(db_session, redis)
        offered = await courier.receive_event()

        await run(db_session, geo, order.id, later(now, OFFER_TIMEOUT + 1))
        await relay(db_session, redis)
        revoked = await courier.receive_event()

        await bystander.assert_silent()
        await customer.assert_silent()

    assert offered["type"] == "offer.new"
    assert offered["data"] == {
        "offer_id": str(offer.id),
        "order_id": str(order.id),
        "short_code": order.short_code,
        "expires_at": offer.expires_at.isoformat(),
    }
    assert revoked["type"] == "offer.revoked"
    assert revoked["data"] == {
        "offer_id": str(offer.id),
        "order_id": str(order.id),
        "reason": "expired",
    }


async def test_assigned_courier_follows_the_order(
    db_session: AsyncSession,
    redis: Redis,
    geo: CourierGeo,
    now: datetime,
    parties: Parties,
    connect: Connect,
) -> None:
    order = await accepted_order(db_session, parties)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    await relay(db_session, redis)
    async with connect(parties.courier_user) as courier, connect(parties.customer) as customer:
        await assign_through_offer(
            db_session, geo, order.id, parties.courier, parties.courier_user, now
        )
        await state_machine.transition(
            db_session, order.id, S.PREPARING, Actor.from_user(parties.owner)
        )
        await relay(db_session, redis)

        offered, assigned, preparing = await courier.events(3)
        customer_assigned, customer_preparing = await customer.events(2)

    assert offered["type"] == "offer.new"
    assert assigned["type"] == "order.updated"
    assert assigned["data"]["event"] == "order.courier_assigned"
    assert preparing["data"]["status"] == "preparing"
    assert customer_assigned["event_id"] == assigned["event_id"]
    assert customer_preparing["event_id"] == preparing["event_id"]


async def test_admin_gets_every_order_event_and_nobody_else_gets_admin_only_ones(
    db_session: AsyncSession,
    redis: Redis,
    now: datetime,
    parties: Parties,
    other: Parties,
    connect: Connect,
) -> None:
    async with connect(parties.admin) as admin, connect(parties.customer) as customer:
        # Subscriptions come from the role; a client cannot ask for more.
        await customer.send_json({"type": "subscribe", "topics": ["admin"]})
        mine = await insert_order(db_session, parties.customer, parties.merchant)
        theirs = await insert_order(db_session, other.customer, other.merchant)
        await attention.flag(db_session, mine, "NO_COURIER_FOUND", Actor.system(), now, {})
        await relay(db_session, redis)

        seen = await admin.events(3)
        customer_seen = await customer.receive_event()
        await customer.assert_silent()  # the attention flag is for admins only

    assert [e["data"]["order_id"] for e in seen] == [str(mine.id), str(theirs.id), str(mine.id)]
    assert seen[2]["data"]["event"] == "order.needs_attention"
    assert customer_seen["data"]["order_id"] == str(mine.id)


async def test_redelivered_event_keeps_its_event_id(
    db_session: AsyncSession, redis: Redis, parties: Parties, connect: Connect
) -> None:
    """The relay is at-least-once: a repeat carries the same event_id for clients to drop."""
    order = await insert_order(db_session, parties.customer, parties.merchant)
    (row,) = await event_rows(db_session, order.id)
    async with connect(parties.customer) as ws:
        await relay(db_session, redis)
        await redis.publish(ORDER_EVENTS_CHANNEL, json.dumps(row.payload))

        first, again = await ws.events(2)

    assert first == again
    assert first["event_id"] == str(row.id)


async def test_malformed_messages_are_skipped(
    db_session: AsyncSession, redis: Redis, parties: Parties, connect: Connect
) -> None:
    async with connect(parties.customer) as ws:
        await redis.publish(ORDER_EVENTS_CHANNEL, "not json")
        await redis.publish(ORDER_EVENTS_CHANNEL, '{"event_type": "order.created"}')
        await redis.publish(DIRECT_CHANNEL, '{"topics": ["admin"], "message": {"type": "nope"}}')
        order = await insert_order(db_session, parties.customer, parties.merchant)
        await relay(db_session, redis)

        event = await ws.receive_event()

    assert event["data"]["order_id"] == str(order.id)
