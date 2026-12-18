import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ColumnElement, Select, UnaryExpression, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import Order, OrderStatus
from app.modules.users.models import User, UserRole, UserStatus


class CustomerSort(StrEnum):
    CREATED_AT = "created_at"
    CREATED_AT_DESC = "-created_at"
    NAME = "full_name"
    NAME_DESC = "-full_name"
    LAST_LOGIN_AT_DESC = "-last_login_at"
    ORDER_COUNT_DESC = "-order_count"


@dataclass(frozen=True)
class OrderStats:
    total: int
    delivered: int
    cancelled: int
    spent_santim: int
    last_order_at: datetime | None


_order_count = (
    select(func.count()).where(Order.customer_id == User.id).correlate(User).scalar_subquery()
)

_ORDER: dict[CustomerSort, tuple[UnaryExpression[Any], ...]] = {
    CustomerSort.CREATED_AT: (User.created_at.asc(), User.id.asc()),
    CustomerSort.CREATED_AT_DESC: (User.created_at.desc(), User.id.desc()),
    CustomerSort.NAME: (User.full_name.asc().nulls_last(), User.id.asc()),
    CustomerSort.NAME_DESC: (User.full_name.desc().nulls_last(), User.id.desc()),
    CustomerSort.LAST_LOGIN_AT_DESC: (User.last_login_at.desc().nulls_last(), User.id.desc()),
    CustomerSort.ORDER_COUNT_DESC: (_order_count.desc(), User.id.desc()),
}

_NON_DIGITS = re.compile(r"\D")


def _search(q: str) -> ColumnElement[bool]:
    """Name or email containing ``q``; or, for digits, a phone containing them.

    ``0911 22 33 44``, ``911223344`` and ``+251911223344`` all find
    ``+251911223344``: the leading ``0`` or ``251`` is dropped.
    """
    conditions: list[ColumnElement[bool]] = [
        User.full_name.icontains(q, autoescape=True),
        User.email.icontains(q, autoescape=True),
    ]
    digits = _NON_DIGITS.sub("", q)
    if len(digits) >= 3:
        if digits.startswith("251"):
            digits = digits[3:]
        elif digits.startswith("0"):
            digits = digits[1:]
        if digits:
            conditions.append(User.phone.contains(digits, autoescape=True))
    return or_(*conditions)


def _customers(q: str | None, status: UserStatus | None) -> Select[User, int]:
    statement = select(User, _order_count).where(User.role == UserRole.CUSTOMER)
    if q:
        statement = statement.where(_search(q))
    if status is not None:
        statement = statement.where(User.status == status)
    return statement


async def list_customers(
    session: AsyncSession,
    *,
    q: str | None,
    status: UserStatus | None,
    sort: CustomerSort,
    limit: int,
    offset: int,
) -> list[tuple[User, int]]:
    result = await session.execute(
        _customers(q, status).order_by(*_ORDER[sort]).limit(limit).offset(offset)
    )
    return [(user, count) for user, count in result]


async def get_customer(
    session: AsyncSession, customer_id: uuid.UUID, *, for_update: bool = False
) -> User | None:
    statement = select(User).where(User.id == customer_id, User.role == UserRole.CUSTOMER)
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def order_stats(session: AsyncSession, customer_id: uuid.UUID) -> OrderStats:
    delivered = Order.status == OrderStatus.DELIVERED
    row = (
        await session.execute(
            select(
                func.count(),
                func.count().filter(delivered),
                func.count().filter(Order.status == OrderStatus.CANCELLED),
                func.coalesce(func.sum(Order.total_santim).filter(delivered), 0),
                func.max(Order.created_at),
            ).where(Order.customer_id == customer_id)
        )
    ).one()
    return OrderStats(
        total=int(row[0]),
        delivered=int(row[1]),
        cancelled=int(row[2]),
        spent_santim=int(row[3]),
        last_order_at=row[4],
    )
