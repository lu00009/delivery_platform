import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response, status
from redis.asyncio import Redis

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.redis import get_redis
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import OrdersManage, OrdersView
from app.modules.auth.dependencies import require_roles
from app.modules.auth.errors import PhoneRequired
from app.modules.browse.router import NowDep
from app.modules.dispatch import service as dispatch_service
from app.modules.dispatch.schemas import CurrentParcelOfferOut, DeclineIn, ParcelOfferOut
from app.modules.idempotency.dependencies import IdempotencyKeyHeader
from app.modules.ledger import service as ledger_service
from app.modules.ledger.schemas import CourierParcelEarningOut
from app.modules.orders.schemas import AdminUnlockOtpIn
from app.modules.parcels import flow, service
from app.modules.parcels.models import ParcelAttention, ParcelSize, ParcelStatus
from app.modules.parcels.schemas import (
    AdminParcelDetailOut,
    AdminParcelFailIn,
    AdminParcelReasonIn,
    AdminParcelReassignIn,
    AdminParcelRefundIn,
    AdminParcelSummaryOut,
    CourierParcelOut,
    ParcelCancelIn,
    ParcelConfigOut,
    ParcelCreateIn,
    ParcelDeliverIn,
    ParcelDetailOut,
    ParcelIssueIn,
    ParcelIssueOut,
    ParcelQuoteIn,
    ParcelQuoteOut,
    ParcelSummaryOut,
    ParcelTrackingOut,
    PickedUpIn,
    RefuseIn,
)
from app.modules.payments.router import ProviderDep
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/parcels", tags=["parcels"])
admin_router = APIRouter(prefix="/admin/parcels", tags=["admin: parcels"])

RedisDep = Annotated[Redis, Depends(get_redis)]
Customer = Annotated[User, Depends(require_roles(UserRole.CUSTOMER))]


async def require_verified_sender(user: Customer) -> User:
    """A customer (else 403 ``FORBIDDEN``) with a verified phone (else 403 ``PHONE_REQUIRED``)."""
    if not user.phone_verified:
        raise PhoneRequired()
    return user


VerifiedSender = Annotated[User, Depends(require_verified_sender)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("/config", response_model=ParcelConfigOut, responses=_errors(401, 403))
async def parcel_config(_: Customer, session: SessionDep, redis: RedisDep) -> ParcelConfigOut:
    """Whether AdamaGo Send is on, and the fees and limits to show before sending.

    Answers even when parcels are off (``enabled`` false), so the app can hide
    every way in.
    """
    return await service.config(session, redis)


@router.post("/quote", response_model=ParcelQuoteOut, responses=_errors(401, 403, 422, 502))
async def quote(
    body: ParcelQuoteIn, user: Customer, session: SessionDep, redis: RedisDep, now: NowDep
) -> ParcelQuoteOut:
    """Price a parcel of ``size`` from ``pickup`` to ``dropoff``; valid for 10 minutes.

    The road distance is the straight line x 1.3, as for orders. Errors: 403
    ``PARCELS_DISABLED``; 422 ``PICKUP_NOT_SERVED``, ``DROPOFF_NOT_SERVED``
    (outside every active zone), ``PARCEL_TOO_FAR`` (``details.distance_m``,
    ``details.max_distance_m``). ``eligible_vehicle_types`` lists the courier
    vehicles that may carry it.
    """
    return await service.quote(session, redis, user, now, body)


@router.post(
    "",
    response_model=ParcelDetailOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422, 502),
)
async def create_parcel(
    body: ParcelCreateIn,
    idempotency_key: IdempotencyKeyHeader,
    user: VerifiedSender,
    session: SessionDep,
    redis: RedisDep,
    now: NowDep,
) -> ParcelDetailOut:
    """Create the quoted parcel in ``pending_payment``, priced exactly as quoted.

    ``Idempotency-Key`` is required: the same key and body within 24 h return
    the first response; the same key with another body is 409
    ``IDEMPOTENCY_KEY_REUSED``. A quote is used once. Errors: 403
    ``PHONE_REQUIRED``, ``PARCELS_DISABLED``; 409 ``QUOTE_EXPIRED`` (missing,
    expired, used, or the settings changed: quote again); 422
    ``INVALID_PHONE`` (``details.field``), ``RECIPIENT_IS_SENDER``,
    ``DECLARED_VALUE_TOO_HIGH``, ``PROHIBITED_ITEMS_NOT_CONFIRMED``; for
    ``photo_keys``, the upload errors (404 ``UPLOAD_NOT_FOUND``, 422
    ``UPLOAD_PURPOSE_MISMATCH``, ``UPLOAD_NOT_CONFIRMED``).
    """
    return await service.create(session, redis, user, now, idempotency_key, body)


