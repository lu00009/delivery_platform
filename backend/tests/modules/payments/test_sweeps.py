"""FX5 safety sweeps for lost timers (payments and orders), with a frozen clock.

Each sweep takes ``now``; the tests pass instants relative to when the rows
were created. Every sweep is run twice to show it is idempotent.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.orders.models import AttentionReason, CheckoutGroupStatus, Order, OrderStatus
from app.modules.payments import service
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.payments.providers import (
    FakeOutcome,
    FakeProvider,
    VerifiedStatus,
    VerifyResult,
)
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

Sessions = async_sessionmaker[AsyncSession]


def at(minutes: float) -> datetime:
    """A frozen clock ``minutes`` after the rows were created (at the test's start)."""
    return datetime.now(UTC) + timedelta(minutes=minutes)


async def stock(session: AsyncSession, checkout: Checkout) -> int | None:
    return (await fresh(session, checkout.product)).stock_qty


async def cancel_reasons(session: AsyncSession, checkout: Checkout) -> list[str | None]:
    return [(await fresh(session, o)).cancel_reason for o in checkout.orders]


# ---------------------------------------------------------------------------
# 1. pending_payment orders older than 30 min


async def test_unpaid_orders_without_a_payment_are_cancelled_after_30_minutes(
    db_session: AsyncSession, db_sessionmaker: Sessions, checkout: Checkout, fake: FakeProvider
) -> None:
    assert await service.sweep_unpaid_orders(db_sessionmaker, fake, at(29)) == 0
    assert await order_statuses(db_session, checkout) == [OrderStatus.PENDING_PAYMENT] * 2

    assert await service.sweep_unpaid_orders(db_sessionmaker, fake, at(31)) == 1

    assert await order_statuses(db_session, checkout) == [OrderStatus.CANCELLED] * 2
    assert await cancel_reasons(db_session, checkout) == ["PAYMENT_TIMEOUT"] * 2
    assert await stock(db_session, checkout) == STOCK_LEFT + 2 * QUANTITY
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.CANCELLED
    # Idempotent: nothing left, stock restored once.
    assert await service.sweep_unpaid_orders(db_sessionmaker, fake, at(33)) == 0
    assert await stock(db_session, checkout) == STOCK_LEFT + 2 * QUANTITY


async def test_unpaid_orders_with_a_started_payment_are_cancelled_and_payment_failed(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    assert await service.sweep_unpaid_orders(db_sessionmaker, fake, at(31)) == 1

    assert await order_statuses(db_session, checkout) == [OrderStatus.CANCELLED] * 2
    closed = await payment_of(db_session, checkout)
    assert (closed.status, closed.failure_reason) == (PaymentStatus.FAILED, "PAYMENT_TIMEOUT")
    assert await stock(db_session, checkout) == STOCK_LEFT + 2 * QUANTITY


async def test_unpaid_sweep_confirms_orders_whose_money_did_arrive(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)  # the webhook was lost

    assert await service.sweep_unpaid_orders(db_sessionmaker, fake, at(31)) == 0

    assert await order_statuses(db_session, checkout) == [OrderStatus.PAYMENT_CONFIRMED] * 2
    assert await stock(db_session, checkout) == STOCK_LEFT


# ---------------------------------------------------------------------------
# 2. payment_confirmed orders past merchant_accept_timeout_sec (default 300 s)


async def _paid(session: AsyncSession, fake: FakeProvider, payment: Payment) -> None:
    result = VerifyResult(
        status=VerifiedStatus.SUCCEEDED, amount_santim=GROUP_TOTAL, currency="ETB"
    )
    await service.apply_verification(session, fake, payment.id, result, datetime.now(UTC))


async def test_unaccepted_paid_orders_are_rejected_and_refunded_after_the_timeout(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    from app.modules.orders import service as orders_service

    await _paid(db_session, fake, payment)

    assert await orders_service.sweep_unaccepted(db_sessionmaker, fake, at(4)) == 0
    assert await orders_service.sweep_unaccepted(db_sessionmaker, fake, at(6)) == 2

    assert await order_statuses(db_session, checkout) == [OrderStatus.REJECTED] * 2
    assert await cancel_reasons(db_session, checkout) == ["MERCHANT_TIMEOUT"] * 2
    refunds = await refunds_of(db_session, await payment_of(db_session, checkout))
    assert sorted(r.amount_santim for r in refunds) == sorted(ORDER_TOTALS)
    assert await stock(db_session, checkout) == STOCK_LEFT + 2 * QUANTITY
    # Idempotent.
    assert await orders_service.sweep_unaccepted(db_sessionmaker, fake, at(8)) == 0
    assert len(await refunds_of(db_session, await payment_of(db_session, checkout))) == 2


# ---------------------------------------------------------------------------
# 4. late success on a payment closed by timeout


async def test_late_success_after_timeout_refunds_alerts_and_never_revives(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await service.sweep_unpaid_orders(db_sessionmaker, fake, at(31))
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)  # the money arrives late

    assert await service.recheck_closed_payments(db_sessionmaker, fake, at(40)) == 1

    assert await order_statuses(db_session, checkout) == [OrderStatus.CANCELLED] * 2
    late = await payment_of(db_session, checkout)
    assert late.status == PaymentStatus.REFUNDED
    refunds = await refunds_of(db_session, late)
    assert sorted(r.amount_santim for r in refunds) == sorted(ORDER_TOTALS)
    for order in checkout.orders:
        flagged: Order = await fresh(db_session, order)
        assert flagged.needs_attention
        assert flagged.needs_attention_reason == AttentionReason.PAYMENT_MISMATCH
    # Idempotent: the payment is settled now and is not asked again.
    assert await service.recheck_closed_payments(db_sessionmaker, fake, at(50)) == 0
    assert len(await refunds_of(db_session, late)) == 2


async def test_recheck_leaves_payments_that_really_failed_alone(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await service.sweep_unpaid_orders(db_sessionmaker, fake, at(31))

    assert await service.recheck_closed_payments(db_sessionmaker, fake, at(40)) == 0
    assert (await payment_of(db_session, checkout)).status == PaymentStatus.FAILED


async def test_recheck_ignores_payments_closed_more_than_24_hours_ago(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    fake: FakeProvider,
) -> None:
    await service.sweep_unpaid_orders(db_sessionmaker, fake, at(31))
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)

    assert await service.recheck_closed_payments(db_sessionmaker, fake, at(25 * 60)) == 0
    assert (await payment_of(db_session, checkout)).status == PaymentStatus.FAILED
