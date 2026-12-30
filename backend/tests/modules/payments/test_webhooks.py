"""Chapa webhooks: signature, storage, and idempotent processing verified against Chapa (respx)."""

import uuid
from datetime import UTC, datetime

import pytest
import respx
import sentry_sdk
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.modules.orders.models import CheckoutGroupStatus, OrderStatus
from app.modules.payments import queue, service
from app.modules.payments.models import Payment, PaymentProviderName, PaymentStatus
from app.modules.payments.providers import ChapaProvider, FakeProvider
from tests.modules.payments.helpers import (
    CHAPA_BASE,
    CHAPA_WEBHOOK_URL,
    GROUP_TOTAL,
    STOCK_LEFT,
    WEBHOOK_SECRET,
    Checkout,
    confirmations,
    error_code,
    fresh,
    order_statuses,
    sign,
    webhook_body,
    webhook_events,
)

Queued = list[tuple[str, tuple[object, ...]]]
Sessions = async_sessionmaker[AsyncSession]


async def _chapa_payment(session: AsyncSession, payment: Payment) -> Payment:
    """The payment as if it had been initiated with Chapa."""
    payment.provider = PaymentProviderName.CHAPA
    await session.flush()
    return payment


def _mock_verify(tx_ref: str, **data: object) -> respx.Route:
    fields: dict[str, object] = {
        "merchant_reference": tx_ref,
        "status": "SUCCESS",
        "amount": 46_050,
        "currency": "ETB",
        "chapa_reference": "CHfu4bAbF9Wn",
    }
    fields.update(data)
    return respx.get(f"{CHAPA_BASE}/payments/{tx_ref}/verify").respond(
        200, json={"message": "Payment verification result", "status": "success", "data": fields}
    )


async def _process_all(
    sessions: Sessions, provider: ChapaProvider | FakeProvider, queued: Queued
) -> None:
    """Run every queued webhook task, as the worker would."""
    for name, args in list(queued):
        if name == queue.PROCESS_WEBHOOK_TASK:
            await service.process_webhook_event(
                sessions, provider, uuid.UUID(str(args[0])), datetime.now(UTC)
            )


# ---------------------------------------------------------------------------
# Receiving


async def test_invalid_signature_is_refused_but_stored(
    client: AsyncClient, db_session: AsyncSession, payment: Payment, queued: Queued
) -> None:
    body = webhook_body(payment.tx_ref)

    response = await client.post(
        CHAPA_WEBHOOK_URL,
        content=body,
        headers={"x-chapa-signature": sign(body, "wrong-secret")},
    )

    assert response.status_code == 401
    assert error_code(response) == "INVALID_WEBHOOK_SIGNATURE"
    (event,) = await webhook_events(db_session)
    assert event.signature_valid is False
    assert event.processed is False
    assert event.tx_ref == payment.tx_ref
    assert event.raw_body == body.decode()
    assert queued == []
    assert (await fresh(db_session, payment)).status == PaymentStatus.INITIATED


async def test_missing_signature_is_refused(client: AsyncClient, payment: Payment) -> None:
    response = await client.post(CHAPA_WEBHOOK_URL, content=webhook_body(payment.tx_ref))
    assert response.status_code == 401
    assert error_code(response) == "INVALID_WEBHOOK_SIGNATURE"


async def test_valid_webhook_is_stored_and_queued_but_not_applied(
    client: AsyncClient, db_session: AsyncSession, payment: Payment, queued: Queued
) -> None:
    body = webhook_body(payment.tx_ref)

    response = await client.post(
        CHAPA_WEBHOOK_URL,
        content=body,
        headers={"x-chapa-signature": sign(body), "authorization": "Bearer secret"},
    )

    assert response.status_code == 200, response.text
    assert response.json() == {"received": True}
    (event,) = await webhook_events(db_session)
    assert event.signature_valid is True
    assert event.payment_id == payment.id
    assert event.processed is False
    assert event.headers["x-chapa-signature"] == sign(body)
    assert "authorization" not in event.headers  # only a fixed subset is kept
    assert queued == [(queue.PROCESS_WEBHOOK_TASK, (str(event.id),))]
    # The body says "success", but nothing is trusted before verify().
    assert (await fresh(db_session, payment)).status == PaymentStatus.INITIATED


