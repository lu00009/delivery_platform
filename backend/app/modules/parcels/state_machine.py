"""The parcel lifecycle: the one place a parcel's status changes, like orders' state machine.

``transition`` locks the parcel row, checks the move is allowed for the
actor's role, applies it, writes a ``parcel_status_history`` row and a
``parcel.status_changed`` outbox event in the same transaction, and runs the
move's side effects:

- ``pending_payment`` -> ``searching_courier`` (the payment succeeded): the
  pickup code and the tracking token are made and the courier search starts;
- -> ``picked_up``: the delivery code is made (sent to the recipient);
- -> ``returning``: a new delivery code is made (sent to the sender);
- leaving ``searching_courier`` for a final status: open offers are withdrawn;
- a final status with a courier: the courier's job count goes down;
- -> ``delivered`` / ``returned``: the money is shared (``ledger``).

Refunds and cancellation fees are the services' business (they hold the
payment lock first).

Moves and who may make them::

    pending_payment   -> searching_courier (system), cancelled (sender, system)
    searching_courier -> courier_assigned (system, admin), cancelled (sender)
    courier_assigned  -> courier_at_pickup (courier), searching_courier (admin),
                         cancelled (sender)
    courier_at_pickup -> picked_up, refused_at_pickup (courier),
                         courier_assigned, searching_courier (admin), cancelled (sender)
    picked_up         -> on_the_way (courier, system)
    on_the_way        -> at_dropoff (courier)
    at_dropoff        -> delivered (courier)
    picked_up, on_the_way, at_dropoff -> returning (admin)
    returning         -> returned (courier)
    any non-final     -> failed (admin)
"""

import secrets
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.couriers import repository as couriers_repository
from app.modules.dispatch import repository as dispatch_repository
from app.modules.dispatch import start as dispatch_start
from app.modules.dispatch.models import DeliveryOffer
from app.modules.ledger import service as ledger
from app.modules.orders.models import ActorRole
from app.modules.orders.state_machine import Actor
from app.modules.parcels import codes, event_types, outbox, repository, waits
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.errors import InvalidParcelTransition, ParcelNotFound
from app.modules.parcels.models import (
    CANCEL_REASON_MAX_LENGTH,
    ParcelEvent,
    ParcelOrder,
    ParcelStatus,
    ParcelStatusHistory,
)

S = ParcelStatus
SENDER, COURIER, ADMIN, SYSTEM = (
    ActorRole.CUSTOMER,
    ActorRole.COURIER,
    ActorRole.ADMIN,
    ActorRole.SYSTEM,
)

FINAL_STATUSES: Final = repository.FINAL_STATUSES
# The courier holds the parcel.
CARRYING_STATUSES: Final = frozenset({S.PICKED_UP, S.ON_THE_WAY, S.AT_DROPOFF, S.RETURNING})
# A courier is on the way to (or at) the pickup point.
ASSIGNED_STATUSES: Final = frozenset({S.COURIER_ASSIGNED, S.COURIER_AT_PICKUP})
REVOKED_WITHDRAWN: Final = "withdrawn"
TRACKING_TOKEN_BYTES: Final = 16


def _roles(*roles: ActorRole) -> frozenset[ActorRole]:
    return frozenset(roles)


_ADMIN_FAIL = {S.FAILED: _roles(ADMIN)}
_RETURN = {S.RETURNING: _roles(ADMIN)}

