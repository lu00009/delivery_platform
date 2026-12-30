"""Payouts through Chapa: banks, sending, following, and what goes wrong. Chapa is mocked."""

import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
import sentry_sdk
from fastapi import FastAPI
from httpx import AsyncClient
from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import ExternalServiceError
from app.modules.couriers.models import CourierStatus
from app.modules.ledger import service as ledger
from app.modules.payments.providers import ChapaClient
from app.modules.payouts import banks, repository, service, transfers, withdrawals
from app.modules.payouts.chapa import ChapaPayoutProvider
from app.modules.payouts.models import Payout, PayoutMethod, PayoutPartyType, PayoutStatus
from app.modules.payouts.providers import (
    ManualProvider,
    PayoutBank,
    Transfer,
    TransferStatus,
    build_payout_provider,
    transfer_reference,
)
from app.modules.payouts.router import get_payout_provider
from app.modules.users.models import User
from tests.conftest import SentTask
from tests.modules.ledger.helpers import ADMIN_PAYOUTS_URL
from tests.modules.orders.helpers import Parties, error_code
from tests.modules.payouts.helpers import (
    COURIER_ACCOUNT_URL,
    COURIER_NET,
    COURIER_PAYOUTS_URL,
    MERCHANT_NET,
    account_row,
    add_accounts,
    idem,
    take_back,
    withdraw,
)

Headers = Callable[[User], dict[str, str]]
Sessions = async_sessionmaker[AsyncSession]

BASE = "https://chapa.test/v2"
BANKS = f"{BASE}/payouts/banks"
BALANCES = f"{BASE}/balances"
PAYOUTS = f"{BASE}/payouts"
OPTIONS_URL = "/api/v1/payout-options"
AMOUNT = 15_000
RUN = "payouts.run_transfers"


def bank_row(slug: str, name: str, **changes: Any) -> dict[str, Any]:
    limits = {"is_enabled": True, "min_amount": 100, "max_amount": 7_500_000}
    return {
        "bank_name": name,
        "bank_slug": slug,
        "type": "bank",
        "is_active": True,
        "supported_currencies": {
            "ETB": {"default_min": 1, "default_max": 100, "countries": {"ET": limits}}
        },
        **changes,
    }


TELEBIRR = bank_row("telebirr", "telebirr")
AWASH = bank_row("awash_bank", "Awash Bank")
ROWS = [
    TELEBIRR,
    AWASH,
    bank_row("mpesa", "M-Pesa", type="wallet"),
    bank_row("closed", "Closed Bank", is_active=False),
    bank_row("airtel", "Airtel", supported_currencies={"UGX": {"countries": {}}}),
    bank_row(
        "off",
        "Off Bank",
        supported_currencies={"ETB": {"countries": {"ET": {"is_enabled": False}}}},
    ),
]


def ok(data: Any) -> httpx.Response:
    return httpx.Response(200, json={"status": "success", "message": "ok", "data": data})


def refused(code: str, message: str = "No", status: int = 400) -> httpx.Response:
    body = {"status": "error", "message": message, "error": {"code": code, "details": None}}
    return httpx.Response(status, json=body)


NOT_FOUND = refused("NOT_FOUND", "Payout not found")


def verified(payout_id: uuid.UUID, status: str, **changes: Any) -> httpx.Response:
    return ok(
        {
            "chapa_reference": "CP_T_1",
            "merchant_reference": transfer_reference(payout_id),
            "amount": AMOUNT,
            "currency": "ETB",
            "status": status,
            "service_fee": 500,
            **changes,
        }
    )


def mock_verify(payout_id: uuid.UUID, response: httpx.Response) -> respx.Route:
    return respx.get(f"{PAYOUTS}/{transfer_reference(payout_id)}/verify").mock(
        return_value=response
    )


def mock_ready(available: int = 10_000_000, rows: list[dict[str, Any]] | None = None) -> None:
    respx.get(BANKS).mock(return_value=ok(ROWS if rows is None else rows))
    respx.get(BALANCES).mock(
        return_value=ok({"available_balance": {"ETB": available}, "ledger_balance": {"ETB": 0}})
    )


CREATED = ok({"chapa_reference": "CP_T_1", "status": "PENDING"})


@pytest.fixture
def chapa() -> ChapaPayoutProvider:
    return ChapaPayoutProvider(
        ChapaClient(base_url=BASE, secret_key="CHAPA_TEST_key", backoff_seconds=0)
    )


