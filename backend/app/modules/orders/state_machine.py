"""The only code that changes ``orders.status``.

Every change goes through ``transition``, which in the caller's transaction:

1. refuses a missing reason for ``cancelled``, ``rejected`` and ``failed``
   (422 ``REASON_REQUIRED``);
2. locks the order row (``SELECT ... FOR UPDATE``), so two actors changing the
   same order run one after the other and the second sees the first's result
   (404 ``ORDER_NOT_FOUND`` if it does not exist);
3. checks that the actor is party to the order (403 ``FORBIDDEN``): the
   customer who placed it, staff of its merchant, its assigned courier; admins
   and the system always are;
4. checks ``TRANSITIONS`` for the current status, the requested one and the
   actor's role (409 ``INVALID_TRANSITION`` with the statuses this actor may
   move the order to in ``details.allowed_next_statuses``);
5. checks the courier guards: ``courier_assigned`` and ``picked_up`` need an
   assigned courier (409 ``COURIER_NOT_ASSIGNED``);
6. sets the status (and ``cancel_reason`` for the three final failures);
   the ORM increments ``version``;
7. inserts an ``order_status_history`` row and an ``order_events`` outbox row,
   which ``app.modules.orders.outbox`` publishes after the commit;
8. for a move to ``payment_confirmed``, schedules the merchant accept timeout
   (``app.modules.orders.accept_timeout``), queued after the commit;
9. for a move to ``accepted`` of an order without a courier, starts the
   courier search (``app.modules.dispatch.start``): ``dispatch_status``
   becomes ``searching`` in the same UPDATE and the engine is queued after
   the commit;
10. for a move to a final status, releases the assigned courier
    (``couriers.current_order_count``);
11. for a move to ``delivered``, writes the order's ledger entries
    (``app.modules.ledger.service.record_delivery``): merchant, courier and
    platform are credited in the same transaction as the status change.

``record_created`` writes the same history and outbox rows for a new order;
``record_event`` writes an outbox event that is not a status change (courier
offered, assigned or arrived, offer revoked, order flagged for an admin,
refund requested); ``app.modules.orders.event_types`` lists them all.

The courier search runs alongside the merchant's preparation and is tracked
in ``orders.courier_id`` and ``orders.dispatch_status``, which the dispatch
module sets directly. A courier assigned while the order is ``accepted`` or
``preparing`` leaves ``status`` alone; the merchant then moves the order to
``ready_for_pickup`` and the courier straight to ``picked_up``. A courier
assigned once the order is ``ready_for_pickup`` moves it to
``courier_assigned``; if that courier drops out, the order goes back to
``ready_for_pickup``.

``tests/modules/orders/test_status_writes.py`` fails if any other code
writes ``Order.status``.
"""

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final, Self

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Forbidden
from app.db.ids import uuid7
from app.modules.couriers import repository as couriers_repository
from app.modules.dispatch import start as dispatch_start
from app.modules.ledger import service as ledger
from app.modules.orders import accept_timeout, event_types, outbox, repository
from app.modules.orders.errors import (
    CourierNotAssigned,
    InvalidTransition,
    OrderNotFound,
    ReasonRequired,
)
from app.modules.orders.models import (
    ActorRole,
    DispatchStatus,
    Order,
    OrderEvent,
    OrderStatus,
    OrderStatusHistory,
)
from app.modules.users.models import User, UserRole

S = OrderStatus
CUSTOMER, MERCHANT, COURIER, ADMIN, SYSTEM = (
    ActorRole.CUSTOMER,
    ActorRole.MERCHANT,
    ActorRole.COURIER,
    ActorRole.ADMIN,
    ActorRole.SYSTEM,
)


def _roles(*roles: ActorRole) -> frozenset[ActorRole]:
    return frozenset(roles)