ALLOWED: Final[dict[ParcelStatus, dict[ParcelStatus, frozenset[ActorRole]]]] = {
    S.PENDING_PAYMENT: {
        S.SEARCHING_COURIER: _roles(SYSTEM),
        S.CANCELLED: _roles(SENDER, SYSTEM),
        **_ADMIN_FAIL,
    },
    S.SEARCHING_COURIER: {
        S.COURIER_ASSIGNED: _roles(SYSTEM, ADMIN),
        S.CANCELLED: _roles(SENDER),
        **_ADMIN_FAIL,
    },
    S.COURIER_ASSIGNED: {
        S.COURIER_AT_PICKUP: _roles(COURIER),
        S.SEARCHING_COURIER: _roles(ADMIN),
        S.CANCELLED: _roles(SENDER),
        **_ADMIN_FAIL,
    },
    S.COURIER_AT_PICKUP: {
        S.PICKED_UP: _roles(COURIER),
        S.REFUSED_AT_PICKUP: _roles(COURIER),
        # An admin gives the parcel to another courier, or searches again.
        S.COURIER_ASSIGNED: _roles(ADMIN),
        S.SEARCHING_COURIER: _roles(ADMIN),
        S.CANCELLED: _roles(SENDER),
        **_ADMIN_FAIL,
    },
    S.PICKED_UP: {S.ON_THE_WAY: _roles(COURIER, SYSTEM), **_RETURN, **_ADMIN_FAIL},
    S.ON_THE_WAY: {S.AT_DROPOFF: _roles(COURIER), **_RETURN, **_ADMIN_FAIL},
    S.AT_DROPOFF: {S.DELIVERED: _roles(COURIER), **_RETURN, **_ADMIN_FAIL},
    S.RETURNING: {S.RETURNED: _roles(COURIER), **_ADMIN_FAIL},
}


def allowed_next_statuses(current: ParcelStatus, role: ActorRole) -> list[ParcelStatus]:
    return [target for target, roles in ALLOWED.get(current, {}).items() if role in roles]


def is_allowed(current: ParcelStatus, target: ParcelStatus, role: ActorRole) -> bool:
    return role in ALLOWED.get(current, {}).get(target, frozenset())


# ---------------------------------------------------------------------------
# Outbox events


def _payload(
    parcel: ParcelOrder,
    event_id: uuid.UUID,
    event_type: str,
    actor: Actor,
    meta: Mapping[str, Any] | None,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "event_id": str(event_id),
        "event_type": event_type,
        "parcel_id": str(parcel.id),
        "short_code": parcel.short_code,
        # ``customer_id`` is the sender: the audience notifications call "customer".
        "customer_id": str(parcel.sender_user_id),
        "recipient_user_id": str(parcel.recipient_user_id) if parcel.recipient_user_id else None,
        "courier_id": str(parcel.courier_id) if parcel.courier_id else None,
        "status": parcel.status.value,
        "actor_role": actor.role.value,
        "actor_user_id": str(actor.user_id) if actor.user_id else None,
        "meta": dict(meta or {}),
        "version": parcel.version,
        "occurred_at": datetime.now(UTC).isoformat(),
        **extra,
    }


async def _add_event(session: AsyncSession, parcel: ParcelOrder, payload: dict[str, Any]) -> None:
    await repository.add_event(
        session,
        ParcelEvent(
            id=uuid.UUID(payload["event_id"]),
            parcel_id=parcel.id,
            event_type=payload["event_type"],
            payload=payload,
        ),
    )
    outbox.mark_pending(session)


async def record_event(
    session: AsyncSession,
    parcel: ParcelOrder,
    event_type: str,
    actor: Actor,
    meta: Mapping[str, Any] | None = None,
) -> None:
    """Write an outbox event about ``parcel`` that is not a status change (it must be flushed)."""
    await _add_event(session, parcel, _payload(parcel, uuid7(), event_type, actor, meta))


async def record_offers_revoked(
    session: AsyncSession,
    parcel: ParcelOrder,
    offers: Sequence[tuple[uuid.UUID, uuid.UUID]],
    reason: str,
    actor: Actor,
) -> None:
    for offer_id, courier_id in offers:
        await record_event(
            session,
            parcel,
            event_types.OFFER_REVOKED,
            actor,
            {"offer_id": str(offer_id), "offered_courier_id": str(courier_id), "reason": reason},
        )


# ---------------------------------------------------------------------------
# Attention flag


def set_flag(parcel: ParcelOrder, reason: str, now: datetime) -> None:
    if not parcel.needs_attention:
        parcel.needs_attention_at = now
    parcel.needs_attention = True
    parcel.needs_attention_reason = reason


def clear_flag(parcel: ParcelOrder) -> None:
    parcel.needs_attention = False
    parcel.needs_attention_reason = None
    parcel.needs_attention_at = None