@pytest.fixture
def through_chapa(app: FastAPI, chapa: ChapaPayoutProvider) -> None:
    app.dependency_overrides[get_payout_provider] = lambda: chapa


@pytest.fixture
def alerts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    sent: list[str] = []
    monkeypatch.setattr(sentry_sdk, "capture_message", lambda m, **_: sent.append(m))
    return sent


@pytest.fixture
async def payout_id(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    earned: None,
    settled: None,
    through_chapa: None,
    auth_headers: Headers,
) -> uuid.UUID:
    """A courier's withdrawal of AMOUNT to Telebirr, waiting to be sent by Chapa."""
    await add_accounts(db_session, parties)
    response = await withdraw(
        client, COURIER_PAYOUTS_URL, auth_headers(parties.courier_user), AMOUNT
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


@pytest.fixture
def run(db_sessionmaker: Sessions, redis: Redis, chapa: ChapaPayoutProvider) -> Callable[..., Any]:
    async def go(now: datetime | None = None) -> int:
        return await transfers.run(db_sessionmaker, redis, chapa, now or datetime.now(UTC))

    return go


async def fresh(session: AsyncSession, payout_id: uuid.UUID) -> Payout:
    payout = await repository.get(session, payout_id)
    assert payout is not None
    await session.refresh(payout)
    return payout


async def courier_balance(session: AsyncSession, parties: Parties) -> int:
    return await ledger.balance(session, ledger.courier_account(parties.courier.id))


# ---------------------------------------------------------------------------
# Choosing where to be paid


@respx.mock
async def test_options_list_chapas_banks_and_are_kept_for_a_day(
    client: AsyncClient,
    redis: Redis,
    parties: Parties,
    through_chapa: None,
    chapa: ChapaPayoutProvider,
    auth_headers: Headers,
) -> None:
    route = respx.get(BANKS).mock(return_value=ok(ROWS))
    headers = auth_headers(parties.courier_user)
    first = await client.get(OPTIONS_URL, headers=headers)
    second = await client.get(OPTIONS_URL, headers=headers)

    # Not a wallet, a closed bank, another currency or one switched off here.
    assert first.json() == second.json() == {"telebirr": True, "banks": ["Awash Bank"]}
    assert route.call_count == 1
    assert route.calls.last.request.url.params["country"] == "ET"

    tomorrow = datetime.now(UTC) + timedelta(days=1)
    route.mock(return_value=httpx.Response(503))  # an old list is better than none
    assert (await banks.options(redis, chapa, tomorrow)).banks == ["Awash Bank"]
    route.mock(return_value=ok([AWASH]))
    renewed = await banks.options(redis, chapa, tomorrow)
    assert renewed.telebirr is False


@respx.mock
async def test_options_without_any_list_are_a_502(
    client: AsyncClient,
    redis: Redis,
    parties: Parties,
    through_chapa: None,
    auth_headers: Headers,
) -> None:
    route = respx.get(BANKS).mock(return_value=refused("UNAUTHORIZED", status=401))
    headers = auth_headers(parties.courier_user)
    assert (await client.get(OPTIONS_URL, headers=headers)).status_code == 502
    route.mock(return_value=ok([]))
    assert (await client.get(OPTIONS_URL, headers=headers)).status_code == 502
    assert (await client.get(OPTIONS_URL)).status_code == 401


async def test_any_bank_may_be_typed_when_finance_pays(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(OPTIONS_URL, headers=auth_headers(parties.owner))
    assert response.json() == {"telebirr": True, "banks": None}


@respx.mock
async def test_the_account_must_be_on_the_list(
    client: AsyncClient,
    db_session: AsyncSession,
    redis: Redis,
    parties: Parties,
    through_chapa: None,
    auth_headers: Headers,
) -> None:
    respx.get(BANKS).mock(return_value=ok([AWASH]))
    parties.courier.status = CourierStatus.DRAFT  # no code needed yet
    await db_session.flush()
    headers = auth_headers(parties.courier_user)
    bank = {
        "method": "bank_transfer",
        "account_holder_name": "Chaltu Tadesse",
        "account_number": "1000123456789",
    }
    telebirr = {
        "method": "telebirr",
        "account_holder_name": "Chaltu Tadesse",
        "telebirr_phone": "0911223344",
    }

    saved = await client.put(
        COURIER_ACCOUNT_URL, json={**bank, "bank_name": "awash bank"}, headers=headers
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["bank_name"] == "Awash Bank"
    for body in ({**bank, "bank_name": "Bank of Nowhere"}, telebirr):
        response = await client.put(COURIER_ACCOUNT_URL, json=body, headers=headers)
        assert response.status_code == 422
        assert error_code(response) == "PAYOUT_DESTINATION_UNSUPPORTED"


# ---------------------------------------------------------------------------
# Sent and paid


@respx.mock
async def test_a_withdrawal_is_sent_once_and_paid_when_chapa_confirms(
    db_session: AsyncSession,
    parties: Parties,
    payout_id: uuid.UUID,
    run: Callable[..., Any],
    sent_tasks: list[SentTask],
    alerts: list[str],
) -> None:
    assert RUN in [t.name for t in sent_tasks]  # not left to the next tick
    mock_ready()
    send = respx.post(PAYOUTS).mock(return_value=CREATED)
    verify = mock_verify(payout_id, verified(payout_id, "PENDING"))

    assert await run() == 1
    request = send.calls.last.request
    reference = transfer_reference(payout_id)
    assert request.headers["Idempotency-Key"] == reference and len(reference) == 20
    assert json.loads(request.content) == {
        "amount": AMOUNT,
        "currency": "ETB",
        "merchant_reference": reference,
        "reason": "AdamaGo payout",
        "account": {
            "account_name": "Chaltu Tadesse",
            "account_number": "251911223344",
            "bank_slug": "telebirr",
            "bank_name": "telebirr",
        },
    }
    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider_status) == (PayoutStatus.PROCESSING, "pending")

    verify.mock(return_value=verified(payout_id, "SUCCESS"))
    assert await run() == 0
    assert send.call_count == 1
    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.reference) == (PayoutStatus.PAID, "CP_T_1")
    assert (payout.method, payout.paid_by_admin_id) == (PayoutMethod.TELEBIRR, None)
    assert await courier_balance(db_session, parties) == COURIER_NET - AMOUNT
    assert alerts == []


@respx.mock
async def test_the_weekly_payout_goes_to_a_bank(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    parties: Parties,
    earned: None,
    chapa: ChapaPayoutProvider,
    run: Callable[..., Any],
) -> None:
    await add_accounts(db_session, parties)
    await withdrawals.run_weekly(db_sessionmaker, chapa, datetime.now(UTC), 0)
    mock_ready()
    send = respx.post(PAYOUTS).mock(return_value=CREATED)
    respx.get(url__regex=rf"{PAYOUTS}/PO-\w+/verify").mock(return_value=NOT_FOUND)

    assert await run() == 2
    accounts = [json.loads(c.request.content)["account"] for c in send.calls]
    assert ("awash_bank", "1000123456789") in [
        (a["bank_slug"], a["account_number"]) for a in accounts
    ]


@respx.mock
async def test_the_amount_must_be_ours_or_ours_plus_the_fee(
    db_session: AsyncSession, payout_id: uuid.UUID, run: Callable[..., Any], alerts: list[str]
) -> None:
    mock_ready()
    respx.post(PAYOUTS).mock(return_value=CREATED)
    verify = mock_verify(payout_id, verified(payout_id, "SUCCESS", amount=AMOUNT - 1))
    await run()
    await run()
    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider_status) == (PayoutStatus.PROCESSING, "amount_mismatch")
    assert len(alerts) == 1  # once, not at every run

    verify.mock(return_value=verified(payout_id, "SUCCESS", currency="USD"))
    await run()
    assert (await fresh(db_session, payout_id)).status == PayoutStatus.PROCESSING

    verify.mock(return_value=verified(payout_id, "SUCCESS", amount=AMOUNT + 500))
    await run()
    assert (await fresh(db_session, payout_id)).status == PayoutStatus.PAID


