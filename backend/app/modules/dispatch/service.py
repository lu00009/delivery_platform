"""Courier shifts and locations, delivery offers, the dispatch engine and admin reassignment.

**Shifts.** Approved couriers go online and offline (409
``INVALID_COURIER_STATUS`` otherwise). Going offline is refused while the
courier has an active delivery (an order assigned to them that is not
finished; one an admin marked ``failed`` is finished). Their open offer is
declined (``COURIER_OFFLINE``) and its order moves to the next courier.

**Locations.** At most one per ``LOCATION_INTERVAL_SECONDS`` per courier (429
``RATE_LIMITED``). A point with ``accuracy_m`` over ``MAX_ACCURACY_M``, or not
newer than the stored one, is ignored (200 with ``accepted: false``). A
future ``recorded_at`` counts as now. The point is stored in
``couriers.last_location`` / ``last_location_at`` and, while online, in the
Redis GEO set. While the courier carries an order (``picked_up`` or
``on_the_way``) the point also goes to its customer's WebSocket, at most
every 5 s (``app.modules.realtime.service``). A courier with no point newer
than ``STALE_AFTER`` is never offered an order, even while online.

**The engine, offers and reassignment** are the same for every kind of
courier job and live in ``app.modules.dispatch.jobs``; this module runs them
for orders through ``DISPATCHER`` (``order_jobs.ORDER_JOBS``). Accepting an
order gives it the courier and ``dispatch_status`` ``assigned``; an order
already ``ready_for_pickup`` moves to ``courier_assigned``, in one UPDATE.

Lock order everywhere: order, courier, offer.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Final

import structlog
from redis.asyncio import Redis
from sqlalchemy import Float, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import rate_limit
from app.modules.addresses.repository import point
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.couriers import repository as couriers_repository
from app.modules.couriers.errors import InvalidCourierStatus
from app.modules.couriers.models import Courier, CourierStatus
from app.modules.deliveries import service as deliveries_service
from app.modules.deliveries.schemas import DeliveryOut
from app.modules.dispatch import jobs, repository
from app.modules.dispatch.errors import ActiveDeliveryInProgress, OfferNotFound, ReassignNotAllowed
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.jobs import STALE_AFTER, AdvanceResult, Dispatcher, Outcome
from app.modules.dispatch.models import DeliveryOffer, JobKind
from app.modules.dispatch.order_jobs import ORDER_JOBS
from app.modules.dispatch.parcel_jobs import PARCEL_JOBS
from app.modules.dispatch.repository import DISPATCHABLE_STATUSES
from app.modules.dispatch.schemas import (
    CourierShiftOut,
    CurrentOfferOut,
    CurrentParcelOfferOut,
    DeclineIn,
    LiveCourierOut,
    LiveDeliveryOut,
    LiveMapOut,
    LivePointOut,
    LocationIgnoredReason,
    LocationIn,
    LocationOut,
    NearbyCourierOut,
    OfferDropOffOut,
    OfferMerchantOut,
    OfferOut,
    ParcelOfferAreaOut,
    ParcelOfferOut,
    ReassignIn,
)
from app.modules.merchants.models import Merchant
from app.modules.orders import repository as orders_repository
from app.modules.orders import service as orders_service
from app.modules.orders import state_machine
from app.modules.orders.errors import OrderNotFound
from app.modules.orders.models import Order, OrderItem, OrderStatus
from app.modules.orders.schemas import AdminOrderOut
from app.modules.parcels import repository as parcels_repository
from app.modules.realtime import service as realtime_service
from app.modules.users.models import User
from app.modules.zones import service as zones_service

__all__ = ["DISPATCHER", "AdvanceResult", "Outcome"]

logger = structlog.get_logger(__name__)

S = OrderStatus

MAX_ACCURACY_M: Final = 100
LOCATION_INTERVAL_SECONDS: Final = 3

DECLINE_REASON_OFFLINE = "COURIER_OFFLINE"
AUDIT_ENTITY_TYPE = "order"

# An admin may change the courier until the order leaves the merchant.
REASSIGNABLE_STATUSES: Final = DISPATCHABLE_STATUSES | {S.COURIER_ASSIGNED}

# Every kind of courier job dispatch knows.
DISPATCHER: Final = Dispatcher([ORDER_JOBS, PARCEL_JOBS])


# ---------------------------------------------------------------------------
# Helpers


async def _my_courier(session: AsyncSession, user: User, *, for_update: bool = False) -> Courier:
    return await deliveries_service.my_courier(session, user, for_update=for_update)


def _require_approved(courier: Courier) -> None:
    if courier.status != CourierStatus.APPROVED:
        raise InvalidCourierStatus(
            details={"status": courier.status.value, "allowed": [CourierStatus.APPROVED.value]}
        )


async def _courier_point(
    session: AsyncSession, courier_id: uuid.UUID
) -> tuple[float, float] | None:
    location = func.geometry(Courier.last_location)
    row = (
        await session.execute(
            select(func.ST_Y(location, type_=Float), func.ST_X(location, type_=Float)).where(
                Courier.id == courier_id, Courier.last_location.is_not(None)
            )
        )
    ).one_or_none()
    return (float(row[0]), float(row[1])) if row is not None else None


async def _shift_out(session: AsyncSession, courier: Courier, now: datetime) -> CourierShiftOut:
    return CourierShiftOut(
        status=courier.status,
        is_online=courier.is_online,
        last_location_at=courier.last_location_at,
        dispatchable=courier.is_online and jobs.is_fresh(courier, now),
        active_order_id=await repository.active_order_id(session, courier.id),
    )


# ---------------------------------------------------------------------------
# Shifts and locations


async def go_online(
    session: AsyncSession, geo: CourierGeo, user: User, now: datetime
) -> CourierShiftOut:
    courier = await _my_courier(session, user, for_update=True)
    _require_approved(courier)
    courier.is_online = True
    await couriers_repository.save(session, courier)
    position = await _courier_point(session, courier.id)
    if position is not None and jobs.is_fresh(courier, now):
        await geo.update(courier.id, *position)
    return await _shift_out(session, courier, now)


async def go_offline(
    session: AsyncSession, geo: CourierGeo, user: User, now: datetime
) -> CourierShiftOut:
    courier = await _my_courier(session, user, for_update=True)
    _require_approved(courier)
    active = await DISPATCHER.active_job(session, courier.id)
    if active is not None:
        kind, job_id = active
        raise ActiveDeliveryInProgress(details={f"{kind.value}_id": str(job_id)})
    courier.is_online = False
    await DISPATCHER.decline_all_of_courier(session, courier.id, DECLINE_REASON_OFFLINE, now)
    await couriers_repository.save(session, courier)
    await geo.remove(courier.id)
    return await _shift_out(session, courier, now)


async def update_location(
    session: AsyncSession,
    redis: Redis,
    geo: CourierGeo,
    user: User,
    data: LocationIn,
    now: datetime,
) -> LocationOut:
    await rate_limit.hit(
        redis,
        rate_limit.Limit(
            key=f"rl:courier_location:{user.id}",
            max_requests=1,
            window_seconds=LOCATION_INTERVAL_SECONDS,
        ),
    )
    courier = await _my_courier(session, user, for_update=True)
    _require_approved(courier)

    def ignored(reason: LocationIgnoredReason) -> LocationOut:
        return LocationOut(
            accepted=False, ignored_reason=reason, last_location_at=courier.last_location_at
        )

    if data.accuracy_m > MAX_ACCURACY_M:
        return ignored(LocationIgnoredReason.INACCURATE)
    recorded_at = min(data.recorded_at.astimezone(UTC), now)
    if courier.last_location_at is not None and recorded_at <= courier.last_location_at:
        return ignored(LocationIgnoredReason.STALE)

    courier.last_location = point(data.lat, data.lng)
    courier.last_location_at = recorded_at
    await couriers_repository.save(session, courier)
    if courier.is_online:
        await geo.update(courier.id, data.lat, data.lng)
    try:
        await realtime_service.publish_courier_location(
            session,
            redis,
            courier.id,
            lat=data.lat,
            lng=data.lng,
            recorded_at=recorded_at,
            now=now,
        )
    except Exception:
        # The customer's map misses one point; the location itself is saved.
        logger.warning("dispatch.location_publish_failed", exc_info=True)
    return LocationOut(accepted=True, ignored_reason=None, last_location_at=recorded_at)


# ---------------------------------------------------------------------------
# Offers (courier)


async def _offer_out(session: AsyncSession, offer: DeliveryOffer, now: datetime) -> OfferOut:
    location = func.geometry(Merchant.location)
    drop_off = func.geometry(Order.delivery_location)
    item_count = (
        select(func.coalesce(func.sum(OrderItem.quantity), 0))
        .where(OrderItem.order_id == Order.id)
        .scalar_subquery()
    )
    order, merchant, latitude, longitude, drop_lat, drop_lng, items = (
        await session.execute(
            select(
                Order,
                Merchant,
                func.ST_Y(location, type_=Float),
                func.ST_X(location, type_=Float),
                func.ST_Y(drop_off, type_=Float),
                func.ST_X(drop_off, type_=Float),
                item_count,
            )
            .join(Merchant, Merchant.id == Order.merchant_id)
            .where(Order.id == offer.order_id)
        )
    ).one()
    return OfferOut(
        id=offer.id,
        order_id=order.id,
        short_code=order.short_code,
        status=offer.status,
        expires_at=offer.expires_at,
        seconds_left=max(int((offer.expires_at - now).total_seconds()), 0),
        merchant=OfferMerchantOut(
            id=merchant.id,
            name=merchant.name,
            address_text=merchant.address_text,
            latitude=latitude,
            longitude=longitude,
        ),
        drop_off=OfferDropOffOut(latitude=drop_lat, longitude=drop_lng),
        distance_to_merchant_m=offer.distance_m,
        delivery_distance_m=order.delivery_distance_m,
        courier_earning_santim=order.courier_earning_santim,
        item_count=items,
    )


async def current_offer(session: AsyncSession, user: User, now: datetime) -> CurrentOfferOut:
    courier = await _my_courier(session, user)
    offer = await DISPATCHER.live_offer_of_courier(session, courier.id, now)
    if offer is None or offer.parcel_id is not None:  # parcel offers: current_parcel_offer
        return CurrentOfferOut(offer=None)
    return CurrentOfferOut(offer=await _offer_out(session, offer, now))


async def current_parcel_offer(
    session: AsyncSession, user: User, now: datetime
) -> CurrentParcelOfferOut:
    courier = await _my_courier(session, user)
    offer = await DISPATCHER.live_offer_of_courier(session, courier.id, now)
    if offer is None or offer.parcel_id is None:
        return CurrentParcelOfferOut(offer=None)
    return CurrentParcelOfferOut(offer=await parcel_offer_out(session, offer, now))


# Offer areas are rounded to about 1 km: enough to judge the trip, not to find a door.
AREA_DECIMALS: Final = 2


async def _area(session: AsyncSession, latitude: float, longitude: float) -> ParcelOfferAreaOut:
    return ParcelOfferAreaOut(
        area_name=await zones_service.area_name(session, latitude, longitude),
        latitude=round(latitude, AREA_DECIMALS),
        longitude=round(longitude, AREA_DECIMALS),
    )


async def parcel_offer_out(
    session: AsyncSession, offer: DeliveryOffer, now: datetime
) -> ParcelOfferOut:
    """A parcel offer: areas, size, distances and earning only (no address, name or phone)."""
    if offer.parcel_id is None:
        raise ValueError("not a parcel offer")
    parcel = await parcels_repository.get(session, offer.parcel_id)
    if parcel is None:  # never deleted
        raise OfferNotFound(details={"offer_id": str(offer.id)})
    pickup_lat, pickup_lng, drop_lat, drop_lng = await parcels_repository.coordinates(
        session, parcel.id
    )
    return ParcelOfferOut(
        id=offer.id,
        parcel_id=parcel.id,
        short_code=parcel.short_code,
        status=offer.status,
        expires_at=offer.expires_at,
        seconds_left=max(int((offer.expires_at - now).total_seconds()), 0),
        size=parcel.size,
        pickup=await _area(session, pickup_lat, pickup_lng),
        dropoff=await _area(session, drop_lat, drop_lng),
        distance_to_pickup_m=offer.distance_m,
        distance_m=parcel.distance_m,
        courier_earning_santim=parcel.courier_earning_santim,
    )


async def accept_offer(
    session: AsyncSession, user: User, offer_id: uuid.UUID, now: datetime
) -> DeliveryOut:
    me = await _my_courier(session, user)
    _, order = await DISPATCHER.accept(
        session, me.id, offer_id, state_machine.Actor.from_user(user), now, JobKind.ORDER
    )
    return await deliveries_service.delivery_out(session, order.id)


async def decline_offer(
    session: AsyncSession, user: User, offer_id: uuid.UUID, data: DeclineIn, now: datetime
) -> OfferOut:
    """Decline the open offer; the order moves on to the next courier right after the commit."""
    me = await _my_courier(session, user)
    offer = await DISPATCHER.decline(session, me.id, offer_id, data.reason, now, JobKind.ORDER)
    return await _offer_out(session, offer, now)


# ---------------------------------------------------------------------------
# The engine, for orders (``jobs.Dispatcher``)


async def advance(
    session: AsyncSession, geo: CourierGeo, order_id: uuid.UUID, now: datetime
) -> AdvanceResult:
    """One engine run for ``order_id`` in the caller's transaction (the caller commits)."""
    return await DISPATCHER.advance(session, geo, JobKind.ORDER, order_id, now)


