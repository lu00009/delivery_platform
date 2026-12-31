"""Reconciliation (missed webhooks), the 30-minute timeout, late successes and refunds."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
import respx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.orders import state_machine
from app.modules.orders.models import CheckoutGroupStatus, OrderStatus
from app.modules.payments import service
from app.modules.payments.errors import PaymentNotRefundable, RefundExceedsPayment
from app.modules.payments.models import (
    Payment,
    PaymentProviderName,
    PaymentStatus,
    RefundStatus,
)
from app.modules.payments.providers import ChapaProvider, FakeOutcome, FakeProvider
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.orders.helpers import REASON, Parties
from tests.modules.payments.helpers import (
    ADMIN_REFUNDS_URL,
    CHAPA_BASE,
    GROUP_TOTAL,
    ORDER_TOTALS,
    QUANTITY,
    STOCK_LEFT,
    Checkout,
    confirmations,
    error_code,
    fresh,
    order_statuses,
    refunds_of,
)

Sessions = async_sessionmaker[AsyncSession]
Headers = Callable[[User], dict[str, str]]


def _later(minutes: float) -> datetime:
    """``minutes`` after the payment was created (rows are created at the test's start)."""
    return datetime.now(UTC) + timedelta(minutes=minutes)


async def test_young_payments_are_left_alone(
    db_session: AsyncSession, db_sessionmaker: Sessions, payment: Payment, fake: FakeProvider
) -> None:
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)
    report = await service.reconcile(db_sessionmaker, fake, _later(1))
    assert report == service.ReconcileReport()
    assert (await fresh(db_session, payment)).status == PaymentStatus.INITIATED


async def test_a_waiting_customers_payment_is_confirmed_without_a_webhook(
    db_session: AsyncSession, db_sessionmaker: Sessions, payment: Payment, fake: FakeProvider
) -> None:
    await service.check_waiting_payment(db_sessionmaker, fake, payment.id, _later(0))
    assert (await fresh(db_session, payment)).status == PaymentStatus.PENDING

    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)
    await service.check_waiting_payment(db_sessionmaker, fake, payment.id, _later(0))
    assert (await fresh(db_session, payment)).status == PaymentStatus.SUCCEEDED


@respx.mock
async def test_a_waiting_check_leaves_the_payment_alone_when_the_provider_is_down(
    db_session: AsyncSession, db_sessionmaker: Sessions, payment: Payment, chapa: ChapaProvider
) -> None:
    respx.get(f"{CHAPA_BASE}/payments/{payment.tx_ref}/verify").respond(500)
    await service.check_waiting_payment(db_sessionmaker, chapa, payment.id, _later(0))
    assert (await fresh(db_session, payment)).status == PaymentStatus.INITIATED


async def test_missed_webhook_is_caught_by_reconciliation(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)  # paid; the webhook never comes

    report = await service.reconcile(db_sessionmaker, fake, _later(4))

    assert (report.verified, report.expired) == (1, 0)
    assert (await fresh(db_session, payment)).status == PaymentStatus.SUCCEEDED
    assert await order_statuses(db_session, checkout) == [OrderStatus.PAYMENT_CONFIRMED] * 2
    # A second run finds nothing open.
    assert await service.reconcile(db_sessionmaker, fake, _later(6)) == service.ReconcileReport()
    assert await confirmations(db_session, checkout) == 2


async def test_still_pending_before_the_timeout_stays_open(
    db_session: AsyncSession, db_sessionmaker: Sessions, payment: Payment, fake: FakeProvider
) -> None:
    report = await service.reconcile(db_sessionmaker, fake, _later(10))
    assert (report.verified, report.expired) == (1, 0)
    assert (await fresh(db_session, payment)).status == PaymentStatus.PENDING