# ---------------------------------------------------------------------------
# Not sent


@respx.mock
async def test_a_payout_our_chapa_balance_does_not_cover_waits(
    db_session: AsyncSession, payout_id: uuid.UUID, run: Callable[..., Any], alerts: list[str]
) -> None:
    mock_ready(available=AMOUNT - 1)
    send = respx.post(PAYOUTS).mock(return_value=CREATED)
    assert (await run(), await run()) == (0, 0)
    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider_status) == (PayoutStatus.REQUESTED, "low_balance")
    assert payout.provider == "chapa" and not send.called
    assert len(alerts) == 1

    mock_ready(available=AMOUNT)
    mock_verify(payout_id, verified(payout_id, "PENDING"))
    assert await run() == 1


@respx.mock
async def test_the_balance_is_counted_down_within_a_run(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    parties: Parties,
    earned: None,
    chapa: ChapaPayoutProvider,
    run: Callable[..., Any],
) -> None:
    await add_accounts(db_session, parties)
    await withdrawals.run_weekly(db_sessionmaker, chapa, datetime.now(UTC), 0)
    mock_ready(available=MERCHANT_NET + COURIER_NET - 1)
    respx.post(PAYOUTS).mock(return_value=CREATED)
    respx.get(url__regex=rf"{PAYOUTS}/PO-\w+/verify").mock(return_value=NOT_FOUND)
    assert await run() == 1


