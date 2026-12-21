"""The paid parcel flow: the sender's cancel, the courier's steps, admins' actions.

**Sender cancel** (``POST /parcels/{id}/cancel``): free in ``pending_payment``
(an open payment is cancelled) and ``searching_courier`` (full refund). After
a courier is assigned and before pickup, the sender is refunded the price
minus the ``cancellation_fee_santim`` in force when it was priced, and the
fee is credited to the courier. 409 ``PARCEL_NOT_CANCELLABLE`` once picked up.

**Courier** (``/courier/parcels/{id}/...``, the parcel's courier only, 404
otherwise): ``arrived-at-pickup`` -> ``picked-up`` (the sender's pickup code
and a photo; then ``on_the_way``) or ``refuse`` (refunded like a late cancel:
the courier keeps the fee) -> ``arrived-at-dropoff`` -> ``deliver`` (the
recipient's code). While ``returning`` the courier reports arriving back at
the sender and delivers with the sender's new code: ``returned``. Each
arrival starts a wait timer (``waits``). ``MAX_ATTEMPTS`` wrong codes lock
that code and flag the parcel; only an admin unlocks it.

**Admin**: send a carried parcel back (``returning``, same courier, a new
code for the sender, the return fee recorded per ``return_fee_bps``), fail
it (the sender is refunded in full; a courier who had picked it up is still
paid, by the platform), unlock a code, change its courier before pickup.

Lock order: parcel, payment (``payments.lock_payment_of_parcel``), courier, offer.
"""

import uuid
from datetime import datetime
from typing import Any, Final

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.couriers.models import Courier
from app.modules.deliveries import service as deliveries_service
from app.modules.dispatch.errors import ReassignNotAllowed
from app.modules.dispatch.models import JobKind
from app.modules.dispatch.parcel_jobs import PARCEL_JOBS
from app.modules.dispatch.schemas import DeclineIn, ParcelOfferOut
from app.modules.dispatch.service import DISPATCHER, parcel_offer_out
from app.modules.ledger import service as ledger
from app.modules.orders.state_machine import Actor
from app.modules.parcels import codes, event_types, repository, state_machine, waits
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.errors import (
    InvalidParcelCode,
    InvalidParcelTransition,
    ParcelCodeLocked,
    ParcelCodeNotLocked,
    ParcelNotCancellable,
    ParcelNotFound,
    ParcelReturnNotAllowed,
)
from app.modules.parcels.models import (
    ParcelAttentionReason,
    ParcelIssue,
    ParcelOrder,
    ParcelStatus,
    WaitStop,
)
from app.modules.parcels.schemas import (
    AdminParcelDetailOut,
    AdminParcelReasonIn,
    AdminParcelReassignIn,
    CourierParcelOut,
    CourierStep,
    ParcelCancelIn,
    ParcelDeliverIn,
    ParcelDetailOut,
    ParcelDropoffOut,
    ParcelIssueIn,
    ParcelIssueOut,
    ParcelLocationOut,
    ParcelTrackingOut,
    ParcelWaitOut,
    PickedUpIn,
    RefuseIn,
)
from app.modules.payments import service as payments_service
from app.modules.payments.models import Payment
from app.modules.payments.providers import PaymentProvider
from app.modules.payments.service import REFUNDABLE_STATUSES
from app.modules.platform_settings.service import parcel_settings_of_version
from app.modules.uploads.models import UploadPurpose
from app.modules.uploads.service import require_confirmed
from app.modules.users.models import User

logger = structlog.get_logger(__name__)

S = ParcelStatus
BPS: Final = 10_000
AUDIT_ENTITY_TYPE: Final = "parcel"

REASON_CANCELLED_BY_SENDER: Final = "CANCELLED_BY_SENDER"
REASON_LATE_CANCEL: Final = "PARCEL_CANCELLED_AFTER_ASSIGNMENT"
REASON_REFUSED: Final = "PARCEL_REFUSED_AT_PICKUP"
REASON_FAILED: Final = "PARCEL_FAILED"
# The parcel can still change courier (before pickup).
REASSIGNABLE_STATUSES: Final = frozenset(
    {S.SEARCHING_COURIER, S.COURIER_ASSIGNED, S.COURIER_AT_PICKUP}
)


