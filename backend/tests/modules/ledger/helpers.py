"""Orders with chosen prices, paid through the payments service and walked to delivered."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.repository import point
from app.modules.couriers.models import Courier
from app.modules.ledger.models import BALANCED_TRIGGER, LedgerEntry
from app.modules.merchants.models import Merchant
from app.modules.orders import state_machine
from app.modules.orders.models import (
    CheckoutGroup,
    CheckoutGroupStatus,
    DispatchStatus,
    Order,
    OrderItem,
    OrderStatus,
    PaymentMethod,
)
from app.modules.orders.state_machine import Actor
from app.modules.payments import service as payments_service
from app.modules.payments.models import Payment, PaymentProviderName, PaymentStatus
from app.modules.payments.providers import PaymentProvider, VerifiedStatus, VerifyResult
from app.modules.users.models import User
from tests.modules.catalog.helpers import API

MERCHANT_EARNINGS_URL = f"{API}/merchant/earnings"
COURIER_EARNINGS_URL = f"{API}/courier/earnings"
ADMIN_PAYOUTS_URL = f"{API}/admin/payouts"

S = OrderStatus


@dataclass(frozen=True)
class Prices:
    subtotal: int = 25_000
    delivery_fee: int = 5_000
    service_fee: int = 500
    discount: int = 0
    commission: int = 2_500
    courier_earning: int = 4_000

    @property
    def total(self) -> int:
        return self.subtotal + self.delivery_fee + self.service_fee - self.discount


async def insert_priced_order(
    session: AsyncSession,
    customer: User,
    merchant: Merchant,
    prices: Prices,
    *,
    courier: Courier | None = None,
) -> Order:
    """A ``pending_payment`` order alone in its checkout group, priced as given.

    With ``courier``, dispatch has already assigned that courier.
    """
    group = CheckoutGroup(
        customer_id=customer.id,
        status=CheckoutGroupStatus.PENDING_PAYMENT,
        payment_method=PaymentMethod.TELEBIRR,
        total_santim=prices.total,
        discount_santim=prices.discount,
    )
    session.add(group)
    await session.flush()
    assert customer.phone is not None
    order = Order(
        checkout_group_id=group.id,
        short_code=f"TL-{uuid.uuid4().hex[:10].upper()}",
        customer_id=customer.id,
        merchant_id=merchant.id,
        delivery_location=point(8.55, 39.27),
        delivery_address_text="Bole road, house 12",
        delivery_landmark=None,
        delivery_instructions=None,
        contact_phone=customer.phone,
        delivery_distance_m=1_430,
        subtotal_santim=prices.subtotal,
        delivery_fee_santim=prices.delivery_fee,
        service_fee_santim=prices.service_fee,
        discount_santim=prices.discount,
        total_santim=prices.total,
        commission_santim=prices.commission,
        courier_earning_santim=prices.courier_earning,
        settings_version=1,
        merchant_prep_min=20,
    )
    if courier is not None:
        order.courier_id = courier.id
        order.dispatch_status = DispatchStatus.ASSIGNED
    session.add(order)
    await session.flush()
    session.add(
        OrderItem(
            order_id=order.id,
            product_name="Shiro",
            unit_price_santim=prices.subtotal,
            options=[],
            quantity=1,
            line_total_santim=prices.subtotal,
        )
    )
    await state_machine.record_created(session, order, Actor.from_user(customer))
    await session.flush()
    return order


async def pay(
    session: AsyncSession,
    provider: PaymentProvider,
    group_id: uuid.UUID,
    *,
    succeed: bool = True,
) -> Payment:
    """Start the group's payment and apply the provider's verdict, as the webhook does."""
    group = await session.get_one(CheckoutGroup, group_id)
    payment_id = uuid.uuid4()
    payment = Payment(
        id=payment_id,
        checkout_group_id=group.id,
        provider=PaymentProviderName.FAKE,
        tx_ref=f"DP-{payment_id.hex}",
        amount_santim=group.total_santim,
        status=PaymentStatus.INITIATED,
    )
    session.add(payment)
    await session.flush()
    result = VerifyResult(
        status=VerifiedStatus.SUCCEEDED if succeed else VerifiedStatus.FAILED,
        amount_santim=group.total_santim if succeed else None,
        currency="ETB" if succeed else None,
    )
    return await payments_service.apply_verification(
        session, provider, payment.id, result, datetime.now(UTC)
    )


async def deliver(
    session: AsyncSession, owner: User, courier_user: User, order_id: uuid.UUID
) -> Order:
    """Walk a paid order with an assigned courier to ``delivered``."""
    order = await session.get_one(Order, order_id)
    for status, actor in (
        (S.ACCEPTED, Actor.from_user(owner)),
        (S.PREPARING, Actor.from_user(owner)),
        (S.READY_FOR_PICKUP, Actor.from_user(owner)),
        (S.PICKED_UP, Actor.from_user(courier_user)),
        (S.ON_THE_WAY, Actor.from_user(courier_user)),
        (S.DELIVERED, Actor.from_user(courier_user)),
    ):
        order = await state_machine.transition(session, order_id, status, actor)
    return order


async def entries(session: AsyncSession, event_key: str) -> dict[tuple[str, str], int]:
    """{(account, entry_type): amount} of one event."""
    rows = await session.execute(
        select(LedgerEntry.account, LedgerEntry.entry_type, LedgerEntry.amount_santim).where(
            LedgerEntry.event_key == event_key
        )
    )
    return {(account, entry_type.value): amount for account, entry_type, amount in rows}


async def balances(session: AsyncSession) -> dict[str, int]:
    """Every account's balance, accounts at zero left out."""
    rows = await session.execute(
        select(LedgerEntry.account, func.sum(LedgerEntry.amount_santim)).group_by(
            LedgerEntry.account
        )
    )
    return {account: int(total) for account, total in rows if total != 0}


async def check_balanced_now(session: AsyncSession) -> None:
    """Run the deferred balance trigger for this transaction's rows now (it runs at commit)."""
    await session.execute(text(f"SET CONSTRAINTS {BALANCED_TRIGGER} IMMEDIATE"))
    await session.execute(text(f"SET CONSTRAINTS {BALANCED_TRIGGER} DEFERRED"))
