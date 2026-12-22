import uuid
from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Any, Final

from sqlalchemy import ColumnElement, Float, Row, ScalarSelect, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.db.ids import uuid7
from app.modules.couriers.models import Courier, CourierStatus
from app.modules.dispatch.models import DeliveryOffer, DispatchJob, OfferStatus
from app.modules.merchants.models import Merchant
from app.modules.orders.models import DispatchStatus, Order, OrderStatus
from app.modules.users.models import User

# The same set as state_machine.FINAL_STATUSES (asserted in the tests); not imported
# from there because the state machine imports this module.
FINAL_STATUSES: Final = frozenset(
    {OrderStatus.DELIVERED, OrderStatus.CANCELLED, OrderStatus.REJECTED, OrderStatus.FAILED}
)
# The order is still with the merchant: a courier can be searched for and assigned.
DISPATCHABLE_STATUSES: Final = frozenset(
    {OrderStatus.ACCEPTED, OrderStatus.PREPARING, OrderStatus.READY_FOR_PICKUP}
)
OFFER_UNIQUE_INDEX = "uq_delivery_offers_courier_id_offered"

# The column of ``delivery_offers`` / ``dispatch_jobs`` that names a job of one kind.
type OfferColumn = InstrumentedAttribute[Any]
type JobColumn = InstrumentedAttribute[Any]


# ---------------------------------------------------------------------------
# Jobs
#
# Each kind of courier job keys ``dispatch_jobs`` and ``delivery_offers`` with
# its own column (``order_id`` for orders): ``job_column`` / ``offer_column``
# below are those columns, given by the kind's ``jobs.JobSource``.


async def reset_job(
    session: AsyncSession, job_column: JobColumn, job_id: uuid.UUID, now: datetime
) -> None:
    """Create the job's search row, or start it over: no rounds yet, no current offer."""
    fresh = {"started_at": now, "rounds": 0, "last_round_at": None, "current_offer_id": None}
    await session.execute(
        insert(DispatchJob)
        .values(id=uuid7(), **{job_column.key: job_id}, **fresh)
        .on_conflict_do_update(
            index_elements=[job_column], set_={**fresh, "updated_at": func.now()}
        )
    )


async def get_job(
    session: AsyncSession, job_column: JobColumn, job_id: uuid.UUID
) -> DispatchJob | None:
    job: DispatchJob | None = await session.scalar(
        select(DispatchJob).where(job_column == job_id).execution_options(populate_existing=True)
    )
    return job


async def searching_order_ids(session: AsyncSession, limit: int) -> list[uuid.UUID]:
    """Orders whose courier search is running, oldest first."""
    result = await session.scalars(
        select(Order.id)
        .where(
            Order.dispatch_status == DispatchStatus.SEARCHING,
            Order.status.in_(DISPATCHABLE_STATUSES),
        )
        .order_by(Order.id)
        .limit(limit)
    )
    return list(result)


def order_still_searching() -> ColumnElement[bool]:
    """The offer's order still searches for a courier (correlated to ``delivery_offers``)."""
    return exists().where(
        Order.id == DeliveryOffer.order_id,
        Order.dispatch_status == DispatchStatus.SEARCHING,
        Order.status.in_(DISPATCHABLE_STATUSES),
    )


async def merchant_point(session: AsyncSession, merchant_id: uuid.UUID) -> tuple[float, float]:
    """The merchant's (latitude, longitude)."""
    location = func.geometry(Merchant.location)
    row = (
        await session.execute(
            select(func.ST_Y(location, type_=Float), func.ST_X(location, type_=Float)).where(
                Merchant.id == merchant_id
            )
        )
    ).one()
    return float(row[0]), float(row[1])


# ---------------------------------------------------------------------------
# Offers


def live_offer(now: datetime, still_wanted: ColumnElement[bool]) -> ColumnElement[bool]:
    """An offer the courier can still accept: open, not timed out, its job still searching.

    ``still_wanted`` says whether the offer's job still searches (``jobs.Dispatcher``
    builds it from every kind of job).
    """
    return (
        (DeliveryOffer.status == OfferStatus.OFFERED)
        & (DeliveryOffer.expires_at > now)
        & still_wanted
    )


async def get_offer(session: AsyncSession, offer_id: uuid.UUID) -> DeliveryOffer | None:
    offer: DeliveryOffer | None = await session.scalar(
        select(DeliveryOffer)
        .where(DeliveryOffer.id == offer_id)
        .execution_options(populate_existing=True)
    )
    return offer


