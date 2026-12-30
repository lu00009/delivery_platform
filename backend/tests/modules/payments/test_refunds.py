"""Chapa refunds: sent once after the commit, then followed to refunded or reversed (respx)."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
import sentry_sdk
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.ledger import repository as ledger_repository
from app.modules.ledger import service as ledger
from app.modules.payments import queue, service
from app.modules.payments.errors import RefundExceedsPayment
from app.modules.payments.models import (
    Payment,
    PaymentProviderName,
    PaymentStatus,
    Refund,
    RefundStatus,
)
from app.modules.payments.providers import ChapaProvider, FakeProvider
from app.modules.users.models import User
from tests.modules.orders.helpers import Parties
from tests.modules.payments.helpers import (
    ADMIN_REFUNDS_URL,
    CHAPA_BASE,
    CHAPA_WEBHOOK_URL,
    GROUP_TOTAL,
    ORDER_TOTALS,
    Checkout,
    fresh,
    sign,
    webhook_body,
    webhook_events,
)

Queued = list[tuple[str, tuple[object, ...]]]
Sessions = async_sessionmaker[AsyncSession]
Headers = Callable[[User], dict[str, str]]

CHAPA_REFERENCE = "APfu4bAbF9Wn"
REFUND_URL = f"{CHAPA_BASE}/refund/{CHAPA_REFERENCE}"
REF_ID = "MERC-DIS-REF-1"
VERIFY_URL = f"{CHAPA_BASE}/refund/{REF_ID}/verify"


@pytest.fixture
def alerts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    sent: list[str] = []
    monkeypatch.setattr(sentry_sdk, "capture_message", lambda m, **_: sent.append(m))
    return sent


@pytest.fixture
async def paid(db_session: AsyncSession, payment: Payment) -> Payment:
    """The checkout's payment, as if Chapa had confirmed it."""
    payment.provider = PaymentProviderName.CHAPA
    payment.provider_reference = CHAPA_REFERENCE
    payment.status = PaymentStatus.SUCCEEDED
    payment.paid_at = datetime.now(UTC)
    await db_session.flush()
    return payment


async def _request(
    session: AsyncSession, chapa: ChapaProvider, payment: Payment, checkout: Checkout, order: int
) -> Refund:
    refund = await service.request_refund(
        session,
        chapa,
        payment.id,
        amount_santim=ORDER_TOTALS[order],
        reason="Out of stock",
        order_id=checkout.orders[order].id,
        now=datetime.now(UTC),
    )
    await session.commit()
    return refund


@pytest.fixture
async def refund(
    db_session: AsyncSession, chapa: ChapaProvider, paid: Payment, checkout: Checkout
) -> Refund:
    return await _request(db_session, chapa, paid, checkout, 0)


def _accept() -> respx.Route:
    return respx.post(REFUND_URL).respond(
        200, json={"status": "success", "data": {"ref": REF_ID, "status": "Refund Initiated"}}
    )


def _state(status: str) -> respx.Route:
    return respx.get(VERIFY_URL).respond(
        200, json={"status": "success", "data": {"ref_id": REF_ID, "status": status}}
    )


async def _send(sessions: Sessions, chapa: ChapaProvider, refund: Refund) -> None:
    await service.send_refund(sessions, chapa, refund.id, datetime.now(UTC))


@respx.mock
async def test_a_refund_is_recorded_first_and_sent_after_the_commit(
    db_session: AsyncSession, refund: Refund, queued: Queued
) -> None:
    # respx would fail any HTTP call made while requesting it.
    assert refund.status == RefundStatus.REQUESTED
    assert refund.sent_at is None
    assert (queue.SEND_REFUND_TASK, (str(refund.id),)) in queued
    # Owed from now on, whatever Chapa answers.
    assert await ledger_repository.event_exists(db_session, ledger.refund_key(refund.id))


