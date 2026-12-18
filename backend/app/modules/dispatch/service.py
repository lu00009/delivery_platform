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

**The engine** (``advance``) runs for one order with the order row locked,
so one run at a time works on it. It is queued when the merchant accepts
(``dispatch.start``), when an offer is declined, when an offer's time is up,
and by the beat sweep for every order still searching. Each run:

1. stops if the order no longer needs a courier (assigned, final, or not
   accepted yet), withdrawing any open offer;
2. flags the order ``needs_attention`` (``NO_COURIER_FOUND``) once the search
   has run for ``ATTENTION_AFTER`` (15 min); it is never cancelled
   automatically and the search goes on;
3. waits while the current offer is open and not timed out; expires it
   once it is;
4. runs the next round when due: right after an offer ended, or
   ``RETRY_INTERVAL`` after a round that found nobody. Rounds 1 to
   ``NARROW_ROUNDS`` search ``RADIUS_M``, later rounds ``WIDE_RADIUS_M``. A
   round takes the couriers in the GEO set within the radius of the
   merchant, nearest first, confirms each in the database (approved, online,
   fresh location, no active order, no open offer, never offered this
   order), locks the first that still qualifies (``SKIP LOCKED``) and offers
   it the order for ``courier_offer_timeout_sec``.

**Accepting** locks the order, then the courier, then the offer. The offer
must still be open and in time (409 ``OFFER_EXPIRED``) and the order still
without a courier (409 ``ALREADY_ASSIGNED``): of two couriers accepting the
same order, exactly one wins. The order gets the courier and
``dispatch_status`` ``assigned``; an order already ``ready_for_pickup``
moves to ``courier_assigned``. Both happen in one UPDATE.

Lock order everywhere: order, courier, offer.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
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
from app.modules.couriers.errors import CourierNotFound, InvalidCourierStatus
from app.modules.couriers.models import Courier, CourierStatus
from app.modules.deliveries import service as deliveries_service
from app.modules.deliveries.schemas import DeliveryOut
from app.modules.dispatch import repository, start
from app.modules.dispatch.errors import (
    ActiveDeliveryInProgress,
    AlreadyAssigned,
    CourierBusy,
    CourierNotAvailable,
    OfferExpired,
    OfferNotFound,
    ReassignNotAllowed,
)
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import DeliveryOffer, DispatchJob, OfferStatus
from app.modules.dispatch.repository import DISPATCHABLE_STATUSES
from app.modules.dispatch.schemas import (
    CourierShiftOut,
    CurrentOfferOut,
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
    ReassignIn,
)
from app.modules.merchants.models import Merchant
from app.modules.orders import attention, event_types, state_machine
from app.modules.orders import repository as orders_repository
from app.modules.orders import service as orders_service
from app.modules.orders.errors import OrderNotFound
from app.modules.orders.models import AttentionReason, DispatchStatus, Order, OrderItem, OrderStatus
from app.modules.orders.schemas import AdminOrderOut
from app.modules.platform_settings import repository as settings_repository
from app.modules.platform_settings.models import DEFAULT_VALUES
from app.modules.realtime import service as realtime_service
from app.modules.users.models import User

logger = structlog.get_logger(__name__)

S = OrderStatus

STALE_AFTER: Final = timedelta(minutes=2)
MAX_ACCURACY_M: Final = 100
LOCATION_INTERVAL_SECONDS: Final = 3

RADIUS_M: Final = 5_000
WIDE_RADIUS_M: Final = 8_000
NARROW_ROUNDS: Final = 3
ATTENTION_AFTER: Final = timedelta(minutes=15)
RETRY_INTERVAL: Final = timedelta(seconds=30)
# GEO hits looked at per round, nearest first.
CANDIDATE_LIMIT: Final = 50
# The offer's own timer fires a little after expires_at, so the run sees it expired.
OFFER_TIMER_SLACK_SECONDS: Final = 1
SWEEP_BATCH: Final = 500
_DEFAULT_OFFER_TIMEOUT_SEC: Final = int(str(DEFAULT_VALUES["courier_offer_timeout_sec"]))

