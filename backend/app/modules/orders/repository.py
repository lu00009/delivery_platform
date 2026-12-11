import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Float, Row, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import Courier
from app.modules.merchants.models import Merchant, MerchantStaff
from app.modules.orders.models import (
    CheckoutGroup,
    Order,
    OrderEvent,
    OrderItem,
    OrderStatusHistory,
)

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


async def save(session: AsyncSession) -> None:
    await session.flush()


# ---------------------------------------------------------------------------
# State machine


async def lock_order(session: AsyncSession, order_id: uuid.UUID) -> Order | None:
    """The order, locked (``SELECT ... FOR UPDATE``) until the transaction ends.

    ``populate_existing`` replaces a copy already in the session with the
    committed row, so a caller that waited for the lock sees the new status.
    """
    order: Order | None = await session.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return order


async def is_merchant_staff(
    session: AsyncSession, merchant_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    found = await session.scalar(
        select(
            exists().where(
                MerchantStaff.merchant_id == merchant_id, MerchantStaff.user_id == user_id
            )
        )
    )
    return bool(found)


async def courier_user_id(session: AsyncSession, courier_id: uuid.UUID) -> uuid.UUID | None:
    user_id: uuid.UUID | None = await session.scalar(
        select(Courier.user_id).where(Courier.id == courier_id)
    )
    return user_id


async def add_history(session: AsyncSession, history: OrderStatusHistory) -> OrderStatusHistory:
    session.add(history)
    await session.flush()  # created_at comes back for the event payload
    return history


async def add_event(session: AsyncSession, event: OrderEvent) -> OrderEvent:
    session.add(event)
    await session.flush()
    return event


# ---------------------------------------------------------------------------
# Outbox relay

# pg_try_advisory_xact_lock key: one relay at a time keeps events in order.
RELAY_ADVISORY_LOCK_KEY = 0x6F72_6465_7276  # "order" "v"


async def try_relay_lock(session: AsyncSession) -> bool:
    """Take the relay's advisory lock until the transaction ends; False if another relay has it."""
    taken = await session.scalar(select(func.pg_try_advisory_xact_lock(RELAY_ADVISORY_LOCK_KEY)))
    return bool(taken)


async def unprocessed_events(session: AsyncSession, limit: int) -> list[OrderEvent]:
    result = await session.scalars(
        select(OrderEvent)
        .where(OrderEvent.processed_at.is_(None))
        .order_by(OrderEvent.id)
        .limit(limit)
    )
    return list(result)


def mark_processed(events: Sequence[OrderEvent], at: datetime) -> None:
    for event in events:
        event.processed_at = at


# ---------------------------------------------------------------------------
# Customer reads


async def list_for_customer(
    session: AsyncSession, customer_id: uuid.UUID, *, limit: int, offset: int
) -> list[Row[Order, str, int]]:
    """The customer's orders, newest first, with the merchant name and the item count."""
    item_count = (
        select(func.coalesce(func.sum(OrderItem.quantity), 0))
        .where(OrderItem.order_id == Order.id)
        .scalar_subquery()
    )
    result = await session.execute(
        select(Order, Merchant.name, item_count)
        .join(Merchant, Merchant.id == Order.merchant_id)
        .where(Order.customer_id == customer_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.all())


async def get_for_customer(
    session: AsyncSession, customer_id: uuid.UUID, order_id: uuid.UUID
) -> Row[Order, str, float, float] | None:
    """The order with its merchant name and drop-off latitude / longitude, if it is theirs."""
    drop_off = func.geometry(Order.delivery_location)
    result = await session.execute(
        select(
            Order,
            Merchant.name,
            func.ST_Y(drop_off, type_=Float),
            func.ST_X(drop_off, type_=Float),
        )
        .join(Merchant, Merchant.id == Order.merchant_id)
        .where(Order.id == order_id, Order.customer_id == customer_id)
    )
    return result.one_or_none()


async def items_of(session: AsyncSession, order_id: uuid.UUID) -> list[OrderItem]:
    result = await session.scalars(
        select(OrderItem).where(OrderItem.order_id == order_id).order_by(OrderItem.id)
    )
    return list(result)


async def history_of(session: AsyncSession, order_id: uuid.UUID) -> list[OrderStatusHistory]:
    """Oldest first. Rows of one transaction share ``created_at``; their ids keep them in order."""
    result = await session.scalars(
        select(OrderStatusHistory)
        .where(OrderStatusHistory.order_id == order_id)
        .order_by(OrderStatusHistory.created_at, OrderStatusHistory.id)
    )
    return list(result)