async def lock_offer(session: AsyncSession, offer_id: uuid.UUID) -> DeliveryOffer | None:
    offer: DeliveryOffer | None = await session.scalar(
        select(DeliveryOffer)
        .where(DeliveryOffer.id == offer_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return offer


async def live_offer_of_courier(
    session: AsyncSession, courier_id: uuid.UUID, live: ColumnElement[bool]
) -> DeliveryOffer | None:
    offer: DeliveryOffer | None = await session.scalar(
        select(DeliveryOffer)
        .where(DeliveryOffer.courier_id == courier_id, live)
        .order_by(DeliveryOffer.id)
        .limit(1)
        .execution_options(populate_existing=True)
    )
    return offer


async def lock_open_offers_of_courier(
    session: AsyncSession, courier_id: uuid.UUID
) -> list[DeliveryOffer]:
    result = await session.scalars(
        select(DeliveryOffer)
        .where(DeliveryOffer.courier_id == courier_id, DeliveryOffer.status == OfferStatus.OFFERED)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(result)


async def expire_dead_offers_of_courier(
    session: AsyncSession, courier_id: uuid.UUID, live: ColumnElement[bool]
) -> None:
    """Close the courier's ``offered`` rows nobody can accept any more, freeing the unique index."""
    await session.execute(
        update(DeliveryOffer)
        .where(
            DeliveryOffer.courier_id == courier_id,
            DeliveryOffer.status == OfferStatus.OFFERED,
            ~live,
        )
        .values(status=OfferStatus.EXPIRED)
        .execution_options(synchronize_session=False)
    )


async def withdraw_offers(
    session: AsyncSession, offer_column: OfferColumn, job_id: uuid.UUID
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Expire the job's open offers (it was reassigned, cancelled or failed).

    Returns the (offer id, courier id) of each offer withdrawn.
    """
    result = await session.execute(
        update(DeliveryOffer)
        .where(offer_column == job_id, DeliveryOffer.status == OfferStatus.OFFERED)
        .values(status=OfferStatus.EXPIRED)
        .returning(DeliveryOffer.id, DeliveryOffer.courier_id)
        .execution_options(synchronize_session="fetch")
    )
    return [(row[0], row[1]) for row in result.all()]


async def withdraw_offers_of_order(
    session: AsyncSession, order_id: uuid.UUID
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """``withdraw_offers`` for an order."""
    return await withdraw_offers(session, DeliveryOffer.order_id, order_id)


async def offered_courier_ids(
    session: AsyncSession, offer_column: OfferColumn, job_id: uuid.UUID
) -> set[uuid.UUID]:
    """Every courier this job was ever offered to; none of them is asked again."""
    result = await session.scalars(select(DeliveryOffer.courier_id).where(offer_column == job_id))
    return set(result)


async def add_offer(session: AsyncSession, offer: DeliveryOffer) -> DeliveryOffer | None:
    """Insert in a savepoint; None if the courier already has an open offer (unique index)."""
    try:
        async with session.begin_nested():
            session.add(offer)
            await session.flush()
    except IntegrityError as exc:
        if offer in session:
            session.expunge(offer)
        if OFFER_UNIQUE_INDEX in str(exc.orig):
            return None
        raise
    return offer


async def jobs_with_expired_offers(
    session: AsyncSession, offer_column: OfferColumn, now: datetime, limit: int
) -> list[uuid.UUID]:
    """Jobs (of the column's kind) with an offer still ``offered`` after its ``expires_at``."""
    result = await session.scalars(
        select(offer_column)
        .where(
            offer_column.is_not(None),
            DeliveryOffer.status == OfferStatus.OFFERED,
            DeliveryOffer.expires_at <= now,
        )
        .group_by(offer_column)
        .order_by(func.min(DeliveryOffer.expires_at))
        .limit(limit)
    )
    return list(result)


def _expired_of(offer_column: OfferColumn, job_id: uuid.UUID, now: datetime) -> list[Any]:
    return [
        offer_column == job_id,
        DeliveryOffer.status == OfferStatus.OFFERED,
        DeliveryOffer.expires_at <= now,
    ]


async def expire_offers_of_job(
    session: AsyncSession, offer_column: OfferColumn, job_id: uuid.UUID, now: datetime
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Expire the job's ``offered`` rows past ``expires_at``; returns (offer id, courier id)."""
    result = await session.execute(
        update(DeliveryOffer)
        .where(*_expired_of(offer_column, job_id, now))
        .values(status=OfferStatus.EXPIRED)
        .returning(DeliveryOffer.id, DeliveryOffer.courier_id)
        .execution_options(synchronize_session="fetch")
    )
    return [(row[0], row[1]) for row in result.all()]


async def expired_offer_count(
    session: AsyncSession, offer_column: OfferColumn, job_id: uuid.UUID, now: datetime
) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(DeliveryOffer)
        .where(*_expired_of(offer_column, job_id, now))
    )
    return int(count or 0)


# ---------------------------------------------------------------------------
# Couriers


def has_active_order(
    courier_id: uuid.UUID | InstrumentedAttribute[uuid.UUID],
) -> ColumnElement[bool]:
    """The courier is assigned to an order that is not finished."""
    return exists().where(Order.courier_id == courier_id, Order.status.not_in(FINAL_STATUSES))


async def active_order_id(session: AsyncSession, courier_id: uuid.UUID) -> uuid.UUID | None:
    order_id: uuid.UUID | None = await session.scalar(
        select(Order.id)
        .where(Order.courier_id == courier_id, Order.status.not_in(FINAL_STATUSES))
        .order_by(Order.id)
        .limit(1)
    )
    return order_id


async def dispatchable_ids(
    session: AsyncSession, ids: Collection[uuid.UUID], conditions: Sequence[ColumnElement[bool]]
) -> set[uuid.UUID]:
    """Which of ``ids`` meet ``conditions`` (from ``jobs.Dispatcher``); no locks."""
    if not ids:
        return set()
    result = await session.scalars(select(Courier.id).where(Courier.id.in_(ids), *conditions))
    return set(result)


async def lock_if_dispatchable(
    session: AsyncSession, courier_id: uuid.UUID, conditions: Sequence[ColumnElement[bool]]
) -> Courier | None:
    """Lock the courier if it still meets ``conditions``; None if not or if it is locked elsewhere.

    ``SKIP LOCKED``: a courier in the middle of accepting another offer or
    going offline is skipped instead of waited for.
    """
    courier: Courier | None = await session.scalar(
        select(Courier)
        .where(Courier.id == courier_id, *conditions)
        .with_for_update(skip_locked=True, of=Courier)
        .execution_options(populate_existing=True)
    )
    return courier


async def offline_ids(session: AsyncSession, ids: Collection[uuid.UUID]) -> set[uuid.UUID]:
    """Which of ``ids`` are not approved and online (or do not exist)."""
    if not ids:
        return set()
    online = set(
        await session.scalars(
            select(Courier.id).where(
                Courier.id.in_(ids),
                Courier.status == CourierStatus.APPROVED,
                Courier.is_online.is_(True),
            )
        )
    )
    return set(ids) - online


# ---------------------------------------------------------------------------
# Admin: couriers near an order, live map

# The order is with the merchant or on its way: what the live map shows.
LIVE_STATUSES: Final = DISPATCHABLE_STATUSES | {
    OrderStatus.COURIER_ASSIGNED,
    OrderStatus.PICKED_UP,
    OrderStatus.ON_THE_WAY,
}


def _active_order[T](column: InstrumentedAttribute[T]) -> ScalarSelect[T]:
    """``column`` of the courier's unfinished order, if any (the lowest id if several)."""
    return (
        select(column)
        .where(Order.courier_id == Courier.id, Order.status.not_in(FINAL_STATUSES))
        .order_by(Order.id)
        .limit(1)
        .correlate(Courier)
        .scalar_subquery()
    )


async def couriers_near(
    session: AsyncSession, merchant_id: uuid.UUID, radius_m: int, limit: int
) -> list[Row[Courier, str | None, float, float, float, uuid.UUID | None]]:
    """Approved, online couriers with a location within ``radius_m`` of the merchant, nearest first.

    Each row: the courier, their login phone, latitude, longitude, distance in
    metres and their unfinished order id (null when free).
    """
    shop = select(Merchant.location).where(Merchant.id == merchant_id).scalar_subquery()
    position = func.geometry(Courier.last_location)
    distance = func.ST_Distance(Courier.last_location, shop)
    result = await session.execute(
        select(
            Courier,
            User.phone,
            func.ST_Y(position, type_=Float),
            func.ST_X(position, type_=Float),
            distance.label("distance_m"),
            _active_order(Order.id),
        )
        .join(User, User.id == Courier.user_id)
        .where(
            Courier.status == CourierStatus.APPROVED,
            Courier.is_online.is_(True),
            Courier.last_location.is_not(None),
            func.ST_DWithin(Courier.last_location, shop, radius_m),
        )
        .order_by(distance, Courier.id)
        .limit(limit)
    )
    return list(result)


async def online_couriers(
    session: AsyncSession, limit: int
) -> list[Row[Courier, float, float, uuid.UUID | None, str | None]]:
    """Online couriers with a location: courier, latitude, longitude, active order id and code."""
    position = func.geometry(Courier.last_location)
    active = _active_order(Order.id)
    active_code = _active_order(Order.short_code)
    result = await session.execute(
        select(
            Courier,
            func.ST_Y(position, type_=Float),
            func.ST_X(position, type_=Float),
            active,
            active_code,
        )
        .where(Courier.is_online.is_(True), Courier.last_location.is_not(None))
        .order_by(Courier.id)
        .limit(limit)
    )
    return list(result)


async def live_orders(
    session: AsyncSession, limit: int
) -> list[Row[Order, str, float | None, float | None, float, float]]:
    """Orders from accepted to on the way, oldest first: order, merchant name, pickup, drop-off."""
    shop = func.geometry(Merchant.location)
    drop_off = func.geometry(Order.delivery_location)
    result = await session.execute(
        select(
            Order,
            Merchant.name,
            func.ST_Y(shop, type_=Float),
            func.ST_X(shop, type_=Float),
            func.ST_Y(drop_off, type_=Float),
            func.ST_X(drop_off, type_=Float),
        )
        .join(Merchant, Merchant.id == Order.merchant_id)
        .where(Order.status.in_(LIVE_STATUSES))
        .order_by(Order.created_at, Order.id)
        .limit(limit)
    )
    return list(result)