DECLINE_REASON_OFFLINE = "COURIER_OFFLINE"
EVENT_COURIER_OFFERED = event_types.COURIER_OFFERED
EVENT_COURIER_ASSIGNED = event_types.COURIER_ASSIGNED
EVENT_DISPATCH_RESTARTED = event_types.DISPATCH_RESTARTED
AUDIT_ENTITY_TYPE = "order"

# An admin may change the courier until the order leaves the merchant.
REASSIGNABLE_STATUSES: Final = DISPATCHABLE_STATUSES | {S.COURIER_ASSIGNED}


# ---------------------------------------------------------------------------
# Helpers


async def _my_courier(session: AsyncSession, user: User, *, for_update: bool = False) -> Courier:
    return await deliveries_service.my_courier(session, user, for_update=for_update)


def _require_approved(courier: Courier) -> None:
    if courier.status != CourierStatus.APPROVED:
        raise InvalidCourierStatus(
            details={"status": courier.status.value, "allowed": [CourierStatus.APPROVED.value]}
        )


def _is_fresh(courier: Courier, now: datetime) -> bool:
    return courier.last_location_at is not None and courier.last_location_at >= now - STALE_AFTER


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
        dispatchable=courier.is_online and _is_fresh(courier, now),
        active_order_id=await repository.active_order_id(session, courier.id),
    )


async def _offer_timeout_sec(session: AsyncSession) -> int:
    row = await settings_repository.get_latest(session)
    if row is None:
        logger.warning("dispatch.offer_timeout_default_used")
        return _DEFAULT_OFFER_TIMEOUT_SEC
    return row.courier_offer_timeout_sec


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
    if position is not None and _is_fresh(courier, now):
        await geo.update(courier.id, *position)
    return await _shift_out(session, courier, now)


async def go_offline(
    session: AsyncSession, geo: CourierGeo, user: User, now: datetime
) -> CourierShiftOut:
    courier = await _my_courier(session, user, for_update=True)
    _require_approved(courier)
    active = await repository.active_order_id(session, courier.id)
    if active is not None:
        raise ActiveDeliveryInProgress(details={"order_id": str(active)})
    courier.is_online = False
    for offer in await repository.lock_open_offers_of_courier(session, courier.id):
        offer.status = OfferStatus.DECLINED
        offer.responded_at = now
        offer.decline_reason = DECLINE_REASON_OFFLINE
        start.queue_advance(session, offer.order_id)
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
    offer = await repository.live_offer_of_courier(session, courier.id, now)
    return CurrentOfferOut(offer=await _offer_out(session, offer, now) if offer else None)


async def _assign(
    session: AsyncSession,
    order: Order,
    courier_id: uuid.UUID,
    mover: state_machine.Actor,
    extra: Callable[[Order], None] | None = None,
) -> Order:
    """Give the locked order to ``courier_id`` in one UPDATE.

    An order already ``ready_for_pickup`` moves to ``courier_assigned`` as
    ``mover`` (system or admin); otherwise only the courier columns change.
    """

    def set_courier(o: Order) -> None:
        o.courier_id = courier_id
        o.dispatch_status = DispatchStatus.ASSIGNED
        o.courier_arrived_merchant_at = None
        if extra is not None:
            extra(o)

    if order.status == S.READY_FOR_PICKUP:
        return await state_machine.transition(
            session, order.id, S.COURIER_ASSIGNED, mover, extra_changes=set_courier
        )
    set_courier(order)
    await orders_repository.save(session)
    return order


