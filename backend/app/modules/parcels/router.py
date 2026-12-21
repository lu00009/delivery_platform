import uuid
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status
from redis.asyncio import Redis

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.redis import get_redis
from app.db.session import SessionDep
from app.modules.admins.dependencies import OrdersView
from app.modules.auth.dependencies import require_roles
from app.modules.auth.errors import PhoneRequired
from app.modules.browse.router import NowDep
from app.modules.idempotency.dependencies import IdempotencyKeyHeader
from app.modules.parcels import service
from app.modules.parcels.models import ParcelSize, ParcelStatus
from app.modules.parcels.schemas import (
    AdminParcelSummaryOut,
    ParcelCreateIn,
    ParcelDetailOut,
    ParcelQuoteIn,
    ParcelQuoteOut,
    ParcelSummaryOut,
)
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
) -> Page[AdminParcelSummaryOut]:
    """Parcels for admins (``orders.view``), newest first.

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
    )
