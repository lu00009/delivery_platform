"""Rows and calls shared by the payments tests."""

import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from typing import Any

from httpx import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.repository import point
from app.modules.catalog.models import Product
from app.modules.merchants.models import Merchant
from app.modules.orders import state_machine
from app.modules.orders.models import (
    CheckoutGroup,
    CheckoutGroupStatus,
    Order,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
)
from app.modules.payments.models import Payment, PaymentWebhookEvent, Refund
from app.modules.users.models import User
from tests.modules.catalog.helpers import API, insert_product, insert_section

PAYMENTS_URL = f"{API}/payments"
INITIATE_URL = f"{PAYMENTS_URL}/initiate"
CHAPA_WEBHOOK_URL = f"{PAYMENTS_URL}/webhooks/chapa"
ADMIN_REFUNDS_URL = f"{API}/admin/refunds"
WEBHOOK_SECRET = "test-webhook-secret"
CHAPA_BASE = "https://chapa.test/v2"

# Two orders of 305.00 and 155.50 ETB.
ORDER_TOTALS = (30_500, 15_550)
GROUP_TOTAL = sum(ORDER_TOTALS)
STOCK_LEFT = 7
QUANTITY = 2


def status_url(payment_id: object) -> str:
    return f"{PAYMENTS_URL}/{payment_id}/status"


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


def sign(body: bytes, secret: str = WEBHOOK_SECRET) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def webhook_body(tx_ref: str, **extra: Any) -> bytes:
    """A Chapa v2 payment webhook; ``extra`` replaces fields."""
    return json.dumps(
        {
            "webhook_type": "payment",
            "event": "payment.success",
            "status": "success",
            "mode": "test",
            "currency": "ETB",
            "amount": str(GROUP_TOTAL),
            "merchant_reference": tx_ref,
            "chapa_reference": "CHfu4bAbF9Wn",
        }
        | extra
    ).encode()


@dataclass
class Checkout:
    group: CheckoutGroup
    orders: list[Order]
    product: Product


async def insert_checkout(
    session: AsyncSession, customer: User, merchant: Merchant, *, stock_qty: int | None = STOCK_LEFT
) -> Checkout:
    """A placed checkout: two ``pending_payment`` orders of one tracked-stock product.

    ``stock_qty`` is what is left after checkout took ``QUANTITY`` per order.
    """
    section = await insert_section(session, merchant, name=f"S {uuid.uuid4().hex[:6]}")
    product = await insert_product(session, section, stock_qty=stock_qty)
    group = CheckoutGroup(
        customer_id=customer.id,
        status=CheckoutGroupStatus.PENDING_PAYMENT,
        payment_method=PaymentMethod.CHAPA,
        total_santim=GROUP_TOTAL,
    )
    session.add(group)
    await session.flush()
    orders = []
    assert customer.phone is not None
    for total in ORDER_TOTALS:
        subtotal = total - 5_500
        order = Order(
            checkout_group_id=group.id,
            short_code=f"TP-{uuid.uuid4().hex[:10].upper()}",
            customer_id=customer.id,
            merchant_id=merchant.id,
            delivery_location=point(8.55, 39.27),
            delivery_address_text="Bole road, house 12",
            delivery_landmark=None,
            delivery_instructions=None,
            contact_phone=customer.phone,
            delivery_distance_m=1_430,
            subtotal_santim=subtotal,
            delivery_fee_santim=5_000,
            service_fee_santim=500,
            discount_santim=0,
            total_santim=total,
            commission_santim=subtotal // 10,
            courier_earning_santim=4_000,
            settings_version=1,
            merchant_prep_min=20,
        )
        session.add(order)
        await session.flush()
        session.add(
            OrderItem(
                order_id=order.id,
                product_id=product.id,
                product_name=product.name,
                unit_price_santim=subtotal // QUANTITY,
                options=[],
                quantity=QUANTITY,
                line_total_santim=subtotal // QUANTITY * QUANTITY,
            )
        )
        await state_machine.record_created(session, order, state_machine.Actor.from_user(customer))
        orders.append(order)
    await session.flush()
    return Checkout(group=group, orders=orders, product=product)


async def order_statuses(session: AsyncSession, checkout: Checkout) -> list[OrderStatus]:
    result = await session.scalars(
        select(Order.status)
        .where(Order.checkout_group_id == checkout.group.id)
        .order_by(Order.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def fresh[T](session: AsyncSession, row: T) -> T:
    await session.refresh(row)
    return row


async def payment_of(session: AsyncSession, checkout: Checkout) -> Payment:
    payment = await session.scalar(
        select(Payment)
        .where(Payment.checkout_group_id == checkout.group.id)
        .execution_options(populate_existing=True)
    )
    assert payment is not None
    return payment


async def refunds_of(session: AsyncSession, payment: Payment) -> list[Refund]:
    result = await session.scalars(
        select(Refund)
        .where(Refund.payment_id == payment.id)
        .order_by(Refund.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def webhook_events(session: AsyncSession) -> list[PaymentWebhookEvent]:
    result = await session.scalars(
        select(PaymentWebhookEvent)
        .order_by(PaymentWebhookEvent.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def confirmations(session: AsyncSession, checkout: Checkout) -> int:
    """History rows that moved one of the checkout's orders to ``payment_confirmed``."""
    result = await session.scalars(
        select(OrderStatusHistory.id).where(
            OrderStatusHistory.order_id.in_([o.id for o in checkout.orders]),
            OrderStatusHistory.to_status == OrderStatus.PAYMENT_CONFIRMED,
        )
    )
    return len(list(result))