@respx.mock
async def test_refund_is_sent_once_and_followed_until_refunded(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    paid: Payment,
    refund: Refund,
) -> None:
    post = _accept()
    await _send(db_sessionmaker, chapa, refund)
    await _send(db_sessionmaker, chapa, refund)  # a redelivered task

    assert post.call_count == 1
    assert f"reference=RF-{refund.id.hex}" in post.calls.last.request.content.decode()
    refund = await fresh(db_session, refund)
    assert (refund.status, refund.provider_status) == (RefundStatus.REQUESTED, "initiated")
    assert refund.provider_reference == REF_ID

    later = datetime.now(UTC) + timedelta(minutes=5)
    _state("processing")
    await service.track_refunds(db_sessionmaker, chapa, later)
    refund = await fresh(db_session, refund)
    assert (refund.status, refund.provider_status) == (RefundStatus.REQUESTED, "processing")
    assert (await fresh(db_session, paid)).status == PaymentStatus.SUCCEEDED

    _state("refunded")
    await service.track_refunds(db_sessionmaker, chapa, later)
    refund = await fresh(db_session, refund)
    assert (refund.status, refund.provider_status) == (RefundStatus.PROCESSED, "refunded")
    assert refund.processed_at is not None
    assert (await fresh(db_session, paid)).status == PaymentStatus.PARTIALLY_REFUNDED


@respx.mock
async def test_reversed_refund_fails_alerts_and_can_be_done_by_hand(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    parties: Parties,
    auth_headers: Headers,
    paid: Payment,
    checkout: Checkout,
    refund: Refund,
    alerts: list[str],
) -> None:
    _accept()
    await _send(db_sessionmaker, chapa, refund)
    _state("reversed")
    await service.track_refunds(db_sessionmaker, chapa, datetime.now(UTC) + timedelta(minutes=5))

    refund = await fresh(db_session, refund)
    assert (refund.status, refund.provider_status) == (RefundStatus.FAILED, "reversed")
    assert len(alerts) == 1 and str(refund.id) in alerts[0]
    # Still owed: it cannot be requested a second time.
    with pytest.raises(RefundExceedsPayment):
        await service.request_refund(
            db_session,
            chapa,
            paid.id,
            amount_santim=GROUP_TOTAL,
            reason="again",
            now=datetime.now(UTC),
        )

    response = await client.post(
        f"{ADMIN_REFUNDS_URL}/{refund.id}/mark-refunded",
        json={"provider_reference": "TELEBIRR-1", "note": "Sent by hand"},
        headers={**auth_headers(parties.admin), "Idempotency-Key": uuid.uuid4().hex},
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "processed"
    assert (await fresh(db_session, paid)).status == PaymentStatus.PARTIALLY_REFUNDED


@respx.mock
@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        (
            httpx.Response(400, json={"status": "failed", "message": "Insufficient Balance"}),
            "Insufficient Balance",
        ),
        (httpx.Response(500), "check in the Chapa dashboard"),
        (httpx.ReadTimeout("slow"), "check in the Chapa dashboard"),
    ],
)
async def test_chapa_error_fails_the_refund_and_alerts(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    refund: Refund,
    alerts: list[str],
    answer: httpx.Response | Exception,
    reason: str,
) -> None:
    post = respx.post(REFUND_URL).mock(side_effect=[answer])

    await _send(db_sessionmaker, chapa, refund)
    await service.track_refunds(db_sessionmaker, chapa, datetime.now(UTC) + timedelta(minutes=5))

    refund = await fresh(db_session, refund)
    assert refund.status == RefundStatus.FAILED
    assert refund.failure_reason is not None and reason in refund.failure_reason
    assert len(alerts) == 1
    assert post.call_count == 1  # never sent again


@respx.mock
async def test_tracking_sends_a_refund_whose_task_was_lost(
    db_session: AsyncSession, db_sessionmaker: Sessions, chapa: ChapaProvider, refund: Refund
) -> None:
    post = _accept()
    await service.track_refunds(db_sessionmaker, chapa, datetime.now(UTC))
    assert post.call_count == 0  # its own task may still run

    await service.track_refunds(db_sessionmaker, chapa, datetime.now(UTC) + timedelta(minutes=5))
    assert post.call_count == 1
    assert (await fresh(db_session, refund)).provider_reference == REF_ID


@respx.mock
async def test_a_refund_whose_answer_was_lost_is_never_sent_again(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    refund: Refund,
    alerts: list[str],
) -> None:
    refund.sent_at = datetime.now(UTC)  # the worker died during the call
    await db_session.commit()

    await service.track_refunds(db_sessionmaker, chapa, datetime.now(UTC) + timedelta(minutes=5))
    assert (await fresh(db_session, refund)).status == RefundStatus.REQUESTED
    await service.track_refunds(db_sessionmaker, chapa, datetime.now(UTC) + timedelta(minutes=16))

    assert (await fresh(db_session, refund)).status == RefundStatus.FAILED
    assert len(alerts) == 1


