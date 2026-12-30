import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import case, exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Product
from app.modules.orders.models import CheckoutGroup, Order, OrderItem, OrderStatus
from app.modules.parcels.models import ParcelOrder
from app.modules.payments.models import (
    Payment,
    PaymentProviderName,
    PaymentStatus,
    PaymentWebhookEvent,
    Refund,
    RefundStatus,
)
from app.modules.users.models import User


async def save(session: AsyncSession) -> None:
    await session.flush()


async def commit(session: AsyncSession) -> None:
    await session.commit()


# ---------------------------------------------------------------------------
# Checkout groups and their orders


async def lock_group(session: AsyncSession, group_id: uuid.UUID) -> CheckoutGroup | None:
    """The checkout group, locked until the transaction ends. Always the first lock taken."""
    group: CheckoutGroup | None = await session.scalar(
        select(CheckoutGroup)
        .where(CheckoutGroup.id == group_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return group


async def customer_of_group(session: AsyncSession, group_id: uuid.UUID) -> uuid.UUID | None:
    """The checkout group's customer, read without a lock."""
    customer_id: uuid.UUID | None = await session.scalar(
        select(CheckoutGroup.customer_id).where(CheckoutGroup.id == group_id)
    )
    return customer_id


async def orders_of_group(session: AsyncSession, group_id: uuid.UUID) -> list[Order]:
    """The group's orders by id, fresh from the database (no lock)."""
    result = await session.scalars(
        select(Order)
        .where(Order.checkout_group_id == group_id)
        .order_by(Order.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def restore_stock(session: AsyncSession, order_ids: list[uuid.UUID]) -> list[uuid.UUID]:
    """Put the orders' quantities back on tracked stock, once per order. Returns the restored ids.

    The one stock-restore helper: every cancel, reject, fail and timeout path
    calls it. Each order is claimed by setting ``stock_restored_at`` where it
    is still NULL (one atomic UPDATE), so an order already restored, by this
    call or a concurrent one, is skipped. Products are locked by id.
    """
    if not order_ids:
        return []
    claimed = list(
        await session.scalars(
            update(Order)
            .where(Order.id.in_(order_ids), Order.stock_restored_at.is_(None))
            .values(stock_restored_at=func.now())
            .returning(Order.id)
            .execution_options(synchronize_session=False)
        )
    )
    if not claimed:
        return []
    rows = await session.execute(
        select(OrderItem.product_id, func.sum(OrderItem.quantity))
        .where(OrderItem.order_id.in_(claimed), OrderItem.product_id.is_not(None))
        .group_by(OrderItem.product_id)
    )
    quantities: dict[uuid.UUID, int] = defaultdict(int)
    for product_id, quantity in rows:
        if product_id is not None:
            quantities[product_id] += int(quantity)
    if quantities:
        products = await session.scalars(
            select(Product)
            .where(Product.id.in_(quantities), Product.stock_qty.is_not(None))
            .order_by(Product.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        for product in products:
            if product.stock_qty is not None:
                product.stock_qty += quantities[product.id]
    await session.flush()
    return claimed


# ---------------------------------------------------------------------------
# Payments


async def add_payment(session: AsyncSession, payment: Payment) -> Payment:
    session.add(payment)
    await session.flush()
    return payment


_SUCCESS_STATUSES = (
    PaymentStatus.SUCCEEDED,
    PaymentStatus.REFUNDED,
    PaymentStatus.PARTIALLY_REFUNDED,
)
_ACTIVE_STATUSES = (PaymentStatus.INITIATED, PaymentStatus.PENDING)


async def payment_for_group(session: AsyncSession, group_id: uuid.UUID) -> Payment | None:
    """The group's current attempt: the successful one, else the active one, else the latest."""
    rank = case(
        (Payment.status.in_(_SUCCESS_STATUSES), 0),
        (Payment.status.in_(_ACTIVE_STATUSES), 1),
        else_=2,
    )
    payment: Payment | None = await session.scalar(
        select(Payment)
        .where(Payment.checkout_group_id == group_id)
        .order_by(rank, Payment.id.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )
    return payment


def _target_column(payment: Payment) -> Any:
    return Payment.parcel_id if payment.parcel_id is not None else Payment.checkout_group_id


async def payment_for_parcel(session: AsyncSession, parcel_id: uuid.UUID) -> Payment | None:
    """The parcel's current attempt: the successful one, else the active one, else the latest."""
    rank = case(
        (Payment.status.in_(_SUCCESS_STATUSES), 0),
        (Payment.status.in_(_ACTIVE_STATUSES), 1),
        else_=2,
    )
    payment: Payment | None = await session.scalar(
        select(Payment)
        .where(Payment.parcel_id == parcel_id)
        .order_by(rank, Payment.id.desc())
        .limit(1)
        .execution_options(populate_existing=True)
    )
    return payment


async def other_payments_of_target(
    session: AsyncSession, payment: Payment, statuses: tuple[PaymentStatus, ...]
) -> list[Payment]:
    """The other attempts for the payment's group or parcel in one of ``statuses``, locked."""
    column = _target_column(payment)
    target = payment.parcel_id if payment.parcel_id is not None else payment.checkout_group_id
    result = await session.scalars(
        select(Payment)
        .where(column == target, Payment.id != payment.id, Payment.status.in_(statuses))
        .order_by(Payment.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(result)


async def other_payments_of_group(
    session: AsyncSession,
    group_id: uuid.UUID,
    payment_id: uuid.UUID,
    statuses: tuple[PaymentStatus, ...],
) -> list[Payment]:
    """The group's other attempts in one of ``statuses``, locked, oldest first."""
    result = await session.scalars(
        select(Payment)
        .where(
            Payment.checkout_group_id == group_id,
            Payment.id != payment_id,
            Payment.status.in_(statuses),
        )
        .order_by(Payment.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return list(result)


async def get_payment(session: AsyncSession, payment_id: uuid.UUID) -> Payment | None:
    payment: Payment | None = await session.scalar(
        select(Payment).where(Payment.id == payment_id).execution_options(populate_existing=True)
    )
    return payment


async def get_payment_by_tx_ref(session: AsyncSession, tx_ref: str) -> Payment | None:
    payment: Payment | None = await session.scalar(
        select(Payment).where(Payment.tx_ref == tx_ref).execution_options(populate_existing=True)
    )
    return payment


async def lock_payment(session: AsyncSession, payment_id: uuid.UUID) -> Payment | None:
    """The payment, locked; take the checkout group's lock first."""
    payment: Payment | None = await session.scalar(
        select(Payment)
        .where(Payment.id == payment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return payment


async def get_payment_for_customer(
    session: AsyncSession, payment_id: uuid.UUID, customer_id: uuid.UUID
) -> Payment | None:
    payment: Payment | None = await session.scalar(
        select(Payment)
        .outerjoin(CheckoutGroup, CheckoutGroup.id == Payment.checkout_group_id)
        .outerjoin(ParcelOrder, ParcelOrder.id == Payment.parcel_id)
        .where(
            Payment.id == payment_id,
            or_(
                CheckoutGroup.customer_id == customer_id,
                ParcelOrder.sender_user_id == customer_id,
            ),
        )
    )
    return payment


async def stale_open_payment_ids(
    session: AsyncSession, created_before: datetime, limit: int
) -> list[uuid.UUID]:
    """Open payments (initiated or pending, not held for review) created before the cutoff."""
    result = await session.scalars(
        select(Payment.id)
        .where(
            Payment.status.in_([PaymentStatus.INITIATED, PaymentStatus.PENDING]),
            Payment.amount_mismatch.is_(False),
            Payment.created_at <= created_before,
        )
        .order_by(Payment.created_at)
        .limit(limit)
    )
    return list(result)


# ---------------------------------------------------------------------------
# Webhook events


async def add_webhook_event(
    session: AsyncSession, event: PaymentWebhookEvent
) -> PaymentWebhookEvent:
    session.add(event)
    await session.flush()
    return event


async def lock_webhook_event(
    session: AsyncSession, event_id: uuid.UUID
) -> PaymentWebhookEvent | None:
    event: PaymentWebhookEvent | None = await session.scalar(
        select(PaymentWebhookEvent)
        .where(PaymentWebhookEvent.id == event_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return event


# ---------------------------------------------------------------------------
# Refunds


async def add_refund(session: AsyncSession, refund: Refund) -> Refund:
    session.add(refund)
    await session.flush()
    return refund


async def refunds_of_payment(session: AsyncSession, payment_id: uuid.UUID) -> list[Refund]:
    result = await session.scalars(
        select(Refund).where(Refund.payment_id == payment_id).order_by(Refund.id)
    )
    return list(result)


async def list_refunds(
    session: AsyncSession, status: RefundStatus | None, *, limit: int, offset: int
) -> list[Refund]:
    query = select(Refund)
    if status is not None:
        query = query.where(Refund.status == status)
    result = await session.scalars(
        query.order_by(Refund.created_at.desc(), Refund.id.desc()).limit(limit).offset(offset)
    )
    return list(result)


# ---------------------------------------------------------------------------
# Safety sweeps


async def stale_unpaid_group_ids(
    session: AsyncSession, created_before: datetime, limit: int
) -> list[uuid.UUID]:
    """Checkout groups with an order still ``pending_payment`` placed before the cutoff."""
    result = await session.scalars(
        select(Order.checkout_group_id)
        .where(Order.status == OrderStatus.PENDING_PAYMENT, Order.created_at < created_before)
        .group_by(Order.checkout_group_id)
        .order_by(func.min(Order.created_at))
        .limit(limit)
    )
    return list(result)


async def closed_payment_ids_to_recheck(
    session: AsyncSession, reasons: tuple[str, ...], closed_after: datetime, limit: int
) -> list[uuid.UUID]:
    """Payments we closed for one of ``reasons`` (no answer from the provider) since the cutoff."""
    result = await session.scalars(
        select(Payment.id)
        .where(
            Payment.status.in_((PaymentStatus.FAILED, PaymentStatus.CANCELLED)),
            Payment.failure_reason.in_(reasons),
            Payment.updated_at >= closed_after,
        )
        .order_by(Payment.updated_at)
        .limit(limit)
    )
    return list(result)


# ---------------------------------------------------------------------------
# Admin


async def lock_refund(session: AsyncSession, refund_id: uuid.UUID) -> Refund | None:
    refund: Refund | None = await session.scalar(
        select(Refund)
        .where(Refund.id == refund_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return refund


async def refund_ids_to_track(
    session: AsyncSession, provider: PaymentProviderName, created_before: datetime, limit: int
) -> list[uuid.UUID]:
    """The provider's refunds still ``requested``, the longest unchecked first."""
    result = await session.scalars(
        select(Refund.id)
        .join(Payment, Payment.id == Refund.payment_id)
        .where(
            Refund.status == RefundStatus.REQUESTED,
            Refund.created_at <= created_before,
            Payment.provider == provider,
        )
        .order_by(Refund.last_checked_at.asc().nulls_first(), Refund.created_at)
        .limit(limit)
    )
    return list(result)


async def get_refund_by_provider_reference(
    session: AsyncSession, provider_reference: str
) -> Refund | None:
    refund: Refund | None = await session.scalar(
        select(Refund).where(Refund.provider_reference == provider_reference).limit(1)
    )
    return refund


async def get_refund(session: AsyncSession, refund_id: uuid.UUID) -> Refund | None:
    return await session.get(Refund, refund_id)


async def list_payments(
    session: AsyncSession,
    *,
    status: PaymentStatus | None,
    provider: PaymentProviderName | None,
    q: str | None,
    created_from: datetime | None,
    created_before: datetime | None,
    limit: int,
    offset: int,
) -> list[tuple[Payment, CheckoutGroup, str | None, list[str], int]]:
    """Payments newest first, with the checkout, customer name, order codes and refunded total."""
    codes = (
        select(func.coalesce(func.array_agg(Order.short_code.distinct()), []))
        .where(Order.checkout_group_id == Payment.checkout_group_id)
        .correlate(Payment)
        .scalar_subquery()
    )
    refunded = (
        select(func.coalesce(func.sum(Refund.amount_santim), 0))
        .where(Refund.payment_id == Payment.id, Refund.status != RefundStatus.FAILED)
        .correlate(Payment)
        .scalar_subquery()
    )
    statement = (
        select(Payment, CheckoutGroup, User.full_name, codes, refunded)
        .join(CheckoutGroup, CheckoutGroup.id == Payment.checkout_group_id)
        .join(User, User.id == CheckoutGroup.customer_id)
    )
    if status is not None:
        statement = statement.where(Payment.status == status)
    if provider is not None:
        statement = statement.where(Payment.provider == provider)
    if q:
        term = q.strip()
        statement = statement.where(
            (Payment.tx_ref == term)
            | (Payment.provider_reference == term)
            | exists().where(
                Order.checkout_group_id == Payment.checkout_group_id,
                Order.short_code == term.upper(),
            )
        )
    if created_from is not None:
        statement = statement.where(Payment.created_at >= created_from)
    if created_before is not None:
        statement = statement.where(Payment.created_at < created_before)
    result = await session.execute(
        statement.order_by(Payment.created_at.desc(), Payment.id.desc()).limit(limit).offset(offset)
    )
    return [(p, g, name, list(c or []), int(r)) for p, g, name, c, r in result]