@router.get("", response_model=Page[ParcelSummaryOut], responses=_errors(401, 403, 422))
async def list_parcels(
    user: Customer, session: SessionDep, page: PageParamsDep
) -> Page[ParcelSummaryOut]:
    """The caller's own parcels, newest first."""
    return await service.list_parcels(session, user, page)


@router.get("/{parcel_id}", response_model=ParcelDetailOut, responses=_errors(401, 403, 404, 422))
async def get_parcel(parcel_id: uuid.UUID, user: Customer, session: SessionDep) -> ParcelDetailOut:
    """One of the caller's parcels with its status history (oldest change first).

    404 ``PARCEL_NOT_FOUND`` for a missing parcel or another sender's.
    """
    return await service.get_parcel(session, user, parcel_id)


@admin_router.get("", response_model=Page[AdminParcelSummaryOut], responses=_errors(401, 403, 422))
async def list_parcels_as_admin(
    _actor: OrdersView,
    session: SessionDep,
    page: PageParamsDep,
    now: NowDep,
    status: ParcelStatus | None = None,
    size: ParcelSize | None = None,
    sender_user_id: Annotated[
        uuid.UUID | None, Query(description="Only this sender's parcels.")
    ] = None,
    short_code: Annotated[
        str | None, Query(max_length=16, description="Exact, case-insensitive.")
    ] = None,
    from_date: Annotated[
        date | None, Query(description="Created on or after this day (Africa/Addis_Ababa).")
    ] = None,
    to_date: Annotated[
        date | None, Query(description="Created on or before this day (Africa/Addis_Ababa).")
    ] = None,
    courier_id: Annotated[uuid.UUID | None, Query(description="Only this courier's.")] = None,
    needs_attention: Annotated[
        bool,
        Query(
            description="Only the attention queue: flagged parcels and those still without a "
            "courier after 15 minutes, oldest first."
        ),
    ] = False,
    attention: Annotated[
        ParcelAttention | None,
        Query(description="Only this kind of attention (implies the queue)."),
    ] = None,
) -> Page[AdminParcelSummaryOut]:
    """Parcels for admins (``orders.view``), newest first (the attention queue oldest first).

    422 ``INVALID_DATE_RANGE`` when ``from_date`` is after ``to_date``.
    """
    return await service.list_admin_parcels(
        session,
        page,
        status=status,
        size=size,
        sender_user_id=sender_user_id,
        short_code=short_code,
        from_date=from_date,
        to_date=to_date,
        courier_id=courier_id,
        needs_attention=needs_attention,
        attention_kind=attention,
        now=now,
    )


# ---------------------------------------------------------------------------
# The paid flow (``flow``)

courier_router = APIRouter(prefix="/courier", tags=["courier: parcels"])
public_router = APIRouter(prefix="/public/parcels", tags=["parcels: tracking"])
CourierUser = Annotated[User, Depends(require_roles(UserRole.COURIER))]

_COURIER_ERRORS = _errors(401, 403, 404, 409, 422)


@router.post(
    "/{parcel_id}/cancel", response_model=ParcelDetailOut, responses=_errors(401, 403, 404, 409)
)
async def cancel_parcel(
    parcel_id: uuid.UUID,
    body: ParcelCancelIn,
    user: Customer,
    session: SessionDep,
    provider: ProviderDep,
    now: NowDep,
) -> ParcelDetailOut:
    """Cancel before pickup. Free (full refund) while unpaid or searching; once a courier is
    assigned the sender is refunded minus the cancellation fee, which the courier keeps.
    409 ``PARCEL_NOT_CANCELLABLE`` once picked up."""
    return await flow.cancel(session, provider, user, parcel_id, body, now)