# ---------------------------------------------------------------------------
# Views


def _location(parcel: ParcelOrder) -> ParcelLocationOut:
    return ParcelLocationOut(
        latitude=parcel.pickup_latitude,
        longitude=parcel.pickup_longitude,
        address_text=parcel.pickup_address_text,
        landmark=parcel.pickup_landmark,
        instructions=parcel.pickup_instructions,
        contact_name=parcel.pickup_contact_name,
        contact_phone=parcel.pickup_contact_phone,
    )


def _dropoff(parcel: ParcelOrder) -> ParcelDropoffOut:
    return ParcelDropoffOut(
        latitude=parcel.dropoff_latitude,
        longitude=parcel.dropoff_longitude,
        address_text=parcel.dropoff_address_text,
        landmark=parcel.dropoff_landmark,
        instructions=parcel.dropoff_instructions,
        contact_name=parcel.dropoff_contact_name,
        contact_phone=parcel.dropoff_contact_phone,
        recipient_name=parcel.recipient_name,
        recipient_phone=parcel.recipient_phone,
    )


def sender_codes(parcel: ParcelOrder) -> dict[str, str | None]:
    """The codes the sender may see now: pickup until pickup, the return code while returning."""
    before_pickup = parcel.status in (S.SEARCHING_COURIER, *state_machine.ASSIGNED_STATUSES)
    return {
        "pickup_code": codes.current(parcel, CodeKind.PICKUP) if before_pickup else None,
        "return_code": (
            codes.current(parcel, CodeKind.DELIVERY) if parcel.status == S.RETURNING else None
        ),
    }


def _step(parcel: ParcelOrder) -> CourierStep:
    match parcel.status:
        case S.COURIER_ASSIGNED:
            return CourierStep.GO_TO_PICKUP
        case S.COURIER_AT_PICKUP:
            locked = codes.is_locked(parcel, CodeKind.PICKUP)
            return CourierStep.CONTACT_SUPPORT if locked else CourierStep.PICK_UP
        case S.PICKED_UP | S.ON_THE_WAY:
            return CourierStep.GO_TO_DROPOFF
        case S.AT_DROPOFF | S.RETURNING if codes.is_locked(parcel, CodeKind.DELIVERY):
            return CourierStep.CONTACT_SUPPORT
        case S.AT_DROPOFF:
            return CourierStep.HAND_OVER
        case S.RETURNING:
            return CourierStep.RETURN_TO_SENDER
        case _:
            return CourierStep.CONTACT_SUPPORT


async def courier_parcel_out(session: AsyncSession, parcel_id: uuid.UUID) -> CourierParcelOut:
    parcel = await repository.get(session, parcel_id)
    if parcel is None:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    await session.refresh(parcel)  # the computed coordinates
    return CourierParcelOut(
        id=parcel.id,
        short_code=parcel.short_code,
        status=parcel.status,
        current_step=_step(parcel),
        size=parcel.size,
        description=parcel.description,
        pickup=_location(parcel),
        dropoff=_dropoff(parcel),
        distance_m=parcel.distance_m,
        courier_earning_santim=parcel.courier_earning_santim,
        pickup_code_attempts_left=max(codes.MAX_ATTEMPTS - parcel.pickup_code_attempts, 0),
        delivery_code_attempts_left=max(codes.MAX_ATTEMPTS - parcel.delivery_code_attempts, 0),
        updated_at=parcel.updated_at,
    )


async def _sender_detail(session: AsyncSession, parcel_id: uuid.UUID) -> ParcelDetailOut:
    # Imported here: service imports this module for the sender views.
    from app.modules.parcels import service

    parcel = await repository.get(session, parcel_id)
    if parcel is None:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    await session.refresh(parcel)
    return service.detail_out(parcel, await repository.list_history(session, parcel.id))


# ---------------------------------------------------------------------------
# Money helpers