async def accept_offer(
    session: AsyncSession, user: User, offer_id: uuid.UUID, now: datetime
) -> DeliveryOut:
    me = await _my_courier(session, user)
    found = await repository.get_offer(session, offer_id)
    if found is None or found.courier_id != me.id:
        raise OfferNotFound(details={"offer_id": str(offer_id)})

    order = await orders_repository.lock_order(session, found.order_id)
    courier = await couriers_repository.get(session, me.id, for_update=True)
    offer = await repository.lock_offer(session, offer_id)
    if order is None or courier is None or offer is None:  # never deleted
        raise OfferNotFound(details={"offer_id": str(offer_id)})
    if offer.status != OfferStatus.OFFERED or offer.expires_at <= now:
        raise OfferExpired(details={"offer_id": str(offer.id), "status": offer.status.value})
    if order.courier_id is not None:
        raise AlreadyAssigned(details={"order_id": str(order.id)})
    if (
        order.dispatch_status != DispatchStatus.SEARCHING
        or order.status not in DISPATCHABLE_STATUSES
    ):
        raise OfferExpired(details={"offer_id": str(offer.id), "status": offer.status.value})
    if courier.status != CourierStatus.APPROVED or not courier.is_online:
        raise CourierNotAvailable(
            details={"status": courier.status.value, "is_online": courier.is_online}
        )
    active = await repository.active_order_id(session, courier.id)
    if active is not None:
        raise CourierBusy(details={"order_id": str(active)})

    offer.status = OfferStatus.ACCEPTED
    offer.responded_at = now
    order = await _assign(session, order, courier.id, state_machine.Actor.system())
    await couriers_repository.adjust_order_count(session, courier.id, +1)
    await state_machine.record_event(
        session,
        order,
        EVENT_COURIER_ASSIGNED,
        state_machine.Actor.from_user(user),
        {"offer_id": str(offer.id)},
    )
    return await deliveries_service.delivery_out(session, order.id)


async def decline_offer(
    session: AsyncSession, user: User, offer_id: uuid.UUID, data: DeclineIn, now: datetime
) -> OfferOut:
    """Decline the open offer; the order moves on to the next courier right after the commit."""
    me = await _my_courier(session, user)
    offer = await repository.lock_offer(session, offer_id)
    if offer is None or offer.courier_id != me.id:
        raise OfferNotFound(details={"offer_id": str(offer_id)})
    if offer.status != OfferStatus.OFFERED or offer.expires_at <= now:
        raise OfferExpired(details={"offer_id": str(offer.id), "status": offer.status.value})
    offer.status = OfferStatus.DECLINED
    offer.responded_at = now
    offer.decline_reason = data.reason
    await session.flush()
    start.queue_advance(session, offer.order_id)
    return await _offer_out(session, offer, now)


# ---------------------------------------------------------------------------
# The engine


class Outcome(StrEnum):
    # The order no longer needs a courier.
    STOPPED = "stopped"
    # An offer is open and in time.
    WAITING = "waiting"
    # The last round found nobody and the next is not due yet.
    NOT_DUE = "not_due"
    OFFERED = "offered"
    NO_COURIER = "no_courier"


@dataclass(frozen=True)
class AdvanceResult:
    outcome: Outcome
    offer: DeliveryOffer | None = None


async def _flag_if_overdue(
    session: AsyncSession, order: Order, job: DispatchJob, now: datetime
) -> None:
    if order.needs_attention or now - job.started_at < ATTENTION_AFTER:
        return
    await attention.flag(
        session,
        order,
        AttentionReason.NO_COURIER_FOUND.value,
        state_machine.Actor.system(),
        now,
        {"rounds": job.rounds},
    )
    logger.warning("dispatch.no_courier_found", order_id=str(order.id), rounds=job.rounds)