@respx.mock
async def test_tracking_survives_a_chapa_outage(
    db_session: AsyncSession, db_sessionmaker: Sessions, chapa: ChapaProvider, refund: Refund
) -> None:
    _accept()
    await _send(db_sessionmaker, chapa, refund)
    respx.get(VERIFY_URL).respond(503)
    await service.track_refunds(db_sessionmaker, chapa, datetime.now(UTC) + timedelta(minutes=5))
    assert (await fresh(db_session, refund)).status == RefundStatus.REQUESTED


async def test_a_refund_of_another_providers_payment_is_done_by_hand(
    db_session: AsyncSession, db_sessionmaker: Sessions, fake: FakeProvider, refund: Refund
) -> None:
    await service.send_refund(db_sessionmaker, fake, refund.id, datetime.now(UTC))
    assert (await fresh(db_session, refund)).status == RefundStatus.MANUAL_REQUIRED


# ---------------------------------------------------------------------------
# Webhooks


async def _webhook(
    client: AsyncClient, sessions: Sessions, chapa: ChapaProvider, queued: Queued, body: bytes
) -> None:
    response = await client.post(
        CHAPA_WEBHOOK_URL, content=body, headers={"chapa-signature": sign(body)}
    )
    assert response.status_code == 200, response.text
    name, args = queued[-1]
    assert name == queue.PROCESS_WEBHOOK_TASK
    await service.process_webhook_event(sessions, chapa, uuid.UUID(str(args[0])), datetime.now(UTC))


@respx.mock
async def test_refund_webhook_asks_chapa_and_duplicates_change_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    paid: Payment,
    refund: Refund,
    queued: Queued,
) -> None:
    _accept()
    await _send(db_sessionmaker, chapa, refund)
    route = _state("refunded")
    body = webhook_body(paid.tx_ref, event="charge.refunded", status="refunded")

    await _webhook(client, db_sessionmaker, chapa, queued, body)
    processed_at = (await fresh(db_session, refund)).processed_at
    await _webhook(client, db_sessionmaker, chapa, queued, body)

    refund = await fresh(db_session, refund)
    assert refund.status == RefundStatus.PROCESSED
    assert refund.processed_at == processed_at is not None
    assert route.call_count == 1
    assert (await fresh(db_session, paid)).status == PaymentStatus.PARTIALLY_REFUNDED


@respx.mock
async def test_webhook_word_is_not_trusted(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    paid: Payment,
    refund: Refund,
    queued: Queued,
) -> None:
    _accept()
    await _send(db_sessionmaker, chapa, refund)
    _state("processing")
    body = webhook_body(paid.tx_ref, event="charge.refunded", status="refunded")
    await _webhook(client, db_sessionmaker, chapa, queued, body)
    assert (await fresh(db_session, refund)).status == RefundStatus.REQUESTED


@respx.mock
async def test_refund_event_can_name_only_the_refund(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    refund: Refund,
    queued: Queued,
    alerts: list[str],
) -> None:
    _accept()
    await _send(db_sessionmaker, chapa, refund)
    _state("reversed")
    body = webhook_body("", event="refund.reversed", ref_id=REF_ID)
    await _webhook(client, db_sessionmaker, chapa, queued, body)
    assert (await fresh(db_session, refund)).status == RefundStatus.FAILED
    assert len(alerts) == 1


async def test_reversal_we_did_not_ask_for_is_an_alert(
    client: AsyncClient,
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    chapa: ChapaProvider,
    paid: Payment,
    queued: Queued,
    alerts: list[str],
) -> None:
    body = webhook_body(paid.tx_ref, event="charge.reversed", status="reversed")
    await _webhook(client, db_sessionmaker, chapa, queued, body)
    assert len(alerts) == 1 and str(paid.id) in alerts[0]
    (event,) = await webhook_events(db_session)
    assert event.processed is True and event.note is not None
    assert (await fresh(db_session, paid)).status == PaymentStatus.SUCCEEDED
