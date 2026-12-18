from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import Courier, CourierStatus
from app.modules.ledger.models import PLATFORM_ACCOUNT, LedgerEntry
from app.modules.merchants.models import Merchant, MerchantStatus
from app.modules.orders.models import Order, OrderStatus, OrderStatusHistory
from app.modules.users.models import User, UserRole, UserStatus


async def count_customers(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role == UserRole.CUSTOMER, User.status != UserStatus.DELETED)
        )
        or 0
    )


async def count_approved_merchants(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(func.count())
            .select_from(Merchant)
            .where(Merchant.status == MerchantStatus.APPROVED)
        )
        or 0
    )


async def count_couriers(session: AsyncSession) -> tuple[int, int]:
    """(approved, online now)."""
    row = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(Courier.is_online.is_(True)),
            ).where(Courier.status == CourierStatus.APPROVED)
        )
    ).one()
    return int(row[0]), int(row[1])


async def orders_by_status(
    session: AsyncSession, start: datetime, end: datetime
) -> dict[OrderStatus, int]:
    rows = await session.execute(
        select(Order.status, func.count())
        .where(Order.created_at >= start, Order.created_at < end)
        .group_by(Order.status)
    )
    return {status: count for status, count in rows}


async def transitions(
    session: AsyncSession, to_status: OrderStatus, start: datetime, end: datetime
) -> tuple[int, int]:
    """Orders that moved to ``to_status`` in [start, end): (count, sum of their totals)."""
    moved = (
        select(OrderStatusHistory.order_id)
        .where(
            OrderStatusHistory.to_status == to_status,
            OrderStatusHistory.created_at >= start,
            OrderStatusHistory.created_at < end,
        )
        .distinct()
        .subquery()
    )
    row = (
        await session.execute(
            select(func.count(), func.coalesce(func.sum(Order.total_santim), 0)).join(
                moved, moved.c.order_id == Order.id
            )
        )
    ).one()
    return int(row[0]), int(row[1])


async def platform_ledger_change(session: AsyncSession, start: datetime, end: datetime) -> int:
    total = await session.scalar(
        select(func.coalesce(func.sum(LedgerEntry.amount_santim), 0)).where(
            LedgerEntry.account == PLATFORM_ACCOUNT,
            LedgerEntry.created_at >= start,
            LedgerEntry.created_at < end,
        )
    )
    return int(total or 0)


async def count_needing_attention(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(func.count()).select_from(Order).where(Order.needs_attention.is_(True))
        )
        or 0
    )