@respx.mock
async def test_nothing_is_sent_while_chapa_does_not_answer(
    db_session: AsyncSession, payout_id: uuid.UUID, run: Callable[..., Any], alerts: list[str]
) -> None:
    mock_ready()
    respx.get(BALANCES).mock(side_effect=httpx.ConnectTimeout("slow"))
    send = respx.post(PAYOUTS)
    assert await run() == 0
    assert not send.called and alerts == []
    assert (await fresh(db_session, payout_id)).status == PayoutStatus.REQUESTED


@respx.mock
async def test_a_wrong_account_fails_the_payout_and_returns_the_money(
    db_session: AsyncSession, parties: Parties, payout_id: uuid.UUID, run: Callable[..., Any]
) -> None:
    mock_ready()
    respx.post(PAYOUTS).mock(return_value=refused("INVALID_FORMAT", "Invalid account number"))
    assert await run() == 0
    payout = await fresh(db_session, payout_id)
    assert payout.status == PayoutStatus.FAILED
    assert payout.failure_reason == "Chapa refused the payout: Invalid account number"
    assert await courier_balance(db_session, parties) == COURIER_NET


@respx.mock
async def test_any_other_refusal_gives_the_payout_to_finance(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    payout_id: uuid.UUID,
    run: Callable[..., Any],
    auth_headers: Headers,
    alerts: list[str],
) -> None:
    mock_ready()
    message = "API transfers are disabled for this business"
    send = respx.post(PAYOUTS).mock(return_value=refused("INVALID_VALUE", message))
    assert (await run(), await run()) == (0, 0)
    assert send.call_count == 1 and len(alerts) == 1

    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider) == (PayoutStatus.REQUESTED, "manual")
    assert payout.note is not None and message in payout.note
    assert await courier_balance(db_session, parties) == COURIER_NET - AMOUNT  # still reserved
    paid = await client.post(
        f"{ADMIN_PAYOUTS_URL}/{payout_id}/mark-paid",
        json={"method": "telebirr", "reference": "TB-1"},
        headers=idem(auth_headers(parties.admin)),
    )
    assert paid.status_code == 200, paid.text


@respx.mock
@pytest.mark.parametrize(
    ("rows", "note"),
    [
        ([AWASH], "Chapa does not send to this bank."),
        (
            [
                bank_row(
                    "telebirr",
                    "telebirr",
                    supported_currencies={
                        "ETB": {"countries": {"ET": {"min_amount": 100, "max_amount": AMOUNT - 1}}}
                    },
                )
            ],
            "The amount is outside Chapa's limits for this bank.",
        ),
    ],
)
async def test_what_chapa_cannot_send_goes_to_finance(
    db_session: AsyncSession,
    payout_id: uuid.UUID,
    run: Callable[..., Any],
    rows: list[dict[str, Any]],
    note: str,
) -> None:
    mock_ready(rows=rows)
    send = respx.post(PAYOUTS)
    assert await run() == 0
    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider, payout.note) == (
        PayoutStatus.REQUESTED,
        "manual",
        note,
    )
    assert not send.called


@respx.mock
async def test_a_payout_refunded_meanwhile_waits(
    db_session: AsyncSession, parties: Parties, payout_id: uuid.UUID, run: Callable[..., Any]
) -> None:
    await take_back(db_session, ledger.courier_account(parties.courier.id), COURIER_NET)
    await db_session.commit()
    mock_ready()
    send = respx.post(PAYOUTS)
    assert await run() == 0
    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider_status) == (PayoutStatus.REQUESTED, "exceeds_balance")
    assert not send.called