async def _fee_santim(session: AsyncSession, parcel: ParcelOrder) -> int:
    """The cancellation fee promised when the parcel was priced, at most its price."""
    settings = await parcel_settings_of_version(session, parcel.settings_version)
    return min(settings.cancellation_fee_santim, parcel.total_santim)


async def _refund(
    session: AsyncSession,
    provider: PaymentProvider,
    parcel: ParcelOrder,
    payment: Payment | None,
    amount_santim: int,
    reason: str,
    now: datetime,
) -> None:
    if amount_santim <= 0 or payment is None or payment.status not in REFUNDABLE_STATUSES:
        return
    await payments_service.request_refund(
        session,
        provider,
        payment.id,
        amount_santim=amount_santim,
        reason=reason,
        parcel_id=parcel.id,
        now=now,
    )


async def _refund_minus_fee(
    session: AsyncSession,
    provider: PaymentProvider,
    parcel: ParcelOrder,
    payment: Payment | None,
    fee: int,
    reason: str,
    now: datetime,
) -> None:
    """Refund the price minus ``fee``; the fee goes to the courier (late cancel, refusal)."""
    await _refund(session, provider, parcel, payment, parcel.total_santim - fee, reason, now)
    await ledger.record_parcel_cancellation_fee(session, parcel, fee)


# ---------------------------------------------------------------------------
# Sender


async def cancel(
    session: AsyncSession,
    provider: PaymentProvider,
    sender: User,
    parcel_id: uuid.UUID,
    data: ParcelCancelIn,
    now: datetime,
) -> ParcelDetailOut:
    parcel, payment = await payments_service.lock_payment_of_parcel(session, parcel_id)
    if parcel is None or parcel.sender_user_id != sender.id:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    status = parcel.status
    actor = Actor.from_user(sender)
    reason = data.reason or REASON_CANCELLED_BY_SENDER

    if status == S.PENDING_PAYMENT:
        await state_machine.transition(
            session, parcel.id, S.CANCELLED, actor, reason=reason, now=now
        )
        await payments_service.cancel_open_parcel_payment(session, payment)
    elif status == S.SEARCHING_COURIER:
        await state_machine.transition(
            session, parcel.id, S.CANCELLED, actor, reason=reason, now=now
        )
        await _refund(session, provider, parcel, payment, parcel.total_santim, reason, now)
    elif status in state_machine.ASSIGNED_STATUSES:
        fee = await _fee_santim(session, parcel)

        def keep_fee(p: ParcelOrder) -> None:
            p.cancellation_fee_santim = fee

        parcel = await state_machine.transition(
            session,
            parcel.id,
            S.CANCELLED,
            actor,
            reason=reason,
            meta={"cancellation_fee_santim": fee},
            extra_changes=keep_fee,
            now=now,
        )
        await _refund_minus_fee(session, provider, parcel, payment, fee, REASON_LATE_CANCEL, now)
    else:
        raise ParcelNotCancellable(details={"current_status": status.value})
    return await _sender_detail(session, parcel_id)


# ---------------------------------------------------------------------------
# Courier: offers


async def accept_offer(
    session: AsyncSession, user: User, offer_id: uuid.UUID, now: datetime
) -> CourierParcelOut:
    me = await deliveries_service.my_courier(session, user)
    _, parcel = await DISPATCHER.accept(
        session, me.id, offer_id, Actor.from_user(user), now, JobKind.PARCEL
    )
    return await courier_parcel_out(session, parcel.id)


async def decline_offer(
    session: AsyncSession, user: User, offer_id: uuid.UUID, data: DeclineIn, now: datetime
) -> ParcelOfferOut:
    me = await deliveries_service.my_courier(session, user)
    offer = await DISPATCHER.decline(session, me.id, offer_id, data.reason, now, JobKind.PARCEL)
    return await parcel_offer_out(session, offer, now)


# ---------------------------------------------------------------------------
# Courier: the trip


async def _lock_mine(
    session: AsyncSession, user: User, parcel_id: uuid.UUID
) -> tuple[ParcelOrder, Courier]:
    """The parcel, locked, and its courier, if ``user`` is that courier; else 404."""
    courier = await deliveries_service.my_courier(session, user)
    parcel = await repository.lock(session, parcel_id)
    if parcel is None or parcel.courier_id != courier.id:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    return parcel, courier


