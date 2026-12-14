"""FX8: several payment attempts for one checkout.

A failed or cancelled attempt may be retried while the orders still wait for
payment (within the 30-minute timeout). The previous attempt is verified with
the provider first; at most one attempt is active and at most one succeeds.
"""

import asyncio
import contextlib
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.ids import uuid7
from app.db.session import get_sessionmaker
from app.modules.orders.models import CheckoutGroup, CheckoutGroupStatus, Order, OrderStatus
from app.modules.payments import repository, service
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.payments.providers import (
    FakeOutcome,
    FakeProvider,
    VerifiedStatus,
    VerifyResult,
)
from app.modules.payments.schemas import PaymentInitiateIn
from tests.modules.orders.conftest import LiveData
from tests.modules.payments.helpers import (
    INITIATE_URL,
    Checkout,
    error_code,
    fresh,
    insert_checkout,
    order_statuses,
)

Sessions = async_sessionmaker[AsyncSession]
MEET_TIMEOUT_SECONDS = 0.5


async def initiate(client: AsyncClient, checkout: Checkout, headers: dict[str, str]) -> Response:
    return await client.post(
        INITIATE_URL,
        json={"checkout_group_id": str(checkout.group.id)},
        headers={**headers, "Idempotency-Key": uuid7().hex},
    )


