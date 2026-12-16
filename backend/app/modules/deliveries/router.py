import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.redis import get_redis
from app.db.session import SessionDep
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.deliveries import service
from app.modules.deliveries.otp import DeliveryOtpStore
from app.modules.deliveries.schemas import (
    CurrentDeliveryOut,
    DeliverIn,
    DeliveryHistoryOut,
    DeliveryOut,
    IssueIn,
    IssueOut,
)
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/courier/orders", tags=["courier: deliveries"])
current_router = APIRouter(prefix="/courier/deliveries", tags=["courier: deliveries"])

CourierUser = Annotated[User, Depends(require_roles(UserRole.COURIER))]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_otp_store(redis: Annotated[Redis, Depends(get_redis)]) -> DeliveryOtpStore:
    return DeliveryOtpStore(redis)


OtpStoreDep = Annotated[DeliveryOtpStore, Depends(get_otp_store)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


_STEP_ERRORS = _errors(401, 403, 404, 409, 422)


@router.post("/{order_id}/arrived-at-merchant", response_model=DeliveryOut, responses=_STEP_ERRORS)
async def arrived_at_merchant(
    order_id: uuid.UUID, user: CourierUser, session: SessionDep, now: NowDep
) -> DeliveryOut:
    """The assigned courier is at the merchant. Only the first call records the time.

    404 ``ORDER_NOT_FOUND`` unless the caller is the order's courier; 409
    ``INVALID_DELIVERY_STEP`` once the order has left the merchant.
    """
    return await service.arrived_at_merchant(session, user, order_id, now)


@router.post("/{order_id}/picked-up", response_model=DeliveryOut, responses=_STEP_ERRORS)
async def picked_up(
    order_id: uuid.UUID,
    user: CourierUser,
    session: SessionDep,
    settings: SettingsDep,
    store: OtpStoreDep,
) -> DeliveryOut:
    """The courier has the order: ``picked_up``, then ``on_the_way``.

    The customer's 4-digit delivery code is issued now and shown only in the
    customer's order detail. 409 ``ORDER_NOT_READY`` until the merchant marks
    the order ready.
    """
    return await service.picked_up(session, settings, store, user, order_id)


@router.post("/{order_id}/arrived-at-customer", response_model=DeliveryOut, responses=_STEP_ERRORS)
async def arrived_at_customer(
    order_id: uuid.UUID, user: CourierUser, session: SessionDep, now: NowDep
) -> DeliveryOut:
    """The courier is at the drop-off (``on_the_way`` only). The first call records the time."""
    return await service.arrived_at_customer(session, user, order_id, now)


@router.post("/{order_id}/deliver", response_model=DeliveryOut, responses=_STEP_ERRORS)
async def deliver(
    order_id: uuid.UUID,
    body: DeliverIn,
    user: CourierUser,
    session: SessionDep,
    settings: SettingsDep,
    now: NowDep,
) -> DeliveryOut:
    """``on_the_way`` -> ``delivered``, only with the customer's code.

    422 ``INVALID_DELIVERY_OTP`` (``details.attempts_left``) for a wrong code;
    the fifth wrong code, and every try after it, is 409
    ``DELIVERY_OTP_LOCKED``: the courier must contact support.
    """
    return await service.deliver(session, settings, user, order_id, body, now)


@router.post(
    "/{order_id}/issue",
    response_model=IssueOut,
    status_code=status.HTTP_201_CREATED,
    responses=_STEP_ERRORS,
)
async def report_issue(
    order_id: uuid.UUID, body: IssueIn, user: CourierUser, session: SessionDep, now: NowDep
) -> IssueOut:
    """Report a problem with the delivery; the order is flagged ``needs_attention`` for an admin.

    ``note`` is required with ``OTHER``. ``photo_key`` must be the caller's
    confirmed ``delivery_issue_photo`` upload. 409 ``INVALID_DELIVERY_STEP``
    once the order is finished.
    """
    return await service.report_issue(session, user, order_id, body, now)


@current_router.get(
    "", response_model=Page[DeliveryHistoryOut], responses=_errors(401, 403, 404, 422)
)
async def delivery_history(
    user: CourierUser, session: SessionDep, page: PageParamsDep
) -> Page[DeliveryHistoryOut]:
    """The calling courier's delivered orders, newest delivery first, with what each earned.

    ``courier_earning_santim`` is the order's courier share; refunds or
    adjustments are in ``GET /courier/earnings``. 404 ``COURIER_NOT_FOUND``
    without a courier profile.
    """
    return await service.delivery_history(session, user, page)


@current_router.get(
    "/current",
    response_model=CurrentDeliveryOut,
    responses={
        status.HTTP_204_NO_CONTENT: {"description": "The courier has no active delivery."},
        **_errors(401, 403, 404),
    },
)
async def current_delivery(user: CourierUser, session: SessionDep) -> CurrentDeliveryOut | Response:
    """The courier's active order (assigned, not yet delivered) and its ``current_step``.

    204 when there is none. Lets the app resume a delivery after a restart.
    404 ``COURIER_NOT_FOUND`` without a courier profile.
    """
    out = await service.current_delivery(session, user)
    if out is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return out