async def _run_round(
    session: AsyncSession, geo: CourierGeo, order: Order, job: DispatchJob, now: datetime
) -> DeliveryOffer | None:
    job.rounds += 1
    job.last_round_at = now
    job.current_offer_id = None
    radius = RADIUS_M if job.rounds <= NARROW_ROUNDS else WIDE_RADIUS_M

    latitude, longitude = await repository.merchant_point(session, order.merchant_id)
    hits = await geo.nearby(latitude, longitude, radius, CANDIDATE_LIMIT)
    ids = [hit.courier_id for hit in hits]
    offline = await repository.offline_ids(session, ids)
    await geo.remove(*offline)
    asked = await repository.offered_courier_ids(session, order.id)
    fresh_after = now - STALE_AFTER
    candidates = await repository.dispatchable_ids(
        session, [i for i in ids if i not in offline and i not in asked], fresh_after, now
    )

    offer = None
    timeout = await _offer_timeout_sec(session)
    for hit in hits:
        if hit.courier_id not in candidates:
            continue
        courier = await repository.lock_if_dispatchable(session, hit.courier_id, fresh_after, now)
        if courier is None:
            continue
        await repository.expire_dead_offers_of_courier(session, courier.id, now)
        offer = await repository.add_offer(
            session,
            DeliveryOffer(
                order_id=order.id,
                courier_id=courier.id,
                round=job.rounds,
                radius_m=radius,
                distance_m=round(hit.distance_m),
                expires_at=now + timedelta(seconds=timeout),
            ),
        )
        if offer is not None:
            break

    if offer is not None:
        job.current_offer_id = offer.id
    await session.flush()
    if offer is None:
        logger.info(
            "dispatch.round_empty", order_id=str(order.id), round=job.rounds, radius_m=radius
        )
        return None
    start.queue_advance(session, order.id, countdown=timeout + OFFER_TIMER_SLACK_SECONDS)
    await state_machine.record_event(
        session,
        order,
        EVENT_COURIER_OFFERED,
        state_machine.Actor.system(),
        {
            "offer_id": str(offer.id),
            "offered_courier_id": str(offer.courier_id),
            "expires_at": offer.expires_at.isoformat(),
            "round": offer.round,
        },
    )
    return offer


async def advance(
    session: AsyncSession, geo: CourierGeo, order_id: uuid.UUID, now: datetime
) -> AdvanceResult:
    """One engine run for ``order_id`` in the caller's transaction (the caller commits)."""
    order = await orders_repository.lock_order(session, order_id)
    if order is None:
        return AdvanceResult(Outcome.STOPPED)
    if (
        order.dispatch_status != DispatchStatus.SEARCHING
        or order.status not in DISPATCHABLE_STATUSES
    ):
        withdrawn = await repository.withdraw_offers_of_order(session, order.id)
        await state_machine.record_offers_revoked(
            session, order, withdrawn, event_types.REVOKED_WITHDRAWN, state_machine.Actor.system()
        )
        return AdvanceResult(Outcome.STOPPED)

    job = await repository.get_job(session, order.id)
    if job is None:  # searching orders always have one; repair rather than stall
        await repository.reset_job(session, order.id, now)
        job = await repository.get_job(session, order.id)
        if job is None:
            raise RuntimeError("dispatch job was not created")
    await _flag_if_overdue(session, order, job, now)

    if job.current_offer_id is not None:
        current = await repository.lock_offer(session, job.current_offer_id)
        if current is not None and current.status == OfferStatus.OFFERED:
            if current.expires_at > now:
                return AdvanceResult(Outcome.WAITING, current)
            current.status = OfferStatus.EXPIRED
            await state_machine.record_offers_revoked(
                session,
                order,
                [(current.id, current.courier_id)],
                event_types.REVOKED_EXPIRED,
                state_machine.Actor.system(),
            )
    elif job.last_round_at is not None and now < job.last_round_at + RETRY_INTERVAL:
        return AdvanceResult(Outcome.NOT_DUE)

    offer = await _run_round(session, geo, order, job, now)
    return AdvanceResult(Outcome.OFFERED, offer) if offer else AdvanceResult(Outcome.NO_COURIER)


async def run_advance(
    sessionmaker: async_sessionmaker[AsyncSession],
    geo: CourierGeo,
    order_id: uuid.UUID,
    now: datetime,
) -> AdvanceResult:
    """``advance`` in its own committed transaction (the Celery task)."""
    async with sessionmaker() as session:
        result = await advance(session, geo, order_id, now)
        await session.commit()
    return result