async def _lock_mine_with_payment(
    session: AsyncSession, user: User, parcel_id: uuid.UUID
) -> tuple[ParcelOrder, Courier, Payment | None]:
    courier = await deliveries_service.my_courier(session, user)
    parcel, payment = await payments_service.lock_payment_of_parcel(session, parcel_id)
    if parcel is None or parcel.courier_id != courier.id:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    return parcel, courier, payment


def _require(parcel: ParcelOrder, target: ParcelStatus, *allowed: ParcelStatus) -> None:
    if parcel.status not in allowed:
        raise InvalidParcelTransition(
            details={
                "current_status": parcel.status.value,
                "requested_status": target.value,
                "allowed_next_statuses": [],
            }
        )


async def current_parcel(session: AsyncSession, user: User) -> CourierParcelOut | None:
    courier = await deliveries_service.my_courier(session, user)
    parcel_id = await repository.active_parcel_id(session, courier.id)
    return await courier_parcel_out(session, parcel_id) if parcel_id else None


async def _check_code(
    session: AsyncSession,
    parcel: ParcelOrder,
    kind: CodeKind,
    code: str,
    actor: Actor,
    now: datetime,
) -> None:
    """Accept the right code; count a wrong one (committed before the error is raised)."""
    if codes.is_locked(parcel, kind):
        raise ParcelCodeLocked(details={"code": kind.value})
    if codes.verify(parcel, kind, code):
        return
    attempts = codes.count_wrong(parcel, kind)
    locked = attempts >= codes.MAX_ATTEMPTS
    if locked:
        reason = (
            ParcelAttentionReason.PICKUP_CODE_LOCKED
            if kind == CodeKind.PICKUP
            else ParcelAttentionReason.DELIVERY_CODE_LOCKED
        )
        await state_machine.flag(session, parcel, reason.value, actor, now)
    else:
        await repository.save(session)
    # The request's rollback must not undo the count.
    await session.commit()
    if locked:
        raise ParcelCodeLocked(details={"code": kind.value})
    raise InvalidParcelCode(
        details={"code": kind.value, "attempts_left": codes.MAX_ATTEMPTS - attempts}
    )


async def arrived_at_pickup(
    session: AsyncSession, user: User, parcel_id: uuid.UUID, now: datetime
) -> CourierParcelOut:
    parcel, courier = await _lock_mine(session, user, parcel_id)
    _require(parcel, S.COURIER_AT_PICKUP, S.COURIER_ASSIGNED)
    parcel = await state_machine.transition(
        session, parcel.id, S.COURIER_AT_PICKUP, Actor.from_user(user), now=now
    )
    await waits.start(session, parcel, courier.id, WaitStop.PICKUP, now)
    return await courier_parcel_out(session, parcel.id)


async def picked_up(
    session: AsyncSession, user: User, parcel_id: uuid.UUID, data: PickedUpIn, now: datetime
) -> CourierParcelOut:
    parcel, _ = await _lock_mine(session, user, parcel_id)
    _require(parcel, S.PICKED_UP, S.COURIER_AT_PICKUP)
    actor = Actor.from_user(user)
    await _check_code(session, parcel, CodeKind.PICKUP, data.pickup_code, actor, now)
    await require_confirmed(session, user, data.photo_key, UploadPurpose.PARCEL_COURIER_PHOTO)

    def keep_photo(p: ParcelOrder) -> None:
        p.pickup_photo_key = data.photo_key

    await state_machine.transition(
        session, parcel.id, S.PICKED_UP, actor, extra_changes=keep_photo, now=now
    )
    # No separate "start" step: the courier leaves with the parcel.
    await state_machine.transition(session, parcel.id, S.ON_THE_WAY, Actor.system(), now=now)
    return await courier_parcel_out(session, parcel.id)


