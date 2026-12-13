"""Couriers on shift, accepted orders and engine runs, shared by the dispatch and delivery tests.

Distances: the merchant from ``insert_parties`` is at ``ADAMA``; 0.01 degree
of latitude is about 1.1 km.
"""

import uuid
from datetime import datetime, timedelta

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.repository import point
from app.modules.couriers.models import Courier, CourierStatus
from app.modules.dispatch import service
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import DeliveryOffer, DispatchJob, OfferStatus
from app.modules.orders import state_machine
from app.modules.orders.models import Order, OrderStatus
from app.modules.orders.state_machine import Actor
from app.modules.users.models import User, UserRole
from tests.factories import make_user_factory
from tests.modules.catalog.helpers import ADAMA, API
from tests.modules.couriers.helpers import insert_courier
from tests.modules.orders.helpers import (
    Parties,
    confirm_paid,
    event_rows,
    insert_order,
    insert_succeeded_payment,
)

COURIER_URL = f"{API}/courier"
ADMIN_ORDERS_URL = f"{API}/admin/orders"
KM_IN_LATITUDE = 1 / 111.2


def offer_url(offer_id: object, action: str) -> str:
    return f"{COURIER_URL}/offers/{offer_id}/{action}"


def delivery_url(order_id: object, action: str) -> str:
    return f"{COURIER_URL}/orders/{order_id}/{action}"


def admin_order_url(order_id: object, action: str) -> str:
    return f"{ADMIN_ORDERS_URL}/{order_id}/{action}"


def north_of_merchant(km: float) -> tuple[float, float]:
    return ADAMA[0] + km * KM_IN_LATITUDE, ADAMA[1]


async def put_on_shift(
    session: AsyncSession,
    geo: CourierGeo,
    courier: Courier,
    *,
    km: float,
    seen_at: datetime,
    online: bool = True,
) -> Courier:
    """The courier online (or not), last seen ``km`` north of the merchant at ``seen_at``."""
    latitude, longitude = north_of_merchant(km)
    courier.is_online = online
    courier.last_location = point(latitude, longitude)
    courier.last_location_at = seen_at
    await session.flush()
    await geo.update(courier.id, latitude, longitude)
    return courier


async def add_courier(
    session: AsyncSession,
    geo: CourierGeo,
    *,
    km: float,
    seen_at: datetime,
    online: bool = True,
    status: CourierStatus = CourierStatus.APPROVED,
) -> tuple[User, Courier]:
    """Another courier with its user, on shift ``km`` from the merchant."""
    user = await make_user_factory(session)(role=UserRole.COURIER)
    courier = await insert_courier(session, user, status=status, with_documents=False)
    if status is CourierStatus.APPROVED:
        await put_on_shift(session, geo, courier, km=km, seen_at=seen_at, online=online)
    return user, courier


async def accepted_order(session: AsyncSession, parties: Parties) -> Order:
    """A paid order the merchant has just accepted: the courier search has started."""
    order = await insert_order(session, parties.customer, parties.merchant)
    await insert_succeeded_payment(session, order.checkout_group_id)
    await confirm_paid(session, [order.id])
    return await state_machine.transition(
        session, order.id, OrderStatus.ACCEPTED, Actor.from_user(parties.owner)
    )


async def to_status(
    session: AsyncSession, parties: Parties, order_id: uuid.UUID, target: OrderStatus
) -> Order:
    """Walk an accepted order on as the merchant (preparing, ready_for_pickup)."""
    path = {
        OrderStatus.PREPARING: [OrderStatus.PREPARING],
        OrderStatus.READY_FOR_PICKUP: [OrderStatus.PREPARING, OrderStatus.READY_FOR_PICKUP],
    }[target]
    order = await session.get_one(Order, order_id)
    for status in path:
        order = await state_machine.transition(
            session, order_id, status, Actor.from_user(parties.owner)
        )
    return order


async def run(
    session: AsyncSession, geo: CourierGeo, order_id: uuid.UUID, now: datetime
) -> service.AdvanceResult:
    return await service.advance(session, geo, order_id, now)


async def offers_of(session: AsyncSession, order_id: uuid.UUID) -> list[DeliveryOffer]:
    result = await session.scalars(
        select(DeliveryOffer)
        .where(DeliveryOffer.order_id == order_id)
        .order_by(DeliveryOffer.round, DeliveryOffer.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def job_of(session: AsyncSession, order_id: uuid.UUID) -> DispatchJob:
    job = await session.scalar(
        select(DispatchJob)
        .where(DispatchJob.order_id == order_id)
        .execution_options(populate_existing=True)
    )
    assert job is not None
    return job


async def fresh_order(session: AsyncSession, order_id: uuid.UUID) -> Order:
    order = await session.scalar(
        select(Order).where(Order.id == order_id).execution_options(populate_existing=True)
    )
    assert order is not None
    return order


async def fresh_courier(session: AsyncSession, courier_id: uuid.UUID) -> Courier:
    courier = await session.scalar(
        select(Courier).where(Courier.id == courier_id).execution_options(populate_existing=True)
    )
    assert courier is not None
    return courier


async def assign_through_offer(
    session: AsyncSession,
    geo: CourierGeo,
    order_id: uuid.UUID,
    courier: Courier,
    courier_user: User,
    now: datetime,
) -> Order:
    """Offer the order to ``courier`` (the only one on shift nearby) and accept it."""
    result = await run(session, geo, order_id, now)
    assert result.offer is not None and result.offer.courier_id == courier.id, result
    await service.accept_offer(session, courier_user, result.offer.id, now)
    return await fresh_order(session, order_id)


def is_open(offer: DeliveryOffer) -> bool:
    return offer.status == OfferStatus.OFFERED


def later(now: datetime, seconds: float) -> datetime:
    return now + timedelta(seconds=seconds)


async def geo_members(redis: Redis) -> set[str]:
    members = await redis.zrange("couriers:online", 0, -1)
    return {m.decode() if isinstance(m, bytes) else str(m) for m in members}


async def event_types(session: AsyncSession, order_id: uuid.UUID) -> list[str]:
    return [e.event_type for e in await event_rows(session, order_id)]