async def sweep(
    sessionmaker: async_sessionmaker[AsyncSession],
    geo: CourierGeo,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    """Run the engine for every order still searching; one transaction each. Returns the count.

    Catches timers and decline follow-ups that were lost, and paces the
    retries after empty rounds. One order failing does not stop the others.
    """
    async with sessionmaker() as session:
        order_ids = await repository.searching_order_ids(session, SWEEP_BATCH)
    done = 0
    for order_id in order_ids:
        try:
            await run_advance(sessionmaker, geo, order_id, clock())
        except Exception:
            logger.exception("dispatch.sweep_order_failed", order_id=str(order_id))
            continue
        done += 1
    return done


async def sweep_expired_offers(
    sessionmaker: async_sessionmaker[AsyncSession],
    geo: CourierGeo,
    now: datetime,
) -> int:
    """Beat, every 30 s: expire offers still ``offered`` past ``expires_at`` and move dispatch on.

    Catches offer timers that were lost. Per order, in one transaction with
    the order locked: an engine run (which expires the current offer and asks
    the next courier, or stops if the order no longer searches), then any
    other stale ``offered`` row of the order is expired. Returns the offers expired.
    """
    async with sessionmaker() as session:
        order_ids = await repository.orders_with_expired_offers(session, now, SWEEP_BATCH)
    expired = errors = 0
    for order_id in order_ids:
        try:
            async with sessionmaker() as session:
                before = await repository.expired_offer_count(session, order_id, now)
                await advance(session, geo, order_id, now)
                order = await orders_repository.lock_order(session, order_id)
                leftovers = await repository.expire_offers_of_order(session, order_id, now)
                if order is not None and leftovers:
                    await state_machine.record_offers_revoked(
                        session,
                        order,
                        leftovers,
                        event_types.REVOKED_EXPIRED,
                        state_machine.Actor.system(),
                    )
                await session.commit()
            expired += before
        except Exception:
            errors += 1
            logger.exception("dispatch.sweep_expired_offer_failed", order_id=str(order_id))
    logger.info(
        "dispatch.sweep_expired_offers", orders=len(order_ids), expired=expired, errors=errors
    )
    return expired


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
    previous = order.courier_id
    admin = state_machine.Actor.from_user(actor.user)
    withdrawn = await repository.withdraw_offers_of_order(session, order.id)
    await state_machine.record_offers_revoked(
        session, order, withdrawn, event_types.REVOKED_WITHDRAWN, admin
    )

    if data.courier_id is not None:
        courier = await couriers_repository.get(session, data.courier_id, for_update=True)
        if courier is None:
            raise CourierNotFound(details={"courier_id": str(data.courier_id)})
        if courier.status != CourierStatus.APPROVED or not courier.is_online:
            raise CourierNotAvailable(
                details={"status": courier.status.value, "is_online": courier.is_online}
            )
        active = await repository.active_order_id(session, courier.id)
        if active is not None and active != order.id:
            raise CourierBusy(details={"order_id": str(active)})
        order = await _assign(session, order, courier.id, admin, attention.clear_flag)
        if previous != courier.id:
            if previous is not None:
                await couriers_repository.adjust_order_count(session, previous, -1)
            await couriers_repository.adjust_order_count(session, courier.id, +1)
        await state_machine.record_event(
            session,
            order,
            EVENT_COURIER_ASSIGNED,
            admin,
            {"previous_courier_id": str(previous)},
        )
    else:

        def unassign(o: Order) -> None:
            o.courier_id = None
            o.dispatch_status = DispatchStatus.SEARCHING
            o.courier_arrived_merchant_at = None
            attention.clear_flag(o)

        if order.status == S.COURIER_ASSIGNED:
            order = await state_machine.transition(
                session, order.id, S.READY_FOR_PICKUP, admin, extra_changes=unassign
            )
        else:
            unassign(order)
            await orders_repository.save(session)
        if previous is not None:
            await couriers_repository.adjust_order_count(session, previous, -1)
        await start.start(session, order.id, now)
        await state_machine.record_event(
            session,
            order,
            EVENT_DISPATCH_RESTARTED,
            admin,
            {"previous_courier_id": str(previous) if previous else None},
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