async def test_timeout_fails_payment_cancels_orders_and_restores_stock(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    report = await service.reconcile(db_sessionmaker, fake, _later(31))

    assert (report.verified, report.expired) == (1, 1)
    payment = await fresh(db_session, payment)
    assert (payment.status, payment.failure_reason) == (PaymentStatus.FAILED, "PAYMENT_TIMEOUT")
    assert await order_statuses(db_session, checkout) == [OrderStatus.CANCELLED] * 2
    for order in checkout.orders:
        assert (await fresh(db_session, order)).cancel_reason == "PAYMENT_TIMEOUT"
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.CANCELLED
    assert (await fresh(db_session, checkout.product)).stock_qty == STOCK_LEFT + 2 * QUANTITY


async def test_untracked_stock_stays_untracked(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    checkout.product.stock_qty = None
    await db_session.flush()
    await service.reconcile(db_sessionmaker, fake, _later(31))
    assert (await fresh(db_session, checkout.product)).stock_qty is None


@respx.mock
async def test_timeout_waits_while_the_provider_cannot_be_asked(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    chapa: ChapaProvider,
) -> None:
    payment.provider = PaymentProviderName.CHAPA
    await db_session.flush()
    respx.get(f"{CHAPA_BASE}/payments/{payment.tx_ref}/verify").respond(503)

    report = await service.reconcile(db_sessionmaker, chapa, _later(31))

    assert (report.errors, report.expired) == (1, 0)
    assert (await fresh(db_session, payment)).status == PaymentStatus.INITIATED
    assert await order_statuses(db_session, checkout) == [OrderStatus.PENDING_PAYMENT] * 2


async def test_held_for_review_is_neither_reverified_nor_expired(
    db_session: AsyncSession, db_sessionmaker: Sessions, payment: Payment, fake: FakeProvider
) -> None:
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS, amount_santim=1)
    await service.verify_payment(db_sessionmaker, fake, payment.id, _later(1))
    assert (await fresh(db_session, payment)).amount_mismatch is True

    report = await service.reconcile(db_sessionmaker, fake, _later(31))

    assert report == service.ReconcileReport()
    assert (await fresh(db_session, payment)).status == PaymentStatus.PENDING


async def test_late_success_after_timeout_refunds_instead_of_reviving_orders(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await service.reconcile(db_sessionmaker, fake, _later(31))
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)  # the customer paid at minute 32

    await service.verify_payment(db_sessionmaker, fake, payment.id, _later(33))

    assert await order_statuses(db_session, checkout) == [OrderStatus.CANCELLED] * 2
    assert await confirmations(db_session, checkout) == 0
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.CANCELLED
    payment = await fresh(db_session, payment)
    assert payment.paid_at is not None
    refunds = await refunds_of(db_session, payment)
    assert sorted(r.amount_santim for r in refunds) == sorted(ORDER_TOTALS)
    assert {r.order_id for r in refunds} == {o.id for o in checkout.orders}
    assert {r.reason for r in refunds} == {"PAID_AFTER_ORDER_CANCELLED"}
    # The fake provider refunds at once.
    assert {r.status for r in refunds} == {RefundStatus.PROCESSED}
    assert payment.status == PaymentStatus.REFUNDED


@respx.mock
async def test_late_success_with_chapa_queues_a_refund_listed_for_admins(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    chapa: ChapaProvider,
    fake: FakeProvider,
    parties: Parties,
    auth_headers: Headers,
) -> None:
    payment.provider = PaymentProviderName.CHAPA
    await db_session.flush()
    verify = respx.get(f"{CHAPA_BASE}/payments/{payment.tx_ref}/verify")
    verify.respond(404, json={"status": "error", "error": {"code": "NOT_FOUND"}})
    await service.reconcile(db_sessionmaker, chapa, _later(31))
    assert (await fresh(db_session, payment)).status == PaymentStatus.FAILED
    verify.respond(
        200,
        json={
            "status": "success",
            "data": {
                "merchant_reference": payment.tx_ref,
                "status": "SUCCESS",
                "amount": 46_050,
                "currency": "ETB",
            },
        },
    )

    # The late webhook path: failed payments are still verified.
    await service.verify_and_apply(db_session, chapa, payment, _later(35))

    payment = await fresh(db_session, payment)
    assert payment.status == PaymentStatus.SUCCEEDED
    assert await order_statuses(db_session, checkout) == [OrderStatus.CANCELLED] * 2
    refunds = await refunds_of(db_session, payment)
    assert {r.status for r in refunds} == {RefundStatus.REQUESTED}

    response = await client.get(
        ADMIN_REFUNDS_URL,
        params={"status": "requested"},
        headers=auth_headers(parties.admin),
    )
    assert response.status_code == 200, response.text
    listed = {item["id"] for item in response.json()["items"]}
    assert listed == {str(r.id) for r in refunds}


async def test_success_after_the_customer_cancelled_one_order(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
    parties: Parties,
) -> None:
    cancelled, kept = checkout.orders
    await state_machine.transition(
        db_session,
        cancelled.id,
        OrderStatus.CANCELLED,
        parties.actor(state_machine.CUSTOMER),
        reason=REASON,
    )
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)

    await service.verify_payment(db_sessionmaker, fake, payment.id, _later(1))

    assert (await fresh(db_session, kept)).status == OrderStatus.PAYMENT_CONFIRMED
    assert (await fresh(db_session, cancelled)).status == OrderStatus.CANCELLED
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.PAID
    (refund,) = await refunds_of(db_session, payment)
    assert (refund.order_id, refund.amount_santim) == (cancelled.id, cancelled.total_santim)
    assert (await fresh(db_session, payment)).status == PaymentStatus.PARTIALLY_REFUNDED


# ---------------------------------------------------------------------------
# request_refund


async def test_refunds_cannot_exceed_the_payment(
    db_session: AsyncSession, db_sessionmaker: Sessions, payment: Payment, fake: FakeProvider
) -> None:
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)
    await service.verify_payment(db_sessionmaker, fake, payment.id, _later(1))
    now = _later(2)

    first = await service.request_refund(
        db_session, fake, payment.id, amount_santim=GROUP_TOTAL - 100, reason="r", now=now
    )
    assert first.status == RefundStatus.PROCESSED
    with pytest.raises(RefundExceedsPayment):
        await service.request_refund(
            db_session, fake, payment.id, amount_santim=101, reason="r", now=now
        )
    await service.request_refund(
        db_session, fake, payment.id, amount_santim=100, reason="r", now=now
    )
    assert (await fresh(db_session, payment)).status == PaymentStatus.REFUNDED


async def test_unpaid_payment_cannot_be_refunded(
    db_session: AsyncSession, payment: Payment, fake: FakeProvider
) -> None:
    with pytest.raises(PaymentNotRefundable):
        await service.request_refund(
            db_session, fake, payment.id, amount_santim=100, reason="r", now=_later(1)
        )


# ---------------------------------------------------------------------------
# GET /admin/refunds


async def test_admin_refunds_list_is_empty_without_refunds(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(ADMIN_REFUNDS_URL, headers=auth_headers(parties.admin))
    assert response.status_code == 200
    assert response.json()["items"] == []


async def test_admin_refunds_validates_the_status(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        ADMIN_REFUNDS_URL, params={"status": "lost"}, headers=auth_headers(parties.admin)
    )
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_admin_refunds_needs_a_token(client: AsyncClient) -> None:
    assert (await client.get(ADMIN_REFUNDS_URL)).status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.COURIER])
async def test_admin_refunds_is_for_admins_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)
    response = await client.get(ADMIN_REFUNDS_URL, headers=auth_headers(user))
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