# {from_status: {to_status: roles allowed to make that move}}. A pair that is
# not listed is never allowed. The final statuses have no way out.
TRANSITIONS: Final[Mapping[OrderStatus, Mapping[OrderStatus, frozenset[ActorRole]]]] = {
    S.PENDING_PAYMENT: {
        S.PAYMENT_CONFIRMED: _roles(SYSTEM, ADMIN),  # payment callback, manual reconciliation
        S.CANCELLED: _roles(CUSTOMER, SYSTEM, ADMIN),  # SYSTEM: payment window expired
        S.FAILED: _roles(SYSTEM, ADMIN),  # payment failed
    },
    S.PAYMENT_CONFIRMED: {
        S.ACCEPTED: _roles(MERCHANT),
        S.REJECTED: _roles(MERCHANT, SYSTEM),  # SYSTEM: the merchant did not answer in time
        S.CANCELLED: _roles(CUSTOMER, ADMIN),  # the customer only until the merchant accepts
        S.FAILED: _roles(SYSTEM, ADMIN),
    },
    S.ACCEPTED: {
        S.PREPARING: _roles(MERCHANT),
        S.CANCELLED: _roles(MERCHANT, ADMIN),
        S.FAILED: _roles(SYSTEM, ADMIN),
    },
    S.PREPARING: {
        S.READY_FOR_PICKUP: _roles(MERCHANT),
        S.CANCELLED: _roles(MERCHANT, ADMIN),
        S.FAILED: _roles(SYSTEM, ADMIN),
    },
    S.READY_FOR_PICKUP: {
        S.COURIER_ASSIGNED: _roles(SYSTEM, ADMIN),  # dispatch found a courier after prep ended
        S.PICKED_UP: _roles(COURIER),  # the courier was assigned during prep
        S.CANCELLED: _roles(ADMIN),
        S.FAILED: _roles(SYSTEM, ADMIN),
    },
    S.COURIER_ASSIGNED: {
        S.PICKED_UP: _roles(COURIER),
        S.READY_FOR_PICKUP: _roles(SYSTEM, ADMIN),  # the courier dropped out: search again
        S.CANCELLED: _roles(ADMIN),
        S.FAILED: _roles(SYSTEM, ADMIN),
    },
    S.PICKED_UP: {
        S.ON_THE_WAY: _roles(COURIER),
        S.FAILED: _roles(COURIER, SYSTEM, ADMIN),
    },
    S.ON_THE_WAY: {
        S.DELIVERED: _roles(COURIER, ADMIN),
        S.FAILED: _roles(COURIER, SYSTEM, ADMIN),
    },
    S.DELIVERED: {},
    S.CANCELLED: {},
    S.REJECTED: {},
    S.FAILED: {},
}

FINAL_STATUSES: Final = frozenset(status for status, moves in TRANSITIONS.items() if not moves)
REASON_REQUIRED_STATUSES: Final = frozenset({S.CANCELLED, S.REJECTED, S.FAILED})
# Moves that need orders.courier_id set by dispatch.
COURIER_REQUIRED_STATUSES: Final = frozenset({S.COURIER_ASSIGNED, S.PICKED_UP})

EVENT_ORDER_CREATED = event_types.ORDER_CREATED
EVENT_STATUS_CHANGED = event_types.STATUS_CHANGED

_USER_ACTOR_ROLES: Final[Mapping[UserRole, ActorRole]] = {
    UserRole.CUSTOMER: CUSTOMER,
    UserRole.MERCHANT_OWNER: MERCHANT,
    UserRole.MERCHANT_STAFF: MERCHANT,
    UserRole.COURIER: COURIER,
    UserRole.ADMIN: ADMIN,
}


@dataclass(frozen=True)
class Actor:
    """Who asks for a status change: a user in a role, or the platform (``system``)."""

    role: ActorRole
    user_id: uuid.UUID | None

    def __post_init__(self) -> None:
        if (self.role == SYSTEM) != (self.user_id is None):
            raise ValueError("the system actor has no user; every other actor has one")

    @classmethod
    def from_user(cls, user: User) -> Self:
        return cls(role=_USER_ACTOR_ROLES[user.role], user_id=user.id)

    @classmethod
    def system(cls) -> Self:
        return cls(role=SYSTEM, user_id=None)


