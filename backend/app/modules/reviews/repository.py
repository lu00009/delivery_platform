import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import Order, OrderStatus, OrderStatusHistory
from app.modules.reviews.models import Review, ReviewTarget


async def customer_order(
    session: AsyncSession, customer_id: uuid.UUID, order_id: uuid.UUID
) -> Order | None:
    order: Order | None = await session.scalar(
        select(Order).where(Order.id == order_id, Order.customer_id == customer_id)
    )
    return order


async def delivered_at(session: AsyncSession, order_id: uuid.UUID) -> datetime | None:
    """When the order moved to ``delivered`` (from its status history)."""
    at: datetime | None = await session.scalar(
        select(func.min(OrderStatusHistory.created_at)).where(
            OrderStatusHistory.order_id == order_id,
            OrderStatusHistory.to_status == OrderStatus.DELIVERED,
        )
    )
    return at


async def exists_for(session: AsyncSession, order_id: uuid.UUID, target: ReviewTarget) -> bool:
    found = await session.scalar(
        select(exists().where(Review.order_id == order_id, Review.target == target))
    )
    return bool(found)


async def add(session: AsyncSession, review: Review) -> Review:
    session.add(review)
    await session.flush()
    return review


async def rating_stats(
    session: AsyncSession, target: ReviewTarget, party_id: uuid.UUID
) -> tuple[Decimal, int]:
    """(average rating, number of reviews) of a merchant or courier; call it after an insert."""
    column = Review.merchant_id if target == ReviewTarget.MERCHANT else Review.courier_id
    row = (
        await session.execute(
            select(func.coalesce(func.avg(Review.rating), 0), func.count()).where(
                column == party_id
            )
        )
    ).one()
    average, count = row
    return Decimal(average), int(count)


async def save(session: AsyncSession) -> None:
    await session.flush()
