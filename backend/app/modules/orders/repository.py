import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, Float, Row, ScalarSelect, exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import Courier
from app.modules.deliveries.models import DeliveryIssue
from app.modules.dispatch.models import DeliveryOffer
from app.modules.merchants.models import Merchant, MerchantStaff
from app.modules.orders.models import (
    CheckoutGroup,
    Order,
    OrderEvent,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
)
from app.modules.payments.models import Payment, Refund
from app.modules.reviews.models import Review, ReviewTarget
from app.modules.users.models import User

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


async def key_share_lock_group(session: AsyncSession, group_id: uuid.UUID) -> None:
    """Take ``FOR KEY SHARE`` on the order's checkout group before locking the order.

    For a transaction that will UPDATE the same order twice: the second
    UPDATE makes Postgres re-check the order's foreign keys, taking this very
    lock on the group. Taking it first keeps the payments lock order (group,
    payment, order) instead of waiting for the group while holding the order.
    """
    await session.execute(
        select(CheckoutGroup.id).where(CheckoutGroup.id == group_id).with_for_update(key_share=True)
    )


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
# Admin reads


async def list_for_admin(
    session: AsyncSession,
    *,
    needs_attention: bool | None,
    customer_id: uuid.UUID | None = None,
    status: OrderStatus | None = None,
    merchant_id: uuid.UUID | None = None,
    courier_id: uuid.UUID | None = None,
    created_from: datetime | None = None,
    created_before: datetime | None = None,
    limit: int,
    offset: int,
) -> list[tuple[Order, str]]:
    """Orders for admins with the merchant name.

    Flagged ones oldest flag first (the queue); otherwise newest first.
    ``created_from`` is inclusive, ``created_before`` exclusive.
    """
    statement = select(Order, Merchant.name).join(Merchant, Merchant.id == Order.merchant_id)
    if customer_id is not None:
        statement = statement.where(Order.customer_id == customer_id)
    if status is not None:
        statement = statement.where(Order.status == status)
    if merchant_id is not None:
        statement = statement.where(Order.merchant_id == merchant_id)
    if courier_id is not None:
        statement = statement.where(Order.courier_id == courier_id)
    if created_from is not None:
        statement = statement.where(Order.created_at >= created_from)
    if created_before is not None:
        statement = statement.where(Order.created_at < created_before)
    if needs_attention is None:
        statement = statement.order_by(Order.created_at.desc(), Order.id.desc())
    elif needs_attention:
        statement = statement.where(Order.needs_attention.is_(True)).order_by(
            Order.needs_attention_at, Order.id
        )
    else:
        statement = statement.where(Order.needs_attention.is_(False)).order_by(
            Order.created_at.desc(), Order.id.desc()
        )
    result = await session.execute(statement.limit(limit).offset(offset))
    return [(order, name) for order, name in result]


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


async def courier_card(
    session: AsyncSession, courier_id: uuid.UUID
) -> Row[Courier, str | None, float | None, float | None] | None:
    """The courier with their account's phone and last latitude / longitude."""
    position = func.geometry(Courier.last_location)
    result = await session.execute(
        select(
            Courier,
            User.phone,
            func.ST_Y(position, type_=Float),
            func.ST_X(position, type_=Float),
        )
        .join(User, User.id == Courier.user_id)
        .where(Courier.id == courier_id)
    )
    return result.one_or_none()


async def accepted_at(session: AsyncSession, order_id: uuid.UUID) -> datetime | None:
    """When the merchant accepted the order, if they did."""
    result: datetime | None = await session.scalar(
        select(func.min(OrderStatusHistory.created_at)).where(
            OrderStatusHistory.order_id == order_id,
            OrderStatusHistory.to_status == OrderStatus.ACCEPTED,
        )
    )
    return result


async def checkout_group(session: AsyncSession, group_id: uuid.UUID) -> CheckoutGroup:
    return await session.get_one(CheckoutGroup, group_id)


async def reviewed_targets(session: AsyncSession, order_id: uuid.UUID) -> list[ReviewTarget]:
    """What the order's customer has rated."""
    result = await session.scalars(
        select(Review.target).where(Review.order_id == order_id).order_by(Review.target)
    )
    return list(result)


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


# ---------------------------------------------------------------------------
# Merchant reads


async def get_order(session: AsyncSession, order_id: uuid.UUID) -> Order | None:
    """The order, fresh from the database, not locked."""
    order: Order | None = await session.scalar(
        select(Order).where(Order.id == order_id).execution_options(populate_existing=True)
    )
    return order


def _reached(status: OrderStatus) -> ColumnElement[bool]:
    """The order has been in ``status`` at some point."""
    return exists().where(
        OrderStatusHistory.order_id == Order.id, OrderStatusHistory.to_status == status
    )


def _accepted_at() -> ScalarSelect[datetime]:
    """When the order was accepted; NULL in SQL if it never was."""
    return (
        select(func.min(OrderStatusHistory.created_at))
        .where(
            OrderStatusHistory.order_id == Order.id,
            OrderStatusHistory.to_status == OrderStatus.ACCEPTED,
        )
        .scalar_subquery()
    )


def _confirmed_at() -> ScalarSelect[datetime]:
    """When the order last became ``payment_confirmed`` (the accept timeout starts then)."""
    return (
        select(func.max(OrderStatusHistory.created_at))
        .where(
            OrderStatusHistory.order_id == Order.id,
            OrderStatusHistory.to_status == OrderStatus.PAYMENT_CONFIRMED,
        )
        .scalar_subquery()
    )