async def flag(
    session: AsyncSession,
    parcel: ParcelOrder,
    reason: str,
    actor: Actor,
    now: datetime,
    meta: Mapping[str, Any] | None = None,
) -> None:
    """Flag the locked parcel for an admin, write it and publish ``parcel.needs_attention``."""
    set_flag(parcel, reason, now)
    await repository.save(session)
    await record_event(
        session, parcel, event_types.NEEDS_ATTENTION, actor, {"reason": reason, **(meta or {})}
    )


# ---------------------------------------------------------------------------
# Transitions


def _side_effects_before(parcel: ParcelOrder, current: ParcelStatus, target: ParcelStatus) -> None:
    if current == S.PENDING_PAYMENT and target == S.SEARCHING_COURIER:
        codes.issue(parcel, CodeKind.PICKUP)
        if parcel.tracking_token is None:
            parcel.tracking_token = secrets.token_urlsafe(TRACKING_TOKEN_BYTES)
    elif target in (S.PICKED_UP, S.RETURNING):
        codes.issue(parcel, CodeKind.DELIVERY)


async def transition(
    session: AsyncSession,
    parcel_id: uuid.UUID,
    to_status: ParcelStatus,
    actor: Actor,
    *,
    reason: str | None = None,
    meta: Mapping[str, Any] | None = None,
    extra_changes: Callable[[ParcelOrder], None] | None = None,
    now: datetime | None = None,
) -> ParcelOrder:
    """Move the parcel to ``to_status`` as ``actor``, in the caller's transaction.

    409 ``INVALID_PARCEL_TRANSITION`` if the move is not allowed for the
    actor's role. ``extra_changes`` runs on the locked parcel before the
    UPDATE, so its changes are written in the same statement. Callers check
    that a courier actor is the parcel's courier and a sender its sender.
    Any open courier wait ends (``waits``).
    """
    now = now or datetime.now(UTC)
    parcel = await repository.lock(session, parcel_id)
    if parcel is None:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    current = parcel.status
    if not is_allowed(current, to_status, actor.role):
        raise InvalidParcelTransition(
            details={
                "current_status": current.value,
                "requested_status": to_status.value,
                "allowed_next_statuses": [
                    s.value for s in allowed_next_statuses(current, actor.role)
                ],
            }
        )
    if extra_changes is not None:
        extra_changes(parcel)
    _side_effects_before(parcel, current, to_status)
    clean_reason = reason[:CANCEL_REASON_MAX_LENGTH] if reason else None
    if to_status in (S.CANCELLED, S.FAILED, S.REFUSED_AT_PICKUP):
        parcel.cancel_reason = clean_reason
    parcel.status = to_status
    await repository.save(session)  # UPDATE ... WHERE version = n

    history = ParcelStatusHistory(
        parcel_id=parcel.id,
        from_status=current,
        to_status=to_status,
        actor_user_id=actor.user_id,
        actor_role=actor.role,
        reason=clean_reason,
        meta=dict(meta or {}),
    )
    await repository.add_history(session, history)
    await _add_event(
        session,
        parcel,
        _payload(
            parcel,
            uuid7(),
            event_types.STATUS_CHANGED,
            actor,
            meta,
            from_status=current.value,
            to_status=to_status.value,
            reason=clean_reason,
        ),
    )

    await waits.end_open(session, parcel, now)
    if current == S.PENDING_PAYMENT and to_status == S.SEARCHING_COURIER:
        await dispatch_start.start_parcel(session, parcel.id, now)
    if current == S.SEARCHING_COURIER and to_status in FINAL_STATUSES:
        withdrawn = await dispatch_repository.withdraw_offers(
            session, DeliveryOffer.parcel_id, parcel.id
        )
        await record_offers_revoked(session, parcel, withdrawn, REVOKED_WITHDRAWN, actor)
    if to_status in FINAL_STATUSES and parcel.courier_id is not None:
        await couriers_repository.adjust_order_count(session, parcel.courier_id, -1)
    if to_status in (S.DELIVERED, S.RETURNED):
        await ledger.record_parcel_delivery(session, parcel)
    return parcel
