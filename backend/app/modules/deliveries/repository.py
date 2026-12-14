import uuid

from sqlalchemy import Float, Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.deliveries.models import DeliveryIssue
from app.modules.merchants.models import Merchant
from app.modules.orders.models import Order, OrderStatus


async def delivery_view(
    session: AsyncSession, order_id: uuid.UUID
) -> Row[Order, Merchant, float, float, float, float] | None:
    """The order, its merchant, the merchant's and the drop-off's latitude / longitude."""
    drop_off = func.geometry(Order.delivery_location)
    shop = func.geometry(Merchant.location)
    result = await session.execute(
        select(
            Order,
            Merchant,
            func.ST_Y(shop, type_=Float),
            func.ST_X(shop, type_=Float),
            func.ST_Y(drop_off, type_=Float),
            func.ST_X(drop_off, type_=Float),
        )
        .join(Merchant, Merchant.id == Order.merchant_id)
        .where(Order.id == order_id)
        .execution_options(populate_existing=True)
    )
    return result.one_or_none()


async def active_order_id_of_courier(
    session: AsyncSession, courier_id: uuid.UUID, statuses: frozenset[OrderStatus]
) -> uuid.UUID | None:
    """The courier's oldest assigned order in one of ``statuses``."""
    order_id: uuid.UUID | None = await session.scalar(
        select(Order.id)
        .where(Order.courier_id == courier_id, Order.status.in_(statuses))
        .order_by(Order.created_at, Order.id)
        .limit(1)
    )
    return order_id


async def add_issue(session: AsyncSession, issue: DeliveryIssue) -> DeliveryIssue:
    session.add(issue)
    await session.flush()
    return issue