def allowed_next_statuses(current: OrderStatus, role: ActorRole) -> list[OrderStatus]:
    """The statuses ``role`` may move an order in ``current`` to, in lifecycle order."""
    moves = TRANSITIONS[current]
    return [status for status in OrderStatus if role in moves.get(status, frozenset())]


def is_allowed(current: OrderStatus, target: OrderStatus, role: ActorRole) -> bool:
    return role in TRANSITIONS[current].get(target, frozenset())


async def _check_party(session: AsyncSession, order: Order, actor: Actor) -> None:
    """403 unless the actor has a part in this order."""
    match actor.role:
        case ActorRole.ADMIN | ActorRole.SYSTEM:
            return
        case ActorRole.CUSTOMER:
            allowed = order.customer_id == actor.user_id
        case ActorRole.MERCHANT:
            allowed = actor.user_id is not None and await repository.is_merchant_staff(
                session, order.merchant_id, actor.user_id
            )
        case ActorRole.COURIER:
            allowed = (
                order.courier_id is not None
                and await repository.courier_user_id(session, order.courier_id) == actor.user_id
            )
    if not allowed:
        raise Forbidden()


def _event_payload(
    event_id: uuid.UUID, event_type: str, order: Order, history: OrderStatusHistory
) -> dict[str, Any]:
    return {
        "event_id": str(event_id),
        "event_type": event_type,
        "order_id": str(order.id),
        "short_code": order.short_code,
        "checkout_group_id": str(order.checkout_group_id),
        "customer_id": str(order.customer_id),
        "merchant_id": str(order.merchant_id),
        "courier_id": str(order.courier_id) if order.courier_id else None,
        "dispatch_status": order.dispatch_status.value,
        "from_status": history.from_status.value if history.from_status else None,
        "to_status": history.to_status.value,
        "actor_role": history.actor_role.value,
        "actor_user_id": str(history.actor_user_id) if history.actor_user_id else None,
        "reason": history.reason,
        "meta": history.meta,
        "version": order.version,
        "occurred_at": history.created_at.isoformat(),
    }


async def _record(
    session: AsyncSession,
    order: Order,
    event_type: str,
    from_status: OrderStatus | None,
    actor: Actor,
    reason: str | None,
    meta: Mapping[str, Any] | None,
) -> OrderStatusHistory:
    history = await repository.add_history(
        session,
        OrderStatusHistory(
            order_id=order.id,
            from_status=from_status,
            to_status=order.status,
            actor_user_id=actor.user_id,
            actor_role=actor.role,
            reason=reason,
            meta=dict(meta or {}),
        ),
    )
    event_id = uuid7()
    await repository.add_event(
        session,
        OrderEvent(
            id=event_id,
            order_id=order.id,
            event_type=event_type,
            payload=_event_payload(event_id, event_type, order, history),
        ),
    )
    outbox.mark_pending(session)
    return history


async def record_event(
    session: AsyncSession,
    order: Order,
    event_type: str,
    actor: Actor,
    meta: Mapping[str, Any] | None = None,
) -> None:
    """Write an outbox event about ``order`` that is not a status change.

    The payload has the same order fields as a status change, ``status`` for
    the current status and no ``from_status`` / ``to_status``. The order must
    be flushed.
    """
    event_id = uuid7()
    payload = {
        "event_id": str(event_id),
        "event_type": event_type,
        "order_id": str(order.id),
        "short_code": order.short_code,
        "checkout_group_id": str(order.checkout_group_id),
        "customer_id": str(order.customer_id),
        "merchant_id": str(order.merchant_id),
        "courier_id": str(order.courier_id) if order.courier_id else None,
        "dispatch_status": order.dispatch_status.value,
        "status": order.status.value,
        "actor_role": actor.role.value,
        "actor_user_id": str(actor.user_id) if actor.user_id else None,
        "meta": dict(meta or {}),
        "version": order.version,
        "occurred_at": datetime.now(UTC).isoformat(),
    }
    await repository.add_event(
        session,
        OrderEvent(id=event_id, order_id=order.id, event_type=event_type, payload=payload),
    )
    outbox.mark_pending(session)