# ---------------------------------------------------------------------------
# Unclear


@respx.mock
@pytest.mark.parametrize(
    "answer",
    [httpx.ReadTimeout("slow"), httpx.Response(502), refused("INVALID_VALUE", status=429)],
)
async def test_an_unclear_answer_is_never_sent_again(
    db_session: AsyncSession,
    payout_id: uuid.UUID,
    run: Callable[..., Any],
    alerts: list[str],
    answer: Exception | httpx.Response,
) -> None:
    mock_ready()
    send = respx.post(PAYOUTS).mock(side_effect=[answer])
    verify = mock_verify(payout_id, NOT_FOUND)
    now = datetime.now(UTC)
    await run(now)
    await run(now + timedelta(minutes=5))
    assert alerts == []  # it may still turn up
    await run(now + timedelta(minutes=10))
    await run(now + timedelta(minutes=15))

    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider_status) == (PayoutStatus.PROCESSING, "not_found")
    assert send.call_count == 1 and len(alerts) == 1

    verify.mock(return_value=verified(payout_id, "SUCCESS"))
    await run()
    assert (await fresh(db_session, payout_id)).status == PayoutStatus.PAID


@respx.mock
@pytest.mark.parametrize("word", ["BLOCKED", "AUTH_NEEDED", "OTP_NEEDED"])
async def test_what_waits_for_a_person_alerts_once(
    db_session: AsyncSession,
    payout_id: uuid.UUID,
    run: Callable[..., Any],
    alerts: list[str],
    word: str,
) -> None:
    mock_ready()
    respx.post(PAYOUTS).mock(return_value=CREATED)
    mock_verify(payout_id, verified(payout_id, word))
    await run()
    await run()
    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider_status) == (PayoutStatus.PROCESSING, word.lower())
    assert len(alerts) == 1


# ---------------------------------------------------------------------------
# Webhooks: ``check``


@respx.mock
@pytest.mark.parametrize("word", ["FAILED", "REVERSED"])
async def test_a_failed_or_reversed_payout_returns_the_money(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    parties: Parties,
    payout_id: uuid.UUID,
    chapa: ChapaPayoutProvider,
    run: Callable[..., Any],
    word: str,
) -> None:
    mock_ready()
    respx.post(PAYOUTS).mock(return_value=CREATED)
    verify = mock_verify(payout_id, verified(payout_id, "PENDING"))
    await run()
    verify.mock(return_value=verified(payout_id, word))
    for _ in range(2):  # Chapa may send a webhook twice
        await transfers.check(
            db_sessionmaker, chapa, transfer_reference(payout_id), datetime.now(UTC)
        )
    payout = await fresh(db_session, payout_id)
    assert (payout.status, payout.provider_status) == (PayoutStatus.FAILED, word.lower())
    assert await courier_balance(db_session, parties) == COURIER_NET


@respx.mock
@pytest.mark.parametrize(("here", "word"), [("paid", "REVERSED"), ("failed", "SUCCESS")])
async def test_a_contradiction_after_the_end_is_an_alert(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    payout_id: uuid.UUID,
    chapa: ChapaPayoutProvider,
    run: Callable[..., Any],
    alerts: list[str],
    here: str,
    word: str,
) -> None:
    mock_ready()
    respx.post(PAYOUTS).mock(return_value=CREATED)
    verify = mock_verify(payout_id, verified(payout_id, "PENDING"))
    await run()
    now = datetime.now(UTC)
    if here == "paid":
        await service.confirm_paid(db_session, payout_id, "CP_T_1", now)
    else:
        await service.fail(db_session, payout_id, "By hand", now)
    await db_session.commit()
    alerts.clear()

    verify.mock(return_value=verified(payout_id, word))
    await transfers.check(db_sessionmaker, chapa, transfer_reference(payout_id), now)
    assert (await fresh(db_session, payout_id)).status == here
    assert len(alerts) == 1 and str(payout_id) in alerts[0]


@respx.mock
async def test_an_unknown_reference_asks_nothing(
    db_sessionmaker: Sessions, chapa: ChapaPayoutProvider
) -> None:
    await transfers.check(db_sessionmaker, chapa, "PO-UNKNOWN", datetime.now(UTC))
    assert respx.calls.call_count == 0


# ---------------------------------------------------------------------------
# Finance steps in; the manual provider


