import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import Order, OrderStatus

# The customer sees the courier move only once their order left the merchant.
LOCATION_SHARED_STATUSES = (OrderStatus.PICKED_UP, OrderStatus.ON_THE_WAY)


async def order_being_delivered(
    session: AsyncSession, courier_id: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID] | None:
    """(order id, customer id) of the courier's order on its way to the customer, if any."""
    row = (
        await session.execute(
            select(Order.id, Order.customer_id)
            .where(Order.courier_id == courier_id, Order.status.in_(LOCATION_SHARED_STATUSES))
            .order_by(Order.id)
            .limit(1)
        )
    ).one_or_none()
    return (row[0], row[1]) if row is not None else None