@courier_router.get(
    "/parcel-offers/current", response_model=CurrentParcelOfferOut, responses=_errors(401, 403, 404)
)
async def current_parcel_offer(
    user: CourierUser, session: SessionDep, now: NowDep
) -> CurrentParcelOfferOut:
    """The parcel offered to the courier: areas, size, distances and earning only."""
    return await dispatch_service.current_parcel_offer(session, user, now)


@courier_router.post(
    "/parcel-offers/{offer_id}/accept", response_model=CourierParcelOut, responses=_COURIER_ERRORS
)
async def accept_parcel_offer(
    offer_id: uuid.UUID, user: CourierUser, session: SessionDep, storage: StorageDep, now: NowDep
) -> CourierParcelOut:
    """Take the offered parcel: full addresses and phones from now on. 409 ``OFFER_EXPIRED``,
    ``ALREADY_ASSIGNED``, ``COURIER_BUSY``, ``COURIER_NOT_AVAILABLE``."""
    return await flow.with_sender_photos(
        session, storage, await flow.accept_offer(session, user, offer_id, now)
    )


@courier_router.post(
    "/parcel-offers/{offer_id}/decline", response_model=ParcelOfferOut, responses=_COURIER_ERRORS
)
async def decline_parcel_offer(
    offer_id: uuid.UUID, body: DeclineIn, user: CourierUser, session: SessionDep, now: NowDep
) -> ParcelOfferOut:
    return await flow.decline_offer(session, user, offer_id, body, now)


@courier_router.get(
    "/parcels/current",
    response_model=CourierParcelOut,
    responses={**_errors(401, 403, 404), 204: {"description": "No active parcel."}},
)
async def current_parcel(
    user: CourierUser, session: SessionDep, storage: StorageDep
) -> CourierParcelOut | Response:
    """The courier's parcel in progress, with its ``current_step``; 204 when none."""
    out = await flow.current_parcel(session, user)
    if out is not None:
        out = await flow.with_sender_photos(session, storage, out)
    return out if out is not None else Response(status_code=status.HTTP_204_NO_CONTENT)


@courier_router.post(
    "/parcels/{parcel_id}/arrived-at-pickup",
    response_model=CourierParcelOut,
    responses=_COURIER_ERRORS,
)
async def arrived_at_pickup(
    parcel_id: uuid.UUID, user: CourierUser, session: SessionDep, storage: StorageDep, now: NowDep
) -> CourierParcelOut:
    """``courier_assigned`` -> ``courier_at_pickup``; the wait timer starts."""
    return await flow.with_sender_photos(
        session, storage, await flow.arrived_at_pickup(session, user, parcel_id, now)
    )


@courier_router.post(
    "/parcels/{parcel_id}/picked-up", response_model=CourierParcelOut, responses=_COURIER_ERRORS
)
async def picked_up(
    parcel_id: uuid.UUID,
    body: PickedUpIn,
    user: CourierUser,
    session: SessionDep,
    storage: StorageDep,
    now: NowDep,
) -> CourierParcelOut:
    """With the sender's pickup code and a photo: ``picked_up``, then ``on_the_way``. The
    recipient gets the delivery code by SMS. 422 ``INVALID_PARCEL_CODE``
    (``details.attempts_left``); 409 ``PARCEL_CODE_LOCKED`` after 5 wrong codes."""
    return await flow.with_sender_photos(
        session, storage, await flow.picked_up(session, user, parcel_id, body, now)
    )


@courier_router.post(
    "/parcels/{parcel_id}/refuse", response_model=CourierParcelOut, responses=_COURIER_ERRORS
)
async def refuse_parcel(
    parcel_id: uuid.UUID,
    body: RefuseIn,
    user: CourierUser,
    session: SessionDep,
    storage: StorageDep,
    provider: ProviderDep,
    now: NowDep,
) -> CourierParcelOut:
    """At the pickup point: ``refused_at_pickup``. The sender is refunded minus the
    cancellation fee, which the courier keeps."""
    return await flow.with_sender_photos(
        session, storage, await flow.refuse(session, provider, user, parcel_id, body, now)
    )