def _item_count() -> ScalarSelect[int]:
    return (
        select(func.coalesce(func.sum(OrderItem.quantity), 0))
        .where(OrderItem.order_id == Order.id)
        .scalar_subquery()
    )


# Merchants see an order once it is paid; unpaid and abandoned checkouts never show.
MERCHANT_VISIBLE_FROM = OrderStatus.PAYMENT_CONFIRMED


async def list_for_merchant(
    session: AsyncSession,
    merchant_id: uuid.UUID,
    *,
    status: OrderStatus | None,
    created_from: datetime | None,
    created_before: datetime | None,
    limit: int,
    offset: int,
) -> list[Row[Order, int, datetime | None, datetime | None]]:
    """The merchant's paid orders, newest first, with the item count, acceptance and
    confirmation times."""
    query = select(Order, _item_count(), _accepted_at(), _confirmed_at()).where(
        Order.merchant_id == merchant_id, _reached(MERCHANT_VISIBLE_FROM)
    )
    if status is not None:
        query = query.where(Order.status == status)
    if created_from is not None:
        query = query.where(Order.created_at >= created_from)
    if created_before is not None:
        query = query.where(Order.created_at < created_before)
    result = await session.execute(
        query.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit).offset(offset)
    )
    return list(result.all())


async def get_for_merchant_staff(
    session: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID
) -> Row[Order, float, float, datetime | None, datetime | None] | None:
    """The order with its drop-off latitude / longitude, acceptance and confirmation times.

    None unless ``user_id`` is on the staff of the order's merchant and the
    order is visible to merchants (it was paid).
    """
    drop_off = func.geometry(Order.delivery_location)
    result = await session.execute(
        select(
            Order,
            func.ST_Y(drop_off, type_=Float),
            func.ST_X(drop_off, type_=Float),
            _accepted_at(),
            _confirmed_at(),
        )
        .join(MerchantStaff, MerchantStaff.merchant_id == Order.merchant_id)
        .where(
            Order.id == order_id,
            MerchantStaff.user_id == user_id,
            _reached(MERCHANT_VISIBLE_FROM),
        )
        .execution_options(populate_existing=True)
    )
    return result.one_or_none()


async def overdue_confirmed_order_ids(
    session: AsyncSession, confirmed_before: datetime, limit: int
) -> list[uuid.UUID]:
    """Orders still ``payment_confirmed`` whose confirmation is older than the cutoff."""
    confirmed_at = (
        select(func.max(OrderStatusHistory.created_at))
        .where(
            OrderStatusHistory.order_id == Order.id,
            OrderStatusHistory.to_status == OrderStatus.PAYMENT_CONFIRMED,
        )
        .scalar_subquery()
    )
    result = await session.scalars(
        select(Order.id)
        .where(Order.status == OrderStatus.PAYMENT_CONFIRMED, confirmed_at < confirmed_before)
        .order_by(Order.id)
        .limit(limit)
    )
    return list(result)


# ---------------------------------------------------------------------------
# Admin order detail


async def get_for_admin(
    session: AsyncSession, order_id: uuid.UUID
) -> Row[Order, Merchant, float | None, float | None, float, float, User] | None:
    """The order, its merchant with latitude / longitude, the drop-off point and the customer."""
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
            User,
        )
        .join(Merchant, Merchant.id == Order.merchant_id)
        .join(User, User.id == Order.customer_id)
        .where(Order.id == order_id)
        .execution_options(populate_existing=True)
    )
    return result.one_or_none()


async def payments_of_group(session: AsyncSession, group_id: uuid.UUID) -> list[Payment]:
    """Every payment attempt of a checkout, oldest first."""
    result = await session.scalars(
        select(Payment)
        .where(Payment.checkout_group_id == group_id)
        .order_by(Payment.created_at, Payment.id)
    )
    return list(result)


async def refunds_of_order(session: AsyncSession, order_id: uuid.UUID) -> list[Refund]:
    result = await session.scalars(
        select(Refund).where(Refund.order_id == order_id).order_by(Refund.created_at, Refund.id)
    )
    return list(result)


async def offers_of_order(
    session: AsyncSession, order_id: uuid.UUID
) -> list[Row[DeliveryOffer, str]]:
    """Every courier offer of the order with the courier's name, oldest first."""
    result = await session.execute(
        select(DeliveryOffer, Courier.full_name)
        .join(Courier, Courier.id == DeliveryOffer.courier_id)
        .where(DeliveryOffer.order_id == order_id)
        .order_by(DeliveryOffer.created_at, DeliveryOffer.id)
    )
    return list(result)


async def issues_of_order(session: AsyncSession, order_id: uuid.UUID) -> list[DeliveryIssue]:
    result = await session.scalars(
        select(DeliveryIssue)
        .where(DeliveryIssue.order_id == order_id)
        .order_by(DeliveryIssue.created_at, DeliveryIssue.id)
    )
    return list(result)


async def merchant_owner_phone(session: AsyncSession, merchant: Merchant) -> str | None:
    """The store's phone, else its owner's login phone."""
    if merchant.phone:
        return merchant.phone
    phone: str | None = await session.scalar(
        select(User.phone).where(User.id == merchant.owner_user_id)
    )
    return phone
