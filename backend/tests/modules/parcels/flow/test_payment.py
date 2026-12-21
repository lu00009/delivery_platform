"""Paying for a parcel: the parcel payment target, retries, and the unpaid sweep (FX5)."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.dispatch.models import DispatchJob
from app.modules.dispatch.start import ADVANCE_TASK
from app.modules.ledger.service import customer_account
from app.modules.orders.state_machine import Actor
from app.modules.parcels import state_machine
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.models import ParcelStatus
from app.modules.payments import service as payments_service
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.payments.providers import FakeOutcome, FakeProvider
from app.modules.payments.service import PAYMENT_TIMEOUT
from app.modules.users.models import User, UserRole
from tests.conftest import SentTask
from tests.factories import UserFactory
from tests.modules.parcels.flow.helpers import (
    code_of,
    current_payment,
    fresh_parcel,
    initiate,
    ledger_of,
    new_parcel,
    pay,
    statuses,
)
from tests.modules.parcels.helpers import PARCELS_URL, error_code

Headers = Callable[[User], dict[str, str]]
S = ParcelStatus


async def test_payment_success_starts_the_search_and_shows_the_pickup_code(
    client: AsyncClient,
    db_session: AsyncSession,
    headers: dict[str, str],
    sender: User,
    fake: FakeProvider,
    sent_tasks: list[SentTask],
) -> None:
    parcel_id = await new_parcel(client, headers)
    before = await fresh_parcel(db_session, parcel_id)
    assert before.pickup_code_hash is None and before.tracking_token is None

    payment = await pay(client, db_session, headers, fake, parcel_id)

    assert payment.status == PaymentStatus.SUCCEEDED
    assert (payment.parcel_id, payment.checkout_group_id) == (parcel_id, None)
    assert payment.amount_santim == before.total_santim
    parcel = await fresh_parcel(db_session, parcel_id)
    assert parcel.status == S.SEARCHING_COURIER
    assert parcel.tracking_token
    assert await statuses(db_session, parcel_id) == ["pending_payment", "searching_courier"]
    job = await db_session.scalar(select(DispatchJob).where(DispatchJob.parcel_id == parcel_id))
    assert job is not None and job.order_id is None
    await db_session.commit()  # the first engine run is queued after the commit
    assert SentTask(ADVANCE_TASK, (str(parcel_id), "parcel"), None) in sent_tasks
    # The sender holds the money until the parcel is settled.
    assert await ledger_of(db_session, parcel_id) == {
        "payment_gateway": -parcel.total_santim,
        customer_account(sender.id): parcel.total_santim,
    }

    response = await client.get(f"{PARCELS_URL}/{parcel_id}", headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["pickup_code"] == await code_of(db_session, parcel_id, CodeKind.PICKUP)
    assert body["return_code"] is None


async def test_one_payment_per_parcel_is_reused_while_open(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str]
) -> None:
    parcel_id = await new_parcel(client, headers)

    first = await initiate(client, headers, parcel_id)
    second = await initiate(client, headers, parcel_id)

    assert first.status_code == second.status_code == 200
    assert first.json()["payment_id"] == second.json()["payment_id"]
    assert first.json()["parcel_id"] == str(parcel_id)
    assert first.json()["checkout_group_id"] is None


async def test_a_failed_payment_can_be_retried_once_and_then_succeeds(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str], fake: FakeProvider
) -> None:
    parcel_id = await new_parcel(client, headers)
    failed = await pay(client, db_session, headers, fake, parcel_id, FakeOutcome.FAILED)
    assert failed.status == PaymentStatus.FAILED
    assert (await fresh_parcel(db_session, parcel_id)).status == S.PENDING_PAYMENT

    retried = await pay(client, db_session, headers, fake, parcel_id)

    assert retried.id != failed.id
    assert retried.status == PaymentStatus.SUCCEEDED
    assert (await fresh_parcel(db_session, parcel_id)).status == S.SEARCHING_COURIER
    rows = await db_session.scalars(select(Payment).where(Payment.parcel_id == parcel_id))
    assert sorted(p.status.value for p in rows) == ["failed", "succeeded"]

    # Paid: initiating again returns the paid payment, it never charges twice.
    again = await initiate(client, headers, parcel_id)
    assert again.status_code == 200
    assert again.json()["payment_id"] == str(retried.id)


async def test_initiate_needs_exactly_one_target(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    parcel_id = await new_parcel(client, headers)

    both = await client.post(
        "/api/v1/payments/initiate",
        json={"parcel_id": str(parcel_id), "checkout_group_id": str(parcel_id)},
        headers={**headers, "Idempotency-Key": "k-both"},
    )
    neither = await client.post(
        "/api/v1/payments/initiate", json={}, headers={**headers, "Idempotency-Key": "k-none"}
    )

    assert both.status_code == neither.status_code == 422
    assert error_code(both) == "VALIDATION_FAILED"


async def test_only_the_sender_pays_for_the_parcel(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    parcel_id = await new_parcel(client, headers)
    stranger = auth_headers(await user_factory(role=UserRole.CUSTOMER))
    courier = auth_headers(await user_factory(role=UserRole.COURIER))

    anonymous = await client.post(
        "/api/v1/payments/initiate",
        json={"parcel_id": str(parcel_id)},
        headers={"Idempotency-Key": "k-anon"},
    )
    as_stranger = await initiate(client, stranger, parcel_id)
    as_courier = await initiate(client, courier, parcel_id)

    assert anonymous.status_code == 401
    assert as_stranger.status_code == 404
    assert error_code(as_stranger) == "PARCEL_NOT_FOUND"
    assert as_courier.status_code == 403


async def test_a_paid_or_cancelled_parcel_is_not_payable_again(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str]
) -> None:
    parcel_id = await new_parcel(client, headers)
    response = await client.post(f"{PARCELS_URL}/{parcel_id}/cancel", json={}, headers=headers)
    assert response.status_code == 200, response.text

    again = await initiate(client, headers, parcel_id)

    assert again.status_code == 409
    assert error_code(again) == "ORDERS_NOT_PAYABLE"


async def test_the_unpaid_sweep_cancels_a_stale_parcel(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    headers: dict[str, str],
    fake: FakeProvider,
) -> None:
    parcel_id = await new_parcel(client, headers)
    response = await initiate(client, headers, parcel_id)
    assert response.status_code == 200
    later = datetime.now(UTC) + PAYMENT_TIMEOUT + timedelta(minutes=1)

    expired = await payments_service.sweep_unpaid_orders(db_sessionmaker, fake, later)

    assert expired == 1
    assert (await fresh_parcel(db_session, parcel_id)).status == S.CANCELLED
    assert (await current_payment(db_session, parcel_id)).status in (
        PaymentStatus.CANCELLED,
        PaymentStatus.FAILED,
    )
    # Running it again changes nothing.
    assert await payments_service.sweep_unpaid_orders(db_sessionmaker, fake, later) == 0


async def test_the_sweep_confirms_a_stale_parcel_whose_money_arrived(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    headers: dict[str, str],
    fake: FakeProvider,
) -> None:
    parcel_id = await new_parcel(client, headers)
    assert (await initiate(client, headers, parcel_id)).status_code == 200
    payment = await current_payment(db_session, parcel_id)
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)
    later = datetime.now(UTC) + PAYMENT_TIMEOUT + timedelta(minutes=1)

    assert await payments_service.sweep_unpaid_orders(db_sessionmaker, fake, later) == 0

    assert (await fresh_parcel(db_session, parcel_id)).status == S.SEARCHING_COURIER


async def test_money_arriving_after_a_cancel_is_refunded(
    client: AsyncClient, db_session: AsyncSession, headers: dict[str, str], fake: FakeProvider
) -> None:
    parcel_id = await new_parcel(client, headers)
    assert (await initiate(client, headers, parcel_id)).status_code == 200
    payment = await current_payment(db_session, parcel_id)
    # The sender gives up; the provider then reports the money arrived after all.
    await state_machine.transition(db_session, parcel_id, S.CANCELLED, Actor.system())
    await fake.complete(payment.tx_ref, FakeOutcome.SUCCESS)

    await payments_service.verify_and_apply(db_session, fake, payment, datetime.now(UTC))

    assert (await fresh_parcel(db_session, parcel_id)).status == S.CANCELLED
    assert await ledger_of(db_session, parcel_id) == {}  # in and straight back out