@courier_router.post(
    "/parcels/{parcel_id}/arrived-at-dropoff",
    response_model=CourierParcelOut,
    responses=_COURIER_ERRORS,
)
async def arrived_at_dropoff(
    parcel_id: uuid.UUID, user: CourierUser, session: SessionDep, storage: StorageDep, now: NowDep
) -> CourierParcelOut:
    """``on_the_way`` -> ``at_dropoff`` (while returning: back at the sender); the wait
    timer starts."""
    return await flow.with_sender_photos(
        session, storage, await flow.arrived_at_dropoff(session, user, parcel_id, now)
    )


@courier_router.post(
    "/parcels/{parcel_id}/deliver", response_model=CourierParcelOut, responses=_COURIER_ERRORS
)
async def deliver_parcel(
    parcel_id: uuid.UUID,
    body: ParcelDeliverIn,
    user: CourierUser,
    session: SessionDep,
    storage: StorageDep,
    now: NowDep,
) -> CourierParcelOut:
    """With the code: ``delivered`` (or ``returned`` while returning). 422
    ``INVALID_PARCEL_CODE``; 409 ``PARCEL_CODE_LOCKED`` after 5 wrong codes."""
    return await flow.with_sender_photos(
        session, storage, await flow.deliver(session, user, parcel_id, body, now)
    )


@courier_router.post(
    "/parcels/{parcel_id}/issue", response_model=ParcelIssueOut, responses=_COURIER_ERRORS
)
async def report_parcel_issue(
    parcel_id: uuid.UUID,
    body: ParcelIssueIn,
    user: CourierUser,
    session: SessionDep,
    now: NowDep,
) -> ParcelIssueOut:
    """Report a problem; the parcel is flagged for an admin (its status does not change)."""
    return await flow.report_issue(session, user, parcel_id, body, now)


@courier_router.get(
    "/parcel-earnings",
    response_model=Page[CourierParcelEarningOut],
    responses=_errors(401, 403, 404, 422),
)
async def parcel_earnings(
    user: CourierUser, session: SessionDep, page: PageParamsDep
) -> Page[CourierParcelEarningOut]:
    """The courier's parcel credits, newest first: each parcel earning and each cancellation
    fee is its own line."""
    return await ledger_service.courier_parcel_earnings(session, user, page)


@admin_router.get(
    "/{parcel_id}", response_model=AdminParcelDetailOut, responses=_errors(401, 403, 404, 422)
)
async def get_parcel_as_admin(
    parcel_id: uuid.UUID, _: OrdersView, session: SessionDep, storage: StorageDep, now: NowDep
) -> AdminParcelDetailOut:
    """Everything about one parcel: history, attention, waits (minutes over the free wait and
    what they would cost; not charged), issues and photos, payment and refunds, fees, codes
    and their attempts, and the ``allowed_actions``."""
    return await flow.admin_detail(session, storage, parcel_id, now)


@admin_router.post(
    "/{parcel_id}/return", response_model=AdminParcelDetailOut, responses=_COURIER_ERRORS
)
async def return_parcel(
    parcel_id: uuid.UUID,
    body: AdminParcelReasonIn,
    actor: OrdersManage,
    session: SessionDep,
    storage: StorageDep,
    now: NowDep,
) -> AdminParcelDetailOut:
    """Send a carried parcel back with the same courier: the sender gets a new code by push
    and SMS; the return fee (``return_fee_bps`` of the price) is recorded, not charged.
    409 ``PARCEL_RETURN_NOT_ALLOWED``."""
    return await flow.admin_return(session, storage, actor, parcel_id, body, now)


