import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from redis.asyncio import Redis

from app.core.errors import ErrorResponse
from app.core.redis import get_redis
from app.db.session import SessionDep
from app.modules.admins.dependencies import OrdersManage, OrdersView
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.deliveries.schemas import DeliveryOut
from app.modules.dispatch import service
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.schemas import (
    CourierShiftOut,
    CurrentOfferOut,
    DeclineIn,
    LiveMapOut,
    LocationIn,
    LocationOut,
    NearbyCourierOut,
    OfferOut,
    ReassignIn,
)
from app.modules.orders.schemas import AdminOrderOut
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/courier", tags=["courier: dispatch"])
admin_router = APIRouter(prefix="/admin/orders", tags=["admin: orders"])
admin_map_router = APIRouter(prefix="/admin/live-map", tags=["admin: live map"])

CourierUser = Annotated[User, Depends(require_roles(UserRole.COURIER))]
RedisDep = Annotated[Redis, Depends(get_redis)]


def get_courier_geo(redis: RedisDep) -> CourierGeo:
    return CourierGeo(redis)


GeoDep = Annotated[CourierGeo, Depends(get_courier_geo)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


# ---------------------------------------------------------------------------
# Shift and location


@router.post("/online", response_model=CourierShiftOut, responses=_errors(401, 403, 404, 409))
async def go_online(
    user: CourierUser, session: SessionDep, geo: GeoDep, now: NowDep
) -> CourierShiftOut:
    """Start receiving offers. Approved couriers only (409 ``INVALID_COURIER_STATUS``).

    Offers come only while a location newer than 2 minutes is on record
    (``dispatchable``): send ``POST /courier/location`` regularly.
    """
    return await service.go_online(session, geo, user, now)


@router.post("/offline", response_model=CourierShiftOut, responses=_errors(401, 403, 404, 409))
async def go_offline(
    user: CourierUser, session: SessionDep, geo: GeoDep, now: NowDep
) -> CourierShiftOut:
    """Stop receiving offers; an open offer is declined.

    409 ``ACTIVE_DELIVERY_IN_PROGRESS`` while the courier has an unfinished
    delivery (one an admin marked failed is finished).
    """
    return await service.go_offline(session, geo, user, now)


@router.post(
    "/location", response_model=LocationOut, responses=_errors(401, 403, 404, 409, 422, 429)
)
async def update_location(
    body: LocationIn,
    user: CourierUser,
    session: SessionDep,
    redis: RedisDep,
    geo: GeoDep,
    now: NowDep,
) -> LocationOut:
    """Report the courier's position: at most one call every 3 s (429 ``RATE_LIMITED``).

    Points not newer than the stored one (``STALE``) or with ``accuracy_m``
    over 100 (``INACCURATE``) are ignored: 200 with ``accepted: false``.
    """
    return await service.update_location(session, redis, geo, user, body, now)


# ---------------------------------------------------------------------------
# Offers


@router.get("/offers/current", response_model=CurrentOfferOut, responses=_errors(401, 403, 404))
async def current_offer(user: CourierUser, session: SessionDep, now: NowDep) -> CurrentOfferOut:
    """The offer waiting for this courier's answer, if any."""
    return await service.current_offer(session, user, now)


@router.post(
    "/offers/{offer_id}/accept",
    response_model=DeliveryOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def accept_offer(
    offer_id: uuid.UUID, user: CourierUser, session: SessionDep, now: NowDep
) -> DeliveryOut:
    """Take the order. Atomic: of two couriers accepting one order, exactly one wins.

    409 ``OFFER_EXPIRED`` (timed out, declined, withdrawn) or
    ``ALREADY_ASSIGNED`` (another courier won); ``COURIER_BUSY`` /
    ``COURIER_NOT_AVAILABLE`` if the caller cannot take it. 404
    ``OFFER_NOT_FOUND`` for another courier's offer.
    """
    return await service.accept_offer(session, user, offer_id, now)


@router.post(
    "/offers/{offer_id}/decline",
    response_model=OfferOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def decline_offer(
    offer_id: uuid.UUID, body: DeclineIn, user: CourierUser, session: SessionDep, now: NowDep
) -> OfferOut:
    """Decline the offer; the order is offered to the next courier at once."""
    return await service.decline_offer(session, user, offer_id, body, now)


# ---------------------------------------------------------------------------
# Admin


@admin_router.post(
    "/{order_id}/reassign",
    response_model=AdminOrderOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def reassign(
    order_id: uuid.UUID, body: ReassignIn, actor: OrdersManage, session: SessionDep, now: NowDep
) -> AdminOrderOut:
    """Give the order to ``courier_id``, or (null) take it from its courier and search again.

    Only before pickup (409 ``REASSIGN_NOT_ALLOWED``). The courier must be
    approved and online (409 ``COURIER_NOT_AVAILABLE``) and free (409
    ``COURIER_BUSY``). Clears ``needs_attention``. Audited.
    """
    return await service.reassign(session, actor, order_id, body, now)


@admin_router.get(
    "/{order_id}/couriers",
    response_model=list[NearbyCourierOut],
    responses=_errors(401, 403, 404, 422),
)
async def couriers_near_order(
    order_id: uuid.UUID,
    _actor: OrdersManage,
    session: SessionDep,
    now: NowDep,
    radius_m: Annotated[
        int, Query(ge=500, le=50_000, description="Search radius around the merchant.")
    ] = 10_000,
) -> list[NearbyCourierOut]:
    """Online couriers near the order's merchant, nearest first (at most 50), for a reassignment.

    ``assignable`` couriers can be passed to ``POST /reassign``; busy ones
    show their ``active_order_id``.
    """
    return await service.couriers_near_order(session, order_id, radius_m, now)


@admin_map_router.get("", response_model=LiveMapOut, responses=_errors(401, 403))
async def live_map(_actor: OrdersView, session: SessionDep, now: NowDep) -> LiveMapOut:
    """Online couriers with their last location, and orders from accepted to on the way.

    Meant to be polled about every 10 s; each list holds at most 1000 rows
    (``truncated``).
    """
    return await service.live_map(session, now)
