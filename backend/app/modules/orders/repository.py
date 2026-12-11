from collections.abc import Sequence

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.models import CheckoutGroup, Order, OrderItem

SHORT_CODE_UNIQUE_CONSTRAINT = "uq_orders_short_code"


class ShortCodeTaken(Exception):
    """The ``orders.short_code`` unique constraint refused the insert."""


async def add_checkout_group(session: AsyncSession, group: CheckoutGroup) -> CheckoutGroup:
    session.add(group)
    await session.flush()
    return group


async def add_order(session: AsyncSession, order: Order) -> Order:
    """Insert in a savepoint, so a short code collision leaves the transaction usable."""
    try:
        async with session.begin_nested():
            session.add(order)
            await session.flush()
    except IntegrityError as exc:
        # Rolling back the savepoint leaves the order out of the session, ready to retry.
        if order in session:
            session.expunge(order)
        if SHORT_CODE_UNIQUE_CONSTRAINT in str(exc.orig):
            raise ShortCodeTaken from exc
        raise
    return order


async def add_items(session: AsyncSession, items: Sequence[OrderItem]) -> None:
    session.add_all(items)
    await session.flush()