async def record_offers_revoked(
    session: AsyncSession,
    order: Order,
    offers: Sequence[tuple[uuid.UUID, uuid.UUID]],
    reason: str,
    actor: Actor,
) -> None:
    """One ``order.offer_revoked`` per (offer id, courier id) that ended without an answer.

    ``reason`` is ``event_types.REVOKED_EXPIRED`` or ``REVOKED_WITHDRAWN``.
    """
    for offer_id, courier_id in offers:
        await record_event(
            session,
            order,
            event_types.OFFER_REVOKED,
            actor,
            {"offer_id": str(offer_id), "offered_courier_id": str(courier_id), "reason": reason},
        )


async def record_created(session: AsyncSession, order: Order, actor: Actor) -> None:
    """Write the creation entry (``from_status`` null) and ``order.created`` for a new order.

    The order must be flushed and still in its initial status.
    """
    if order.status != S.PENDING_PAYMENT:
        raise ValueError("new orders start in pending_payment")
    await _record(session, order, EVENT_ORDER_CREATED, None, actor, None, None)


def _clean_reason(target: OrderStatus, reason: str | None) -> str | None:
    reason = reason.strip() if reason else None
    if target in REASON_REQUIRED_STATUSES and not reason:
        raise ReasonRequired(details={"requested_status": target.value})
    return reason


async def transition(
    session: AsyncSession,
    order_id: uuid.UUID,
    to_status: OrderStatus,
    actor: Actor,
    reason: str | None = None,
    meta: Mapping[str, Any] | None = None,
    extra_changes: Callable[[Order], None] | None = None,
) -> Order:
    """Move the order to ``to_status`` as ``actor``, in the caller's transaction.

    The row stays locked until the caller commits or rolls back. Returns the
    updated order. ``meta`` (JSON-serialisable) is stored with the history row
    and sent with the event, e.g. a payment reference.

    ``extra_changes`` sets other columns of the locked order once the move is
    allowed, written in the same UPDATE as the status (it cannot change the
    status). Use it instead of a second UPDATE afterwards: Postgres re-checks
    the foreign keys of a row the transaction itself wrote, which takes
    ``FOR KEY SHARE`` on the order's checkout group and deadlocks with a
    payment or timeout holding that group (group, payment, order lock order).
    """
    reason = _clean_reason(to_status, reason)
    order = await repository.lock_order(session, order_id)
    if order is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    await _check_party(session, order, actor)

    current = order.status
    if not is_allowed(current, to_status, actor.role):
        raise InvalidTransition(
            details={
                "current_status": current.value,
                "requested_status": to_status.value,
                "allowed_next_statuses": [
                    s.value for s in allowed_next_statuses(current, actor.role)
                ],
            }
        )
    if extra_changes is not None:
        extra_changes(order)
    # After extra_changes: dispatch assigns the courier and moves the order in one UPDATE.
    if to_status in COURIER_REQUIRED_STATUSES and (
        order.courier_id is None or order.dispatch_status != DispatchStatus.ASSIGNED
    ):
        raise CourierNotAssigned()
    # Only an order without a courier needs a search.
    starts_dispatch = to_status == S.ACCEPTED and order.courier_id is None
    if starts_dispatch:
        dispatch_start.mark_searching(order)
    order.status = to_status
    if to_status in REASON_REQUIRED_STATUSES:
        order.cancel_reason = reason
    await repository.save(session)  # UPDATE ... WHERE version = n; version becomes n + 1
    await _record(session, order, EVENT_STATUS_CHANGED, current, actor, reason, meta)
    if to_status == S.PAYMENT_CONFIRMED:
        await accept_timeout.schedule(session, order.id)
    elif starts_dispatch:
        await dispatch_start.start(session, order.id, datetime.now(UTC))
    elif to_status in FINAL_STATUSES and order.courier_id is not None:
        await couriers_repository.adjust_order_count(session, order.courier_id, -1)
    if to_status == S.DELIVERED:
        await ledger.record_delivery(session, order)
    return order