@admin_router.post(
    "/{parcel_id}/fail", response_model=AdminParcelDetailOut, responses=_COURIER_ERRORS
)
async def fail_parcel(
    parcel_id: uuid.UUID,
    body: AdminParcelFailIn,
    actor: OrdersManage,
    session: SessionDep,
    provider: ProviderDep,
    storage: StorageDep,
    now: NowDep,
) -> AdminParcelDetailOut:
    """``failed``. By default the sender is refunded in full and a courier who had picked it up
    is paid by the platform. With ``refund`` partial or none, a paid parcel needs a
    ``settlement`` (422 ``SETTLEMENT_REQUIRED``, checked before any refund):
    ``retain_platform`` or ``compensate_courier`` (422 ``SETTLEMENT_NEEDS_COURIER`` without a
    courier). 409 ``REFUND_EXCEEDS_PAYMENT``, ``INVALID_PARCEL_TRANSITION``."""
    return await flow.admin_fail(session, provider, storage, actor, parcel_id, body, now)


@admin_router.post(
    "/{parcel_id}/refund", response_model=AdminParcelDetailOut, responses=_COURIER_ERRORS
)
async def refund_parcel(
    parcel_id: uuid.UUID,
    body: AdminParcelRefundIn,
    actor: OrdersManage,
    session: SessionDep,
    provider: ProviderDep,
    storage: StorageDep,
    idempotency_key: IdempotencyKeyHeader,
    now: NowDep,
) -> AdminParcelDetailOut:
    """A goodwill refund to the sender, in any status, funded by the platform (the courier
    keeps its earning). ``amount_santim`` null refunds everything still refundable. 409
    ``PARCEL_NOT_REFUNDABLE``, ``REFUND_EXCEEDS_PAYMENT``, ``IDEMPOTENCY_KEY_REUSED``."""
    return await flow.admin_refund(
        session, provider, storage, actor, parcel_id, body, idempotency_key, now
    )


@admin_router.post(
    "/{parcel_id}/resolve", response_model=AdminParcelDetailOut, responses=_COURIER_ERRORS
)
async def resolve_parcel(
    parcel_id: uuid.UUID,
    body: AdminParcelReasonIn,
    actor: OrdersManage,
    session: SessionDep,
    storage: StorageDep,
    now: NowDep,
) -> AdminParcelDetailOut:
    """Clear the attention flag (e.g. a refusal was checked); nothing else changes.
    409 ``PARCEL_NOT_FLAGGED``."""
    return await flow.admin_resolve(session, storage, actor, parcel_id, body, now)


@admin_router.post(
    "/{parcel_id}/unlock-otp", response_model=AdminParcelDetailOut, responses=_COURIER_ERRORS
)
async def unlock_parcel_code(
    parcel_id: uuid.UUID,
    body: AdminUnlockOtpIn,
    actor: OrdersManage,
    session: SessionDep,
    storage: StorageDep,
    now: NowDep,
) -> AdminParcelDetailOut:
    """Like ``POST /admin/orders/{id}/unlock-otp``: reset the wrong-code count of the locked
    pickup or delivery code (the code is unchanged) and clear the flag. Audited.
    409 ``PARCEL_CODE_NOT_LOCKED``."""
    return await flow.admin_unlock_code(session, storage, actor, parcel_id, body.reason, now)


@admin_router.post(
    "/{parcel_id}/reassign", response_model=AdminParcelDetailOut, responses=_COURIER_ERRORS
)
async def reassign_parcel(
    parcel_id: uuid.UUID,
    body: AdminParcelReassignIn,
    actor: OrdersManage,
    session: SessionDep,
    storage: StorageDep,
    now: NowDep,
) -> AdminParcelDetailOut:
    """Before pickup: give it to a courier whose vehicle fits, or search again. 409
    ``REASSIGN_NOT_ALLOWED``, ``COURIER_NOT_AVAILABLE`` (also a vehicle that does not fit)."""
    return await flow.admin_reassign(session, storage, actor, parcel_id, body, now)


@public_router.get("/track/{token}", response_model=ParcelTrackingOut, responses=_errors(404))
async def track_parcel(token: str, session: SessionDep) -> ParcelTrackingOut:
    """The recipient's tracking link (no sign-in): status only, no names or addresses."""
    return await flow.track(session, token)