async def refuse(
    session: AsyncSession,
    provider: PaymentProvider,
    user: User,
    parcel_id: uuid.UUID,
    data: RefuseIn,
    now: datetime,
) -> CourierParcelOut:
    """The courier will not take the parcel: refund minus the fee, which the courier keeps."""
    parcel, _, payment = await _lock_mine_with_payment(session, user, parcel_id)
    _require(parcel, S.REFUSED_AT_PICKUP, S.COURIER_AT_PICKUP)
    if data.photo_key is not None:
        await require_confirmed(session, user, data.photo_key, UploadPurpose.PARCEL_COURIER_PHOTO)
    fee = await _fee_santim(session, parcel)

    def keep_refusal(p: ParcelOrder) -> None:
        p.refusal_reason = data.reason
        p.refusal_photo_key = data.photo_key
        p.cancellation_fee_santim = fee

    parcel = await state_machine.transition(
        session,
        parcel.id,
        S.REFUSED_AT_PICKUP,
        Actor.from_user(user),
        reason=data.reason.value,
        meta={"refusal_reason": data.reason.value, "cancellation_fee_santim": fee},
        extra_changes=keep_refusal,
        now=now,
    )
    await _refund_minus_fee(session, provider, parcel, payment, fee, REASON_REFUSED, now)
    return await courier_parcel_out(session, parcel.id)


async def arrived_at_dropoff(
    session: AsyncSession, user: User, parcel_id: uuid.UUID, now: datetime
) -> CourierParcelOut:
    """At the recipient (``at_dropoff``), or, while returning, back at the sender."""
    parcel, courier = await _lock_mine(session, user, parcel_id)
    _require(parcel, S.AT_DROPOFF, S.ON_THE_WAY, S.PICKED_UP, S.RETURNING)
    actor = Actor.from_user(user)
    if parcel.status == S.RETURNING:
        await waits.start(session, parcel, courier.id, WaitStop.RETURN, now)
        await state_machine.record_event(
            session, parcel, event_types.COURIER_ARRIVED, actor, {"stop": WaitStop.RETURN.value}
        )
        return await courier_parcel_out(session, parcel.id)
    if parcel.status == S.PICKED_UP:
        await state_machine.transition(session, parcel.id, S.ON_THE_WAY, actor, now=now)
    parcel = await state_machine.transition(session, parcel.id, S.AT_DROPOFF, actor, now=now)
    await waits.start(session, parcel, courier.id, WaitStop.DROPOFF, now)
    return await courier_parcel_out(session, parcel.id)


async def deliver(
    session: AsyncSession, user: User, parcel_id: uuid.UUID, data: ParcelDeliverIn, now: datetime
) -> CourierParcelOut:
    """Hand over with the code: ``delivered`` at the recipient, ``returned`` at the sender."""
    parcel, _ = await _lock_mine(session, user, parcel_id)
    target = S.RETURNED if parcel.status == S.RETURNING else S.DELIVERED
    _require(parcel, target, S.AT_DROPOFF, S.RETURNING)
    actor = Actor.from_user(user)
    await _check_code(session, parcel, CodeKind.DELIVERY, data.delivery_code, actor, now)
    await state_machine.transition(session, parcel.id, target, actor, now=now)
    return await courier_parcel_out(session, parcel.id)


async def report_issue(
    session: AsyncSession, user: User, parcel_id: uuid.UUID, data: ParcelIssueIn, now: datetime
) -> ParcelIssueOut:
    parcel, courier = await _lock_mine(session, user, parcel_id)
    if parcel.status in state_machine.FINAL_STATUSES:
        raise InvalidParcelTransition(
            details={"current_status": parcel.status.value, "allowed_next_statuses": []}
        )
    if data.photo_key is not None:
        await require_confirmed(session, user, data.photo_key, UploadPurpose.PARCEL_COURIER_PHOTO)
    issue = await repository.add_issue(
        session,
        ParcelIssue(
            parcel_id=parcel.id,
            courier_id=courier.id,
            type=data.type,
            note=data.note,
            photo_key=data.photo_key,
        ),
    )
    await state_machine.flag(
        session, parcel, data.type.value, Actor.from_user(user), now, {"issue_id": str(issue.id)}
    )
    return _issue_out(issue)