@pytest.mark.parametrize("header", ["x-chapa-signature", "chapa-signature"])
async def test_signature_of_the_secret_is_accepted_but_not_stored(
    client: AsyncClient, db_session: AsyncSession, payment: Payment, queued: Queued, header: str
) -> None:
    signature = sign(WEBHOOK_SECRET.encode())

    response = await client.post(
        CHAPA_WEBHOOK_URL, content=webhook_body(payment.tx_ref), headers={header: signature}
    )

    assert response.status_code == 200, response.text
    (event,) = await webhook_events(db_session)
    assert event.signature_valid is True
    assert signature not in str(event.headers)
    assert len(queued) == 1


# ---------------------------------------------------------------------------
# Processing


@respx.mock
async def test_success_confirms_every_order_after_verifying_with_chapa(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    chapa: ChapaProvider,
    queued: Queued,
) -> None:
    await _chapa_payment(db_session, payment)
    route = _mock_verify(payment.tx_ref)
    body = webhook_body(payment.tx_ref)
    await client.post(CHAPA_WEBHOOK_URL, content=body, headers={"x-chapa-signature": sign(body)})

    await _process_all(db_sessionmaker, chapa, queued)

    assert route.call_count == 1
    payment = await fresh(db_session, payment)
    assert payment.status == PaymentStatus.SUCCEEDED
    assert payment.paid_at is not None
    assert payment.provider_reference == "CHfu4bAbF9Wn"
    assert await order_statuses(db_session, checkout) == [OrderStatus.PAYMENT_CONFIRMED] * 2
    assert (await fresh(db_session, checkout.group)).status == CheckoutGroupStatus.PAID
    (event,) = await webhook_events(db_session)
    assert event.processed is True


@respx.mock
async def test_duplicate_webhooks_are_applied_once(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    chapa: ChapaProvider,
    queued: Queued,
) -> None:
    await _chapa_payment(db_session, payment)
    route = _mock_verify(payment.tx_ref)
    body = webhook_body(payment.tx_ref)
    for _ in range(3):
        response = await client.post(
            CHAPA_WEBHOOK_URL, content=body, headers={"x-chapa-signature": sign(body)}
        )
        assert response.status_code == 200

    await _process_all(db_sessionmaker, chapa, queued)
    await _process_all(db_sessionmaker, chapa, queued)  # a task redelivered by Celery

    # Once succeeded, later events do not even ask Chapa again.
    assert route.call_count == 1
    assert await confirmations(db_session, checkout) == 2  # one per order
    events = await webhook_events(db_session)
    assert len(events) == 3
    assert all(e.processed for e in events)


