"""Rows and calls shared by the orders tests.

Tests never write ``Order.status`` themselves: ``advance`` walks an order to
any status through ``state_machine.transition``, along the shortest path in
the transition table.
"""

import uuid
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime

from httpx import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.repository import point
from app.modules.couriers.models import Courier, CourierStatus
from app.modules.merchants.models import Merchant
from app.modules.orders import state_machine
from app.modules.orders.models import (
    ActorRole,
    CheckoutGroup,
    CheckoutGroupStatus,
    DispatchStatus,
    Order,
    OrderEvent,
    OrderItem,
    OrderStatus,
    OrderStatusHistory,
    PaymentMethod,
)
from app.modules.orders.state_machine import Actor
from app.modules.payments.models import (
    CURRENCY_ETB,
    Payment,
    PaymentProviderName,
    PaymentStatus,
)
from app.modules.users.models import User, UserRole
from tests.factories import make_user_factory
from tests.modules.catalog.helpers import API, insert_merchant
from tests.modules.couriers.helpers import insert_courier

ORDERS_URL = f"{API}/orders"
MERCHANT_ORDERS_URL = f"{API}/merchant/orders"
STORE_URL = f"{API}/merchant/store"
REASON = "Changed my mind"


def order_url(order_id: object, action: str = "") -> str:
    return f"{ORDERS_URL}/{order_id}{'/' + action if action else ''}"


def merchant_order_url(order_id: object, action: str = "") -> str:
    return f"{MERCHANT_ORDERS_URL}/{order_id}{'/' + action if action else ''}"


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


@dataclass
class Parties:
    """Everyone who can act on an order, each entitled to act on ``order``."""

    customer: User
    owner: User
    merchant: Merchant
    courier_user: User
    courier: Courier
    admin: User

    def actor(self, role: ActorRole) -> Actor:
        match role:
            case ActorRole.CUSTOMER:
                return Actor.from_user(self.customer)
            case ActorRole.MERCHANT:
                return Actor.from_user(self.owner)
            case ActorRole.COURIER:
                return Actor.from_user(self.courier_user)
            case ActorRole.ADMIN:
                return Actor.from_user(self.admin)
            case ActorRole.SYSTEM:
                return Actor.system()

    @property
    def user_ids(self) -> list[uuid.UUID]:
        return [u.id for u in (self.customer, self.owner, self.courier_user, self.admin)]


async def insert_parties(session: AsyncSession) -> Parties:
    users = make_user_factory(session)
    customer = await users(role=UserRole.CUSTOMER)
    owner = await users(role=UserRole.MERCHANT_OWNER)
    courier_user = await users(role=UserRole.COURIER)
    admin = await users(role=UserRole.ADMIN)
    merchant = await insert_merchant(session, owner, name="Adama Burger House")
    courier = await insert_courier(
        session, courier_user, status=CourierStatus.APPROVED, with_documents=False
    )
    return Parties(customer, owner, merchant, courier_user, courier, admin)


async def insert_order(
    session: AsyncSession,
    customer: User,
    merchant: Merchant,
    *,
    courier: Courier | None = None,
    total_santim: int = 30_500,
) -> Order:
    """A placed order (``pending_payment``) with one line, as checkout would create it.

    With ``courier``, dispatch has already assigned that courier.
    """
    group = CheckoutGroup(
        customer_id=customer.id,
        status=CheckoutGroupStatus.PENDING_PAYMENT,
        payment_method=PaymentMethod.TELEBIRR,
        total_santim=total_santim,
    )
    session.add(group)
    await session.flush()
    subtotal = total_santim - 5_500
    assert customer.phone is not None
    order = Order(
        checkout_group_id=group.id,
        short_code=f"TS-{uuid.uuid4().hex[:10].upper()}",
        customer_id=customer.id,
        merchant_id=merchant.id,
        delivery_location=point(8.55, 39.27),
        delivery_address_text="Bole road, house 12",
        delivery_landmark="Next to the blue kiosk",
        delivery_instructions=None,
        contact_phone=customer.phone,
        delivery_distance_m=1_430,
        subtotal_santim=subtotal,
        delivery_fee_santim=5_000,
        service_fee_santim=500,
        discount_santim=0,
        total_santim=total_santim,
        commission_santim=subtotal // 10,
        courier_earning_santim=4_000,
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
            product_name="Special burger",
            unit_price_santim=subtotal // 2,
            options=[],
            quantity=2,
            line_total_santim=subtotal // 2 * 2,
        )
    )
    await state_machine.record_created(session, order, Actor.from_user(customer))
    await session.flush()
    return order


def path_to(
    target: OrderStatus, start: OrderStatus = OrderStatus.PENDING_PAYMENT
) -> list[tuple[OrderStatus, ActorRole]]:
    """The shortest list of (next status, role making the move) from ``start`` to ``target``."""
    previous: dict[OrderStatus, tuple[OrderStatus, ActorRole]] = {}
    queue = deque([start])
    seen = {start}
    while queue:
        current = queue.popleft()
        if current == target:
            break
        for nxt, roles in state_machine.TRANSITIONS[current].items():
            if nxt not in seen:
                seen.add(nxt)
                previous[nxt] = (current, min(roles))  # any role allowed; min() is stable
                queue.append(nxt)
    else:
        raise AssertionError(f"{target} cannot be reached from {start}")
    steps: list[tuple[OrderStatus, ActorRole]] = []
    status = target
    while status != start:
        before, role = previous[status]
        steps.append((status, role))
        status = before
    return steps[::-1]


async def advance(
    session: AsyncSession, parties: Parties, order_id: uuid.UUID, target: OrderStatus
) -> Order:
    """Walk the order from ``pending_payment`` to ``target`` through the state machine."""
    order = await session.get_one(Order, order_id)
    for status, role in path_to(target, order.status):
        order = await state_machine.transition(
            session, order_id, status, parties.actor(role), reason=REASON
        )
    return order


async def history_rows(session: AsyncSession, order_id: uuid.UUID) -> list[OrderStatusHistory]:
    result = await session.scalars(
        select(OrderStatusHistory)
        .where(OrderStatusHistory.order_id == order_id)
        .order_by(OrderStatusHistory.created_at, OrderStatusHistory.id)
    )
    return list(result)


async def event_rows(session: AsyncSession, order_id: uuid.UUID) -> list[OrderEvent]:
    result = await session.scalars(
        select(OrderEvent).where(OrderEvent.order_id == order_id).order_by(OrderEvent.id)
    )
    return list(result)


async def insert_succeeded_payment(session: AsyncSession, group_id: uuid.UUID) -> Payment:
    """The checkout group's payment, already verified as paid with the fake provider."""
    group = await session.get_one(CheckoutGroup, group_id)
    payment_id = uuid.uuid4()
    payment = Payment(
        id=payment_id,
        checkout_group_id=group.id,
        provider=PaymentProviderName.FAKE,
        tx_ref=f"DP-{payment_id.hex}",
        amount_santim=group.total_santim,
        currency=CURRENCY_ETB,
        status=PaymentStatus.SUCCEEDED,
        paid_at=datetime.now(UTC),
    )
    session.add(payment)
    group.status = CheckoutGroupStatus.PAID
    await session.flush()
    return payment


async def confirm_paid(session: AsyncSession, order_ids: list[uuid.UUID]) -> None:
    """Move the orders to ``payment_confirmed`` as the payment callback does."""
    for order_id in order_ids:
        await state_machine.transition(
            session, order_id, OrderStatus.PAYMENT_CONFIRMED, Actor.system()
        )