def _issue_out(issue: ParcelIssue) -> ParcelIssueOut:
    return ParcelIssueOut(
        id=issue.id,
        parcel_id=issue.parcel_id,
        type=issue.type,
        note=issue.note,
        photo_key=issue.photo_key,
        created_at=issue.created_at,
    )


# ---------------------------------------------------------------------------
# Admin


def _snapshot(parcel: ParcelOrder) -> dict[str, Any]:
    return {
        "status": parcel.status.value,
        "courier_id": str(parcel.courier_id) if parcel.courier_id else None,
        "needs_attention": parcel.needs_attention,
        "pickup_code_attempts": parcel.pickup_code_attempts,
        "delivery_code_attempts": parcel.delivery_code_attempts,
    }


async def admin_detail(session: AsyncSession, parcel_id: uuid.UUID) -> AdminParcelDetailOut:
    from app.modules.parcels import service

    parcel = await repository.get(session, parcel_id)
    if parcel is None:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    await session.refresh(parcel)
    wait_rows = await repository.list_waits(session, parcel.id)
    detail = service.detail_out(parcel, await repository.list_history(session, parcel.id))
    return AdminParcelDetailOut.model_validate(
        {
            **detail.model_dump(),
            "sender_user_id": parcel.sender_user_id,
            "recipient_user_id": parcel.recipient_user_id,
            "courier_id": parcel.courier_id,
            "courier_earning_santim": parcel.courier_earning_santim,
            "commission_santim": parcel.commission_santim,
            "needs_attention": parcel.needs_attention,
            "needs_attention_reason": parcel.needs_attention_reason,
            "needs_attention_at": parcel.needs_attention_at,
            "pickup_code_attempts": parcel.pickup_code_attempts,
            "delivery_code_attempts": parcel.delivery_code_attempts,
            "pickup_photo_key": parcel.pickup_photo_key,
            "refusal_photo_key": parcel.refusal_photo_key,
            "return_fee_santim": parcel.return_fee_santim,
            "waits": [
                ParcelWaitOut(
                    stop=w.stop,
                    courier_id=w.courier_id,
                    arrived_at=w.arrived_at,
                    ended_at=w.ended_at,
                    extra_min=w.extra_min,
                    wait_fee_santim=w.wait_fee_santim,
                )
                for w in wait_rows
            ],
            "wait_fee_total_santim": sum(w.wait_fee_santim or 0 for w in wait_rows),
            "issues": [_issue_out(i) for i in await repository.list_issues(session, parcel.id)],
            # An admin sees the codes too, to help a courier on the phone.
            **sender_codes(parcel),
        }
    )


async def admin_return(
    session: AsyncSession,
    actor: AdminActor,
    parcel_id: uuid.UUID,
    data: AdminParcelReasonIn,
    now: datetime,
) -> AdminParcelDetailOut:
    """Send a carried parcel back to the sender with the same courier (a new code for them)."""
    parcel = await repository.lock(session, parcel_id)
    if parcel is None:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    if parcel.status not in (S.PICKED_UP, S.ON_THE_WAY, S.AT_DROPOFF):
        raise ParcelReturnNotAllowed(details={"current_status": parcel.status.value})
    before = _snapshot(parcel)
    settings = await parcel_settings_of_version(session, parcel.settings_version)
    fee = parcel.total_santim * settings.return_fee_bps // BPS

    def record_fee(p: ParcelOrder) -> None:
        p.return_fee_santim = fee

    parcel = await state_machine.transition(
        session,
        parcel.id,
        S.RETURNING,
        Actor.from_user(actor.user),
        reason=data.reason,
        meta={"return_fee_santim": fee},
        extra_changes=record_fee,
        now=now,
    )
    await record_admin_action(
        session,
        actor,
        action="parcel.return",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=parcel.id,
        before=before,
        after={**_snapshot(parcel), "return_fee_santim": fee, "reason": data.reason},
    )
    return await admin_detail(session, parcel.id)