@respx.mock
async def test_finance_can_take_a_waiting_payout_over(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    payout_id: uuid.UUID,
    run: Callable[..., Any],
    auth_headers: Headers,
) -> None:
    started = await client.post(
        f"{ADMIN_PAYOUTS_URL}/{payout_id}/start", headers=idem(auth_headers(parties.admin))
    )
    assert started.status_code == 200
    assert (started.json()["provider"], started.json()["provider_status"]) == ("manual", None)
    assert await run() == 0
    assert respx.calls.call_count == 0


async def test_the_manual_provider_runs_nothing(
    db_session: AsyncSession, db_sessionmaker: Sessions, redis: Redis, payout_id: uuid.UUID
) -> None:
    now = datetime.now(UTC)
    assert await transfers.run(db_sessionmaker, redis, ManualProvider(), now) == 0
    await transfers.check(db_sessionmaker, ManualProvider(), "PO-1", now)
    assert (await fresh(db_session, payout_id)).status == PayoutStatus.REQUESTED


def test_the_setting_chooses_the_provider(settings: Settings) -> None:
    chapa = settings.model_copy(
        update={"payout_provider": "chapa", "chapa_secret_key": SecretStr("CHAPA_TEST_key")}
    )
    assert build_payout_provider(chapa).name == "chapa"
    assert build_payout_provider(
        settings.model_copy(update={"payout_provider": "manual"})
    ).name == ("manual")


# ---------------------------------------------------------------------------
# The adapter


BANK = PayoutBank("awash_bank", "Awash Bank", 100, None)


def transfer(**changes: Any) -> Transfer:
    values: dict[str, Any] = {
        "reference": "PO-1",
        "amount_santim": AMOUNT,
        "method": PayoutMethod.BANK_TRANSFER,
        "holder_name": "Adama Burger House",
        "bank_name": "Awash Bank",
        "account": "1000123456789",
    }
    return Transfer(**{**values, **changes})


@respx.mock
async def test_account_numbers_are_never_logged(
    chapa: ChapaPayoutProvider, caplog: pytest.LogCaptureFixture
) -> None:
    respx.post(PAYOUTS).mock(return_value=refused("INVALID_FORMAT"))
    assert (await chapa.send(transfer(), BANK)).status == TransferStatus.FAILED
    respx.post(PAYOUTS).mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(ExternalServiceError):
        await chapa.send(transfer(), BANK)
    assert "1000123456789" not in caplog.text


@respx.mock
async def test_verify_refuses_an_answer_about_another_payout(chapa: ChapaPayoutProvider) -> None:
    url = f"{PAYOUTS}/PO-1/verify"
    route = respx.get(url).mock(
        return_value=ok({"merchant_reference": "PO-2", "status": "SUCCESS"})
    )
    with pytest.raises(ExternalServiceError):
        await chapa.verify("PO-1")
    route.mock(return_value=refused("NOT_FOUND", status=404))
    assert (await chapa.verify("PO-1")).status == TransferStatus.NOT_FOUND
    route.mock(return_value=refused("UNAUTHORIZED", status=401))
    with pytest.raises(ExternalServiceError):
        await chapa.verify("PO-1")


@respx.mock
async def test_a_balance_chapa_does_not_state_is_an_error(chapa: ChapaPayoutProvider) -> None:
    respx.get(BALANCES).mock(return_value=ok({"available_balance": {"USD": 5}}))
    with pytest.raises(ExternalServiceError):
        await chapa.available_santim()


@respx.mock
async def test_an_account_typed_before_the_list_goes_to_finance(
    db_session: AsyncSession,
    db_sessionmaker: Sessions,
    parties: Parties,
    earned: None,
    chapa: ChapaPayoutProvider,
    run: Callable[..., Any],
) -> None:
    db_session.add(
        account_row(
            PayoutPartyType.MERCHANT,
            parties.merchant.id,
            "Adama Burger House",
            method=PayoutMethod.BANK_TRANSFER,
            telebirr_phone=None,
            bank_name="CBE",
            account_number="1000123456789",
        )
    )
    await db_session.commit()
    await withdrawals.run_weekly(db_sessionmaker, chapa, datetime.now(UTC), 0)
    mock_ready()
    assert await run() == 0
    [payout] = (await db_session.scalars(select(Payout))).all()
    await db_session.refresh(payout)
    assert (payout.status, payout.provider) == (PayoutStatus.REQUESTED, "manual")
