import uuid
from collections.abc import Collection
from datetime import datetime
from typing import Final

from sqlalchemy import ColumnElement, Float, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.db.ids import uuid7
from app.modules.couriers.models import Courier, CourierStatus
from app.modules.dispatch.models import DeliveryOffer, DispatchJob, OfferStatus
from app.modules.merchants.models import Merchant
from app.modules.orders.models import DispatchStatus, Order, OrderStatus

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


# ---------------------------------------------------------------------------
# Jobs


async def reset_job(session: AsyncSession, order_id: uuid.UUID, now: datetime) -> None:
    """Create the order's job, or start it over: no rounds yet, no current offer."""
    fresh = {"started_at": now, "rounds": 0, "last_round_at": None, "current_offer_id": None}
    await session.execute(
        insert(DispatchJob)
        .values(id=uuid7(), order_id=order_id, **fresh)
        .on_conflict_do_update(
            index_elements=[DispatchJob.order_id], set_={**fresh, "updated_at": func.now()}
        )
    )


async def get_job(session: AsyncSession, order_id: uuid.UUID) -> DispatchJob | None:
    job: DispatchJob | None = await session.scalar(
        select(DispatchJob)
        .where(DispatchJob.order_id == order_id)
        .execution_options(populate_existing=True)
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


def _live_offer(now: datetime) -> ColumnElement[bool]:
    """An offer the courier can still accept: open, not timed out, its order still searching."""
    return (
        (DeliveryOffer.status == OfferStatus.OFFERED)
        & (DeliveryOffer.expires_at > now)
        & exists().where(
            Order.id == DeliveryOffer.order_id,
            Order.dispatch_status == DispatchStatus.SEARCHING,
            Order.status.in_(DISPATCHABLE_STATUSES),
        )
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
    session: AsyncSession, courier_id: uuid.UUID, now: datetime
) -> DeliveryOffer | None:
    offer: DeliveryOffer | None = await session.scalar(
        select(DeliveryOffer)
        .where(DeliveryOffer.courier_id == courier_id, _live_offer(now))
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
    session: AsyncSession, courier_id: uuid.UUID, now: datetime
) -> None:
    """Close the courier's ``offered`` rows nobody can accept any more, freeing the unique index."""
    await session.execute(
        update(DeliveryOffer)
        .where(
            DeliveryOffer.courier_id == courier_id,
            DeliveryOffer.status == OfferStatus.OFFERED,
            ~_live_offer(now),
        )
        .values(status=OfferStatus.EXPIRED)
        .execution_options(synchronize_session=False)
    )


async def withdraw_offers_of_order(
    session: AsyncSession, order_id: uuid.UUID
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Expire the order's open offers (it was reassigned, cancelled or failed).

    Returns the (offer id, courier id) of each offer withdrawn.
    """
    result = await session.execute(
        update(DeliveryOffer)
        .where(DeliveryOffer.order_id == order_id, DeliveryOffer.status == OfferStatus.OFFERED)
        .values(status=OfferStatus.EXPIRED)
        .returning(DeliveryOffer.id, DeliveryOffer.courier_id)
        .execution_options(synchronize_session="fetch")
    )
    return [(row[0], row[1]) for row in result.all()]


async def offered_courier_ids(session: AsyncSession, order_id: uuid.UUID) -> set[uuid.UUID]:
    """Every courier this order was ever offered to; none of them is asked again."""
    result = await session.scalars(
        select(DeliveryOffer.courier_id).where(DeliveryOffer.order_id == order_id)
    )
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


def _dispatchable(fresh_after: datetime, now: datetime) -> list[ColumnElement[bool]]:
    """Approved, online, a location newer than ``fresh_after``, free, no open offer."""
    return [
        Courier.status == CourierStatus.APPROVED,
        Courier.is_online.is_(True),
        Courier.last_location_at >= fresh_after,
        ~has_active_order(Courier.id),
        ~exists().where(DeliveryOffer.courier_id == Courier.id, _live_offer(now)),
    ]


async def dispatchable_ids(
    session: AsyncSession, ids: Collection[uuid.UUID], fresh_after: datetime, now: datetime
) -> set[uuid.UUID]:
    """Which of ``ids`` can take an offer right now (no locks)."""
    if not ids:
        return set()
    result = await session.scalars(
        select(Courier.id).where(Courier.id.in_(ids), *_dispatchable(fresh_after, now))
    )
    return set(result)


async def lock_if_dispatchable(
    session: AsyncSession, courier_id: uuid.UUID, fresh_after: datetime, now: datetime
) -> Courier | None:
    """Lock the courier if still dispatchable; None if not, or if another transaction holds it.

    ``SKIP LOCKED``: a courier in the middle of accepting another offer or
    going offline is skipped instead of waited for.
    """
    courier: Courier | None = await session.scalar(
        select(Courier)
        .where(Courier.id == courier_id, *_dispatchable(fresh_after, now))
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


async def orders_with_expired_offers(
    session: AsyncSession, now: datetime, limit: int
) -> list[uuid.UUID]:
    """Orders that have an offer still ``offered`` after its ``expires_at``."""
    result = await session.scalars(
        select(DeliveryOffer.order_id)
        .where(DeliveryOffer.status == OfferStatus.OFFERED, DeliveryOffer.expires_at <= now)
        .group_by(DeliveryOffer.order_id)
        .order_by(func.min(DeliveryOffer.expires_at))
        .limit(limit)
    )
    return list(result)


async def expire_offers_of_order(
    session: AsyncSession, order_id: uuid.UUID, now: datetime
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Expire the order's ``offered`` rows past ``expires_at``; returns (offer id, courier id)."""
    result = await session.execute(
        update(DeliveryOffer)
        .where(
            DeliveryOffer.order_id == order_id,
            DeliveryOffer.status == OfferStatus.OFFERED,
            DeliveryOffer.expires_at <= now,
        )
        .values(status=OfferStatus.EXPIRED)
        .returning(DeliveryOffer.id, DeliveryOffer.courier_id)
        .execution_options(synchronize_session="fetch")
    )
    return [(row[0], row[1]) for row in result.all()]


async def expired_offer_count(session: AsyncSession, order_id: uuid.UUID, now: datetime) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(DeliveryOffer)
        .where(
            DeliveryOffer.order_id == order_id,
            DeliveryOffer.status == OfferStatus.OFFERED,
            DeliveryOffer.expires_at <= now,
        )
    )
    return int(count or 0)