async def run_advance(
    sessionmaker: async_sessionmaker[AsyncSession],
    geo: CourierGeo,
    order_id: uuid.UUID,
    now: datetime,
) -> AdvanceResult:
    """``advance`` in its own committed transaction."""
    return await DISPATCHER.run_advance(sessionmaker, geo, JobKind.ORDER, order_id, now)


async def sweep(
    sessionmaker: async_sessionmaker[AsyncSession],
    geo: CourierGeo,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    """Run the engine for every job still searching (``jobs.Dispatcher.sweep``)."""
    return await DISPATCHER.sweep(sessionmaker, geo, clock)


async def sweep_expired_offers(
    sessionmaker: async_sessionmaker[AsyncSession],
    geo: CourierGeo,
    now: datetime,
) -> int:
    """Beat, every 30 s: ``jobs.Dispatcher.sweep_expired_offers``."""
    return await DISPATCHER.sweep_expired_offers(sessionmaker, geo, now)


# ---------------------------------------------------------------------------
# Admin


def _audit_snapshot(order: Order) -> dict[str, Any]:
    return {
        "status": order.status.value,
        "dispatch_status": order.dispatch_status.value,
        "courier_id": str(order.courier_id) if order.courier_id else None,
        "needs_attention": order.needs_attention,
    }


async def reassign(
    session: AsyncSession,
    actor: AdminActor,
    order_id: uuid.UUID,
    data: ReassignIn,
    now: datetime,
) -> AdminOrderOut:
    """Give the order to ``data.courier_id``, or take it from its courier and search again.

    Only before pickup (409 ``REASSIGN_NOT_ALLOWED``). The order's open offers
    are withdrawn, the flag is cleared, and the change is audited.
    """
    order = await orders_repository.lock_order(session, order_id)
    if order is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    if order.status not in REASSIGNABLE_STATUSES:
        raise ReassignNotAllowed(details={"current_status": order.status.value})
    before = _audit_snapshot(order)
    order = await DISPATCHER.reassign(
        session,
        ORDER_JOBS,
        order,
        data.courier_id,
        state_machine.Actor.from_user(actor.user),
        now,
    )

    await record_admin_action(
        session,
        actor,
        action="order.reassign",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=order.id,
        before=before,
        after={**_audit_snapshot(order), "reason": data.reason},
    )
    return await orders_service.admin_order_out(session, order.id)


# ---------------------------------------------------------------------------
# Admin: couriers near an order, live map

NEARBY_LIMIT: Final = 50
LIVE_MAP_LIMIT: Final = 1000


async def couriers_near_order(
    session: AsyncSession, order_id: uuid.UUID, radius_m: int, now: datetime
) -> list[NearbyCourierOut]:
    """Online couriers near the order's merchant, nearest first, for a manual reassignment."""
    order = await orders_repository.get_order(session, order_id)
    if order is None:
        raise OrderNotFound(details={"order_id": str(order_id)})
    rows = await repository.couriers_near(session, order.merchant_id, radius_m, NEARBY_LIMIT)
    fresh_after = now - STALE_AFTER
    out = []
    for courier, phone, latitude, longitude, distance, active in rows:
        # last_location is set, so last_location_at is too (both written together).
        located_at = courier.last_location_at or now
        busy = active is not None and active != order.id
        out.append(
            NearbyCourierOut(
                id=courier.id,
                full_name=courier.full_name,
                vehicle_type=courier.vehicle_type,
                phone=phone,
                rating_avg=float(courier.rating_avg) if courier.rating_avg is not None else None,
                latitude=latitude,
                longitude=longitude,
                last_location_at=located_at,
                distance_m=round(distance),
                location_fresh=located_at >= fresh_after,
                active_order_id=active if busy else None,
                assignable=not busy and courier.id != order.courier_id,
            )
        )
    return out


async def live_map(session: AsyncSession, now: datetime) -> LiveMapOut:
    couriers = await repository.online_couriers(session, LIVE_MAP_LIMIT)
    orders = await repository.live_orders(session, LIVE_MAP_LIMIT)
    fresh_after = now - STALE_AFTER
    return LiveMapOut(
        couriers=[
            LiveCourierOut(
                id=courier.id,
                full_name=courier.full_name,
                vehicle_type=courier.vehicle_type,
                latitude=latitude,
                longitude=longitude,
                last_location_at=courier.last_location_at or now,
                location_fresh=(courier.last_location_at or now) >= fresh_after,
                active_order_id=active_id,
                active_order_short_code=active_code,
            )
            for courier, latitude, longitude, active_id, active_code in couriers
        ],
        deliveries=[
            LiveDeliveryOut(
                order_id=order.id,
                short_code=order.short_code,
                status=order.status,
                dispatch_status=order.dispatch_status,
                needs_attention=order.needs_attention,
                courier_id=order.courier_id,
                merchant_id=order.merchant_id,
                merchant_name=merchant_name,
                pickup=(
                    LivePointOut(latitude=shop_lat, longitude=shop_lng)
                    if shop_lat is not None and shop_lng is not None
                    else None
                ),
                dropoff=LivePointOut(latitude=drop_lat, longitude=drop_lng),
                created_at=order.created_at,
            )
            for order, merchant_name, shop_lat, shop_lng, drop_lat, drop_lng in orders
        ],
        truncated=len(couriers) >= LIVE_MAP_LIMIT or len(orders) >= LIVE_MAP_LIMIT,
        generated_at=now,
    )