async def admin_fail(
    session: AsyncSession,
    provider: PaymentProvider,
    actor: AdminActor,
    parcel_id: uuid.UUID,
    data: AdminParcelReasonIn,
    now: datetime,
) -> AdminParcelDetailOut:
    """Fail the parcel: the sender gets a full refund; a courier who had it is still paid."""
    parcel, payment = await payments_service.lock_payment_of_parcel(session, parcel_id)
    if parcel is None:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    before = _snapshot(parcel)
    carried = parcel.status in state_machine.CARRYING_STATUSES
    was_unpaid = parcel.status == S.PENDING_PAYMENT
    parcel = await state_machine.transition(
        session, parcel.id, S.FAILED, Actor.from_user(actor.user), reason=data.reason, now=now
    )
    if was_unpaid:
        await payments_service.cancel_open_parcel_payment(session, payment)
    await _refund(session, provider, parcel, payment, parcel.total_santim, REASON_FAILED, now)
    if carried:
        await ledger.record_parcel_failed_courier_pay(session, parcel)
    await record_admin_action(
        session,
        actor,
        action="parcel.fail",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=parcel.id,
        before=before,
        after={**_snapshot(parcel), "reason": data.reason, "courier_paid": carried},
    )
    return await admin_detail(session, parcel.id)


async def admin_unlock_code(
    session: AsyncSession, actor: AdminActor, parcel_id: uuid.UUID, reason: str
) -> AdminParcelDetailOut:
    """Reset the wrong-code count of the locked code(s) (the codes stay) and clear the flag."""
    parcel = await repository.lock(session, parcel_id)
    if parcel is None:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    locked = [kind for kind in CodeKind if codes.is_locked(parcel, kind)]
    if not locked:
        raise ParcelCodeNotLocked(
            details={
                "pickup_code_attempts": parcel.pickup_code_attempts,
                "delivery_code_attempts": parcel.delivery_code_attempts,
            }
        )
    before = _snapshot(parcel)
    if CodeKind.PICKUP in locked:
        parcel.pickup_code_attempts = 0
    if CodeKind.DELIVERY in locked:
        parcel.delivery_code_attempts = 0
    if parcel.needs_attention_reason in (
        ParcelAttentionReason.PICKUP_CODE_LOCKED,
        ParcelAttentionReason.DELIVERY_CODE_LOCKED,
    ):
        state_machine.clear_flag(parcel)
    await repository.save(session)
    await record_admin_action(
        session,
        actor,
        action="parcel.unlock_code",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=parcel.id,
        before=before,
        after={**_snapshot(parcel), "unlocked": [k.value for k in locked], "reason": reason},
    )
    return await admin_detail(session, parcel.id)


async def admin_reassign(
    session: AsyncSession,
    actor: AdminActor,
    parcel_id: uuid.UUID,
    data: AdminParcelReassignIn,
    now: datetime,
) -> AdminParcelDetailOut:
    """Give the parcel to ``data.courier_id`` (of an allowed vehicle), or search again."""
    parcel = await repository.lock(session, parcel_id)
    if parcel is None:
        raise ParcelNotFound(details={"parcel_id": str(parcel_id)})
    if parcel.status not in REASSIGNABLE_STATUSES:
        raise ReassignNotAllowed(details={"current_status": parcel.status.value})
    before = _snapshot(parcel)
    parcel = await DISPATCHER.reassign(
        session, PARCEL_JOBS, parcel, data.courier_id, Actor.from_user(actor.user), now
    )
    await record_admin_action(
        session,
        actor,
        action="parcel.reassign",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=parcel.id,
        before=before,
        after={**_snapshot(parcel), "reason": data.reason},
    )
    return await admin_detail(session, parcel.id)


# ---------------------------------------------------------------------------
# Public tracking (the recipient's SMS link)


async def track(session: AsyncSession, token: str) -> ParcelTrackingOut:
    parcel = await repository.get_by_tracking_token(session, token)
    if parcel is None:
        raise ParcelNotFound()
    return ParcelTrackingOut(
        short_code=parcel.short_code,
        status=parcel.status,
        size=parcel.size,
        updated_at=parcel.updated_at,
    )
