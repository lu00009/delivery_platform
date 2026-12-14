"""FX4: a customer cancel restores stock and settles the payment.

``POST /orders/{id}/cancel`` in ``pending_payment`` restores stock and, once
no order of the checkout still waits for payment, cancels the open payment;
in ``payment_confirmed`` it restores stock and refunds that order's total.
Stock is restored at most once per order, by one helper.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.ledger.models import LedgerEntry
from app.modules.orders.models import CheckoutGroupStatus, Order, OrderStatus
from app.modules.payments import service as payments_service
from app.modules.payments.models import Payment, PaymentStatus, RefundStatus
from app.modules.payments.providers import FakeProvider, VerifiedStatus, VerifyResult
from app.modules.users.models import User, UserRole
from tests.factories import make_user_factory
from tests.modules.catalog.helpers import insert_merchant
from tests.modules.orders.helpers import Parties, error_code, order_url
from tests.modules.payments.helpers import (
    GROUP_TOTAL,
    ORDER_TOTALS,
    QUANTITY,
    STOCK_LEFT,
    Checkout,
    fresh,
    order_statuses,
    payment_of,
    refunds_of,
)

REASON = {"reason": "Changed my mind"}


async def cancel(client: AsyncClient, headers: dict[str, str], order: Order) -> int:
    response = await client.post(order_url(order.id, "cancel"), json=REASON, headers=headers)
    return response.status_code


async def stock(session: AsyncSession, checkout: Checkout) -> int | None:
    return (await fresh(session, checkout.product)).stock_qty


async def pay(session: AsyncSession, fake: FakeProvider, payment: Payment) -> None:
    result = VerifyResult(
        status=VerifiedStatus.SUCCEEDED, amount_santim=GROUP_TOTAL, currency="ETB"
    )
    await payments_service.apply_verification(session, fake, payment.id, result, datetime.now(UTC))


# ---------------------------------------------------------------------------
# pending_payment


async def test_cancel_unpaid_order_restores_stock_and_keeps_payment_for_the_rest(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
) -> None:
    assert await cancel(client, headers, checkout.orders[0]) == 200

    assert await stock(db_session, checkout) == STOCK_LEFT + QUANTITY
    assert await order_statuses(db_session, checkout) == [
        OrderStatus.CANCELLED,
        OrderStatus.PENDING_PAYMENT,
    ]
    # The other order still waits for this payment.
    assert (await payment_of(db_session, checkout)).status == PaymentStatus.INITIATED
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.PENDING_PAYMENT


async def test_cancel_last_unpaid_order_cancels_the_payment_and_group(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
) -> None:
    assert await cancel(client, headers, checkout.orders[0]) == 200
    assert await cancel(client, headers, checkout.orders[1]) == 200

    assert await stock(db_session, checkout) == STOCK_LEFT + 2 * QUANTITY
    paid = await payment_of(db_session, checkout)
    assert paid.status == PaymentStatus.CANCELLED
    assert paid.failure_reason == "CANCELLED_BY_CUSTOMER"
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.CANCELLED
    assert await refunds_of(db_session, paid) == []


async def test_cancel_unpaid_order_without_a_payment_started(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession, checkout: Checkout
) -> None:
    assert await cancel(client, headers, checkout.orders[0]) == 200
    assert await cancel(client, headers, checkout.orders[1]) == 200

    assert await stock(db_session, checkout) == STOCK_LEFT + 2 * QUANTITY
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.CANCELLED


async def test_late_success_after_cancel_is_refunded_not_revived(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await cancel(client, headers, checkout.orders[0])
    await cancel(client, headers, checkout.orders[1])

    await pay(db_session, fake, payment)

    assert await order_statuses(db_session, checkout) == [OrderStatus.CANCELLED] * 2
    refunds = await refunds_of(db_session, await payment_of(db_session, checkout))
    assert sorted(r.amount_santim for r in refunds) == sorted(ORDER_TOTALS)


# ---------------------------------------------------------------------------
# payment_confirmed


async def test_cancel_paid_order_restores_stock_and_refunds_it_in_full(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await pay(db_session, fake, payment)

    assert await cancel(client, headers, checkout.orders[0]) == 200

    assert await stock(db_session, checkout) == STOCK_LEFT + QUANTITY
    assert await order_statuses(db_session, checkout) == [
        OrderStatus.CANCELLED,
        OrderStatus.PAYMENT_CONFIRMED,
    ]
    paid = await payment_of(db_session, checkout)
    [refund] = await refunds_of(db_session, paid)
    assert refund.order_id == checkout.orders[0].id
    assert refund.amount_santim == ORDER_TOTALS[0]
    assert refund.status == RefundStatus.PROCESSED
    assert paid.status == PaymentStatus.PARTIALLY_REFUNDED
    ledger = list(
        await db_session.scalars(select(LedgerEntry).where(LedgerEntry.refund_id == refund.id))
    )
    assert ledger, "the refund is posted to the ledger"
    assert sum(e.amount_santim for e in ledger) == 0


async def test_double_cancel_restores_stock_once(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await pay(db_session, fake, payment)
    assert await cancel(client, headers, checkout.orders[0]) == 200

    response = await client.post(
        order_url(checkout.orders[0].id, "cancel"), json=REASON, headers=headers
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_TRANSITION"
    assert await stock(db_session, checkout) == STOCK_LEFT + QUANTITY
    assert len(await refunds_of(db_session, await payment_of(db_session, checkout))) == 1


async def test_cancel_one_order_of_a_two_merchant_checkout_refunds_only_that_order(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    other_owner = await make_user_factory(db_session)(role=UserRole.MERCHANT_OWNER)
    other = await insert_merchant(db_session, other_owner, name="Other Shop")
    checkout.orders[1].merchant_id = other.id
    await db_session.flush()
    await pay(db_session, fake, payment)

    assert await cancel(client, headers, checkout.orders[1]) == 200

    refunds = await refunds_of(db_session, await payment_of(db_session, checkout))
    assert [(r.order_id, r.amount_santim) for r in refunds] == [
        (checkout.orders[1].id, ORDER_TOTALS[1])
    ]
    assert await order_statuses(db_session, checkout) == [
        OrderStatus.PAYMENT_CONFIRMED,
        OrderStatus.CANCELLED,
    ]


# ---------------------------------------------------------------------------
# The one stock-restore helper


async def test_restore_stock_is_idempotent(db_session: AsyncSession, checkout: Checkout) -> None:
    ids = [checkout.orders[0].id]

    first = await payments_service.restore_stock(db_session, ids)
    second = await payments_service.restore_stock(db_session, ids)

    assert first == ids
    assert second == []
    assert await stock(db_session, checkout) == STOCK_LEFT + QUANTITY
    order = await fresh(db_session, checkout.orders[0])
    assert order.stock_restored_at is not None


async def test_payment_timeout_after_customer_cancel_does_not_restore_twice(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await cancel(client, headers, checkout.orders[0])
    result = VerifyResult(status=VerifiedStatus.FAILED)

    await payments_service.apply_verification(
        db_session, fake, payment.id, result, datetime.now(UTC)
    )

    # Order 0 restored by the cancel, order 1 by the failure: each once.
    assert await stock(db_session, checkout) == STOCK_LEFT + 2 * QUANTITY


async def test_admin_fail_before_pickup_restores_stock(
    client: AsyncClient,
    db_session: AsyncSession,
    checkout: Checkout,
    parties: Parties,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    response = await client.post(
        f"/api/v1/admin/orders/{checkout.orders[0].id}/fail",
        json={"reason": "Fraud check"},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 200, response.text
    assert await stock(db_session, checkout) == STOCK_LEFT + QUANTITY