async def attempts(session: AsyncSession, group_id: uuid.UUID) -> list[Payment]:
    result = await session.scalars(
        select(Payment)
        .where(Payment.checkout_group_id == group_id)
        .order_by(Payment.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


async def fail(sessions: Sessions, fake: FakeProvider, payment: Payment) -> None:
    await fake.complete(payment.tx_ref, FakeOutcome.FAILED)
    await service.verify_payment(sessions, fake, payment.id, datetime.now(UTC))


async def test_fail_then_retry_then_success(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    headers: dict[str, str],
    fake: FakeProvider,
) -> None:
    await fail(db_sessionmaker, fake, payment)
    assert await order_statuses(db_session, checkout) == [OrderStatus.PENDING_PAYMENT] * 2

    response = await initiate(client, checkout, headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["payment_id"] != str(payment.id)
    assert body["tx_ref"] != payment.tx_ref
    assert body["status"] == "initiated"
    retry = await repository.get_payment(db_session, uuid.UUID(body["payment_id"]))
    assert retry is not None

    await fake.complete(retry.tx_ref, FakeOutcome.SUCCESS)
    await service.verify_payment(db_sessionmaker, fake, retry.id, datetime.now(UTC))

    first, second = await attempts(db_session, checkout.group.id)
    assert (first.status, second.status) == (PaymentStatus.FAILED, PaymentStatus.SUCCEEDED)
    assert await order_statuses(db_session, checkout) == [OrderStatus.PAYMENT_CONFIRMED] * 2
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.PAID


async def test_open_attempt_is_reused_not_duplicated(
    client: AsyncClient,
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
    headers: dict[str, str],
) -> None:
    response = await initiate(client, checkout, headers)

    assert response.status_code == 200
    assert response.json()["payment_id"] == str(payment.id)
    assert len(await attempts(db_session, checkout.group.id)) == 1


async def test_retry_after_a_late_success_returns_that_success(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    headers: dict[str, str],
    fake: FakeProvider,
) -> None:
    await fail(db_sessionmaker, fake, payment)
    # The provider changes its answer: the money did arrive after all.
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)

    response = await initiate(client, checkout, headers)

    assert response.status_code == 200, response.text
    assert response.json()["payment_id"] == str(payment.id)
    assert response.json()["status"] == "succeeded"
    assert len(await attempts(db_session, checkout.group.id)) == 1
    assert await order_statuses(db_session, checkout) == [OrderStatus.PAYMENT_CONFIRMED] * 2
    # Asking again still answers with the one successful payment.
    again = await initiate(client, checkout, headers)
    assert again.status_code == 200
    assert again.json()["payment_id"] == str(payment.id)


async def test_retry_refused_while_the_provider_still_processes_the_last_attempt(
    client: AsyncClient,
    db_session: AsyncSession,
    checkout: Checkout,
    payment: Payment,
    headers: dict[str, str],
    fake: FakeProvider,
) -> None:
    # Closed on our side (e.g. a failed status check) while the provider says pending.
    await service.apply_verification(
        db_session, fake, payment.id, VerifyResult(status=VerifiedStatus.FAILED), datetime.now(UTC)
    )

    response = await initiate(client, checkout, headers)

    assert response.status_code == 409
    assert error_code(response) == "PAYMENT_STILL_PENDING"
    assert len(await attempts(db_session, checkout.group.id)) == 1


async def test_no_retry_after_the_30_minute_payment_timeout(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    headers: dict[str, str],
    fake: FakeProvider,
) -> None:
    await fail(db_sessionmaker, fake, payment)
    await db_session.execute(
        update(Order)
        .where(Order.checkout_group_id == checkout.group.id)
        .values(created_at=Order.created_at - timedelta(minutes=31))
    )

    response = await initiate(client, checkout, headers)

    assert response.status_code == 409
    assert error_code(response) == "ORDERS_NOT_PAYABLE"
    assert len(await attempts(db_session, checkout.group.id)) == 1
    # The FX5 sweep closes the group as before.
    assert await service.sweep_unpaid_orders(db_sessionmaker, fake, datetime.now(UTC)) == 1
    assert await order_statuses(db_session, checkout) == [OrderStatus.CANCELLED] * 2


async def test_a_second_success_for_a_paid_checkout_is_held_for_review(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    headers: dict[str, str],
    fake: FakeProvider,
) -> None:
    await fail(db_sessionmaker, fake, payment)
    retry_id = uuid.UUID((await initiate(client, checkout, headers)).json()["payment_id"])
    retry = await repository.get_payment(db_session, retry_id)
    assert retry is not None
    await fake.complete(retry.tx_ref, FakeOutcome.SUCCESS)
    await service.verify_payment(db_sessionmaker, fake, retry.id, datetime.now(UTC))

    # The first attempt turns out to have been paid too.
    result = VerifyResult(
        status=VerifiedStatus.SUCCEEDED,
        amount_santim=payment.amount_santim,
        currency="ETB",
        provider_reference="LATE",
    )
    await service.apply_verification(db_session, fake, payment.id, result, datetime.now(UTC))

    first, second = await attempts(db_session, checkout.group.id)
    assert (first.status, first.amount_mismatch) == (PaymentStatus.FAILED, True)
    assert first.failure_reason is not None
    assert first.failure_reason.startswith("DUPLICATE_PAYMENT")
    assert second.status == PaymentStatus.SUCCEEDED


async def test_a_late_success_supersedes_the_open_retry(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    headers: dict[str, str],
    fake: FakeProvider,
) -> None:
    await fail(db_sessionmaker, fake, payment)
    assert (await initiate(client, checkout, headers)).status_code == 200
    result = VerifyResult(
        status=VerifiedStatus.SUCCEEDED, amount_santim=payment.amount_santim, currency="ETB"
    )

    await service.apply_verification(db_session, fake, payment.id, result, datetime.now(UTC))

    first, second = await attempts(db_session, checkout.group.id)
    assert first.status == PaymentStatus.SUCCEEDED
    assert (second.status, second.failure_reason) == (PaymentStatus.CANCELLED, "SUPERSEDED")
    assert await order_statuses(db_session, checkout) == [OrderStatus.PAYMENT_CONFIRMED] * 2


@pytest.mark.parametrize(
    "status", [PaymentStatus.INITIATED, PaymentStatus.SUCCEEDED], ids=["active", "succeeded"]
)
async def test_database_allows_one_active_and_one_successful_attempt(
    db_session: AsyncSession, payment: Payment, status: PaymentStatus
) -> None:
    if status == PaymentStatus.SUCCEEDED:
        payment.status = PaymentStatus.SUCCEEDED
        payment.paid_at = datetime.now(UTC)
        await db_session.flush()
    payment_id = uuid7()
    db_session.add(
        Payment(
            id=payment_id,
            checkout_group_id=payment.checkout_group_id,
            provider=payment.provider,
            tx_ref=service.new_tx_ref(payment_id),
            amount_santim=payment.amount_santim,
            currency=payment.currency,
            status=status,
            paid_at=datetime.now(UTC) if status == PaymentStatus.SUCCEEDED else None,
        )
    )
    with pytest.raises(IntegrityError):
        async with db_session.begin_nested():
            await db_session.flush()


# ---------------------------------------------------------------------------
# Two retries at once, on real committed connections


@pytest.fixture
async def live(test_database: None) -> AsyncIterator[LiveData]:
    data = LiveData(sessionmaker=get_sessionmaker())
    try:
        yield data
    finally:
        await data.delete_committed()


async def test_concurrent_retries_create_one_attempt(
    live: LiveData, fake: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    parties = await live.commit_parties()
    async with live.sessionmaker() as session:
        checkout = await insert_checkout(session, parties.customer, parties.merchant)
        await session.commit()
    data = PaymentInitiateIn(checkout_group_id=checkout.group.id)

    async def start() -> Payment | BaseException:
        async with live.sessionmaker() as session:
            try:
                out = await service.initiate(
                    session, fake, parties.customer, datetime.now(UTC), uuid7().hex, data
                )
            except Exception as exc:
                return exc
            await session.commit()
            payment = await repository.get_payment(session, out.payment_id)
            assert payment is not None
            return payment

    first = await start()
    assert isinstance(first, Payment)
    await fail(live.sessionmaker, fake, first)

    # Both requests take the group lock together; whoever gets it waits for
    # the other, which stays blocked until the first commits its new attempt.
    meet_start = asyncio.Barrier(2)
    meet_after = asyncio.Barrier(2)
    lock_group = repository.lock_group
    seen: set[asyncio.Task[object] | None] = set()

    async def lock_then_meet(session: AsyncSession, group_id: uuid.UUID) -> CheckoutGroup | None:
        task = asyncio.current_task()
        if task in seen:
            return await lock_group(session, group_id)
        seen.add(task)
        await meet_start.wait()
        group = await lock_group(session, group_id)
        with contextlib.suppress(TimeoutError, asyncio.BrokenBarrierError):
            await asyncio.wait_for(meet_after.wait(), MEET_TIMEOUT_SECONDS)
        return group

    monkeypatch.setattr(repository, "lock_group", lock_then_meet)
    one, two = await asyncio.gather(start(), start())
    monkeypatch.undo()

    assert isinstance(one, Payment), one
    assert isinstance(two, Payment), two
    assert one.id == two.id != first.id
    async with live.sessionmaker() as session:
        rows = await attempts(session, checkout.group.id)
        count = await session.scalar(
            select(func.count())
            .select_from(Payment)
            .where(Payment.status == "initiated")
            .where(Payment.checkout_group_id == checkout.group.id)
        )
    assert [p.status for p in rows] == [PaymentStatus.FAILED, PaymentStatus.INITIATED]
    assert count == 1