@respx.mock
async def test_amount_mismatch_is_held_for_review(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    chapa: ChapaProvider,
    queued: Queued,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alerts: list[str] = []
    monkeypatch.setattr(sentry_sdk, "capture_message", lambda m, **_: alerts.append(m))
    await _chapa_payment(db_session, payment)
    _mock_verify(payment.tx_ref, amount=46_049)
    body = webhook_body(payment.tx_ref, amount="46049")
    await client.post(CHAPA_WEBHOOK_URL, content=body, headers={"x-chapa-signature": sign(body)})

    await _process_all(db_sessionmaker, chapa, queued)

    payment = await fresh(db_session, payment)
    assert payment.status == PaymentStatus.PENDING
    assert payment.amount_mismatch is True
    assert payment.paid_at is None
    assert payment.failure_reason is not None
    assert str(GROUP_TOTAL) in payment.failure_reason and "46049" in payment.failure_reason
    assert await order_statuses(db_session, checkout) == [OrderStatus.PENDING_PAYMENT] * 2
    assert len(alerts) == 1


@respx.mock
async def test_chapas_fee_on_top_is_not_a_mismatch(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    chapa: ChapaProvider,
) -> None:
    await _chapa_payment(db_session, payment)
    _mock_verify(payment.tx_ref, amount=GROUP_TOTAL + 1_151, service_fee=1_151)
    await service.verify_payment(db_sessionmaker, chapa, payment.id, datetime.now(UTC))
    payment = await fresh(db_session, payment)
    assert (payment.status, payment.amount_mismatch) == (PaymentStatus.SUCCEEDED, False)
    assert payment.amount_santim == GROUP_TOTAL  # the fee is not our money


@respx.mock
async def test_wrong_currency_is_a_mismatch(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    chapa: ChapaProvider,
) -> None:
    await _chapa_payment(db_session, payment)
    _mock_verify(payment.tx_ref, currency="USD")
    await service.verify_payment(db_sessionmaker, chapa, payment.id, datetime.now(UTC))
    payment = await fresh(db_session, payment)
    assert (payment.status, payment.amount_mismatch) == (PaymentStatus.PENDING, True)


@respx.mock
async def test_failure_keeps_orders_waiting_for_a_retry(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    checkout: Checkout,
    payment: Payment,
    chapa: ChapaProvider,
) -> None:
    await _chapa_payment(db_session, payment)
    _mock_verify(payment.tx_ref, status="FAILED")

    await service.verify_payment(db_sessionmaker, chapa, payment.id, datetime.now(UTC))

    payment = await fresh(db_session, payment)
    assert payment.status == PaymentStatus.FAILED
    assert payment.failure_reason == "PAYMENT_FAILED"
    # The customer may retry; the 30-minute timeout still closes the orders.
    assert await order_statuses(db_session, checkout) == [OrderStatus.PENDING_PAYMENT] * 2
    assert (await fresh(db_session, checkout.group)).status != CheckoutGroupStatus.CANCELLED
    product = await fresh(db_session, checkout.product)
    assert product.stock_qty == STOCK_LEFT


async def test_webhook_for_an_unknown_tx_ref_is_noted(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    fake: FakeProvider,
    queued: Queued,
) -> None:
    body = webhook_body("DP-unknown")
    response = await client.post(
        CHAPA_WEBHOOK_URL, content=body, headers={"x-chapa-signature": sign(body)}
    )
    assert response.status_code == 200
    await _process_all(db_sessionmaker, fake, queued)
    (event,) = await webhook_events(db_session)
    assert event.processed is True
    assert event.note == "No payment has this tx_ref."


async def test_payout_webhook_asks_about_that_payout(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    queued: Queued,
) -> None:
    body = webhook_body("PO-1", webhook_type="payout", event="payout.success")
    await client.post(CHAPA_WEBHOOK_URL, content=body, headers={"x-chapa-signature": sign(body)})
    await _process_all(db_sessionmaker, chapa, queued)
    (event,) = await webhook_events(db_session)
    assert event.processed is True
    assert queued[-1] == ("payouts.check_transfer", ("PO-1",))


# ---------------------------------------------------------------------------
# The fake checkout page (dev)


async def test_fake_checkout_success_confirms_the_orders(
    client: AsyncClient, db_session: AsyncSession, checkout: Checkout, payment: Payment
) -> None:
    page = await client.get(f"/api/v1/payments/fake/{payment.tx_ref}")
    assert page.status_code == 200
    assert "460.50 ETB" in page.text
    assert f"/api/v1/payments/fake/{payment.tx_ref}/success" in page.text

    done = await client.post(f"/api/v1/payments/fake/{payment.tx_ref}/success")

    assert done.status_code == 200
    assert "succeeded" in done.text
    assert (await fresh(db_session, payment)).status == PaymentStatus.SUCCEEDED
    assert await order_statuses(db_session, checkout) == [OrderStatus.PAYMENT_CONFIRMED] * 2


async def test_fake_checkout_fail_leaves_the_orders_payable(
    client: AsyncClient, db_session: AsyncSession, checkout: Checkout, payment: Payment
) -> None:
    done = await client.post(f"/api/v1/payments/fake/{payment.tx_ref}/failed")
    assert done.status_code == 200
    assert (await fresh(db_session, payment)).status == PaymentStatus.FAILED
    assert await order_statuses(db_session, checkout) == [OrderStatus.PENDING_PAYMENT] * 2


async def test_fake_checkout_is_hidden_with_chapa(
    client: AsyncClient, payment: Payment, payment_settings: Settings, app: FastAPI
) -> None:
    chapa_settings = payment_settings.model_copy(update={"payment_provider": "chapa"})
    app.dependency_overrides[get_settings] = lambda: chapa_settings
    assert (await client.get(f"/api/v1/payments/fake/{payment.tx_ref}")).status_code == 404
    response = await client.post(f"/api/v1/payments/fake/{payment.tx_ref}/success")
    assert response.status_code == 404


async def test_fake_outcome_is_validated(client: AsyncClient, payment: Payment) -> None:
    response = await client.post(f"/api/v1/payments/fake/{payment.tx_ref}/maybe")
    assert response.status_code == 422
