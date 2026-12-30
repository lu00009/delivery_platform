"""Processing, failed, history; provider results; weekly runs, change log and funds check."""

import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.audit.models import AuditLog
from app.modules.ledger import service as ledger
from app.modules.ledger.models import GATEWAY_ACCOUNT, PLATFORM_ACCOUNT
from app.modules.payouts import notify, repository, service, withdrawals
from app.modules.payouts.errors import InvalidPayoutStatus
from app.modules.payouts.models import (
    Payout,
    PayoutKind,
    PayoutMethod,
    PayoutPartyType,
    PayoutStatus,
)
from app.modules.payouts.providers import (
    ManualProvider,
    PayoutBank,
    Transfer,
    TransferStatus,
    transfer_reference,
)
from app.modules.users.models import User
from tests.conftest import SentTask
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.ledger.helpers import ADMIN_PAYOUTS_URL, balances, entries
from tests.modules.orders.helpers import Parties, error_code
from tests.modules.payouts.helpers import (
    COURIER_NET,
    COURIER_PAYOUTS_URL,
    add_accounts,
    idem,
    take_back,
    withdraw,
)
from tests.modules.payouts.test_courier_payouts import add_payout

Headers = Callable[[User], dict[str, str]]
AMOUNT = 15_000


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


@pytest.fixture
async def payout_id(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    earned: None,
    settled: None,
    auth_headers: Headers,
) -> uuid.UUID:
    """A courier's withdrawal of AMOUNT, requested."""
    await add_accounts(db_session, parties)
    response = await withdraw(
        client, COURIER_PAYOUTS_URL, auth_headers(parties.courier_user), AMOUNT
    )
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


async def act(
    client: AsyncClient,
    headers: dict[str, str],
    payout_id: object,
    action: str,
    body: dict[str, Any] | None = None,
) -> Response:
    return await client.post(
        f"{ADMIN_PAYOUTS_URL}/{payout_id}/{action}", json=body, headers=idem(headers)
    )


PAID = {"method": "telebirr", "reference": "TB-77"}
FAILED = {"reason": "Telebirr number is not registered"}


def told(sent_tasks: list[SentTask]) -> list[Any]:
    return [t.args[0] for t in sent_tasks if t.name == notify.NOTIFY_TASK]


async def test_requested_processing_paid(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    payout_id: uuid.UUID,
    admin_headers: dict[str, str],
    sent_tasks: list[SentTask],
) -> None:
    started = await act(client, admin_headers, payout_id, "start")
    cancelled = await act(client, admin_headers, payout_id, "cancel")
    paid = await act(client, admin_headers, payout_id, "mark-paid", PAID)
    detail = await client.get(f"{ADMIN_PAYOUTS_URL}/{payout_id}", headers=admin_headers)

    assert started.status_code == 200 and started.json()["status"] == "processing"
    assert started.json()["to_account"] == "+251911223344"
    assert cancelled.status_code == 409 and error_code(cancelled) == "INVALID_PAYOUT_STATUS"
    assert paid.status_code == 200, paid.text
    history = detail.json()["history"]
    assert [(h["from_status"], h["to_status"]) for h in history] == [
        (None, "requested"),
        ("requested", "processing"),
        ("processing", "paid"),
    ]
    assert history[1]["by"] == parties.admin.full_name
    assert told(sent_tasks) == ["payout_paid"]
    # The reservation is settled: nothing is left waiting.
    courier = ledger.courier_account(parties.courier.id)
    final = await balances(db_session)
    assert final[courier] == COURIER_NET - AMOUNT
    assert "payouts_pending" not in final
    assert sum(final.values()) == 0


@pytest.mark.parametrize("processing", [False, True])
async def test_a_failed_payout_returns_the_money(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    payout_id: uuid.UUID,
    admin_headers: dict[str, str],
    auth_headers: Headers,
    sent_tasks: list[SentTask],
    processing: bool,
) -> None:
    if processing:
        await act(client, admin_headers, payout_id, "start")

    failed = await act(client, admin_headers, payout_id, "fail", FAILED)
    again = await act(client, admin_headers, payout_id, "fail", FAILED)

    assert failed.status_code == 200, failed.text
    assert failed.json()["status"] == "failed"
    assert failed.json()["failure_reason"] == FAILED["reason"]
    assert error_code(again) == "INVALID_PAYOUT_STATUS"
    courier = auth_headers(parties.courier_user)
    summary = (await client.get(f"{COURIER_PAYOUTS_URL}/summary", headers=courier)).json()
    assert (summary["available_santim"], summary["requested_santim"]) == (COURIER_NET, 0)
    # It does not count as one of today's withdrawals.
    assert summary["withdrawals_left_today"] == 3
    assert sum((await balances(db_session)).values()) == 0
    assert told(sent_tasks) == ["payout_failed"]
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "payout.fail"))
    assert audit is not None and audit.entity_id == payout_id
    # The reason is for finance: the payee's own list does not have it.
    [mine] = (await client.get(COURIER_PAYOUTS_URL, headers=courier)).json()["items"]
    assert mine["status"] == "failed" and "failure_reason" not in mine
    assert (await withdraw(client, COURIER_PAYOUTS_URL, courier, COURIER_NET)).status_code == 201


async def test_the_fee_stays_with_the_platform(
    db_session: AsyncSession, parties: Parties, earned: None
) -> None:
    await add_accounts(db_session, parties)
    courier = ledger.courier_account(parties.courier.id)
    before = await balances(db_session)
    payout = await service.request(
        db_session,
        Payout(
            party_type=PayoutPartyType.COURIER,
            party_id=parties.courier.id,
            kind=PayoutKind.ON_DEMAND,
            amount_santim=10_000,
            fee_santim=300,
            period_start=date(2026, 12, 1),
            period_end=date(2026, 12, 1),
        ),
        await repository.get_account(db_session, PayoutPartyType.COURIER, parties.courier.id),
        actor_user_id=None,
    )
    now = datetime.now(UTC)
    await service.start(db_session, payout.id, now, actor_user_id=None)

    await service.confirm_paid(db_session, payout.id, "PROVIDER-1", now)
    await service.confirm_paid(db_session, payout.id, "PROVIDER-1", now)  # a repeated webhook

    after = await balances(db_session)
    assert after[courier] == before[courier] - 10_000
    assert after[GATEWAY_ACCOUNT] == before[GATEWAY_ACCOUNT] + 9_700
    assert after[PLATFORM_ACCOUNT] == before[PLATFORM_ACCOUNT] + 300
    assert payout.method == PayoutMethod.TELEBIRR and payout.paid_by_admin_id is None
    with pytest.raises(InvalidPayoutStatus):
        await service.fail(db_session, payout.id, "late", now)


async def test_a_payout_from_an_older_release_is_reserved_when_handled(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    earned: None,
    admin_headers: dict[str, str],
) -> None:
    old = await add_payout(
        db_session,
        parties,
        party_type=PayoutPartyType.COURIER,
        party_id=parties.courier.id,
        amount=AMOUNT,
    )
    owed, requested = await service.available_santim(
        db_session, PayoutPartyType.COURIER, parties.courier.id
    )

    paid = await act(client, admin_headers, old.id, "mark-paid", PAID)

    assert (owed, requested) == (COURIER_NET, AMOUNT)
    assert paid.status_code == 200, paid.text
    assert await entries(db_session, ledger.payout_reserve_key(old.id)) != {}
    courier = ledger.courier_account(parties.courier.id)
    assert await ledger.balance(db_session, courier) == COURIER_NET - AMOUNT


async def test_a_payout_the_party_is_no_longer_owed_is_not_sent(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    payout_id: uuid.UUID,
    admin_headers: dict[str, str],
) -> None:
    # Money taken back after the request, as a refund does.
    await take_back(db_session, ledger.courier_account(parties.courier.id), COURIER_NET)

    start = await act(client, admin_headers, payout_id, "start")
    paid = await act(client, admin_headers, payout_id, "mark-paid", PAID)
    cancelled = await act(client, admin_headers, payout_id, "cancel")

    assert error_code(start) == error_code(paid) == "PAYOUT_EXCEEDS_BALANCE"
    assert cancelled.status_code == 200


@pytest.mark.parametrize(("action", "body"), [("start", None), ("fail", FAILED)])
async def test_start_and_fail_guards(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
    admin_headers: dict[str, str],
    action: str,
    body: dict[str, Any] | None,
) -> None:
    operations = await make_admin(user_factory, db_session, "operations")
    unknown = uuid.uuid4()

    assert (await act(client, {}, unknown, action, body)).status_code == 401
    forbidden = await act(client, auth_headers(parties.courier_user), unknown, action, body)
    assert forbidden.status_code == 403
    denied = await act(client, auth_headers(operations), unknown, action, body)
    assert error_code(denied) == "PERMISSION_DENIED"
    missing = await act(client, admin_headers, unknown, action, body)
    assert missing.status_code == 404 and error_code(missing) == "PAYOUT_NOT_FOUND"
    assert (await act(client, admin_headers, "not-a-uuid", action, body)).status_code == 422


async def test_fail_needs_a_reason(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    for body in ({}, {"reason": " "}):
        response = await act(client, admin_headers, uuid.uuid4(), "fail", body)
        assert response.status_code == 422


async def test_the_manual_provider_sends_nothing() -> None:
    provider = ManualProvider()
    payout_id = uuid.uuid4()
    transfer = Transfer(
        reference=transfer_reference(payout_id),
        amount_santim=1,
        method=PayoutMethod.TELEBIRR,
        holder_name="A B",
        bank_name=None,
        account="+251911223344",
    )

    assert provider.automatic is False and provider.name == "manual"
    assert transfer.reference.startswith("PO-") and len(transfer.reference) == 20
    bank = PayoutBank("telebirr", "telebirr", 1, None, telebirr=True)
    assert (await provider.send(transfer, bank)).status == TransferStatus.QUEUED
    assert (await provider.banks(), await provider.available_santim()) == ([], 0)
    assert (await provider.verify(transfer.reference)).status == TransferStatus.QUEUED


# ---------------------------------------------------------------------------
# Queue filters, weekly runs


async def test_the_queue_by_kind_and_weekly_run(
    client: AsyncClient,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    payout_id: uuid.UUID,
    admin_headers: dict[str, str],
) -> None:
    await withdrawals.run_weekly(db_sessionmaker, ManualProvider(), datetime.now(UTC), 0)

    batches = await client.get(f"{ADMIN_PAYOUTS_URL}/batches", headers=admin_headers)
    [batch] = batches.json()["items"]
    weekly = await client.get(
        ADMIN_PAYOUTS_URL, params={"batch_id": batch["id"]}, headers=admin_headers
    )
    on_demand = await client.get(
        ADMIN_PAYOUTS_URL, params={"kind": "on_demand"}, headers=admin_headers
    )

    # The courier's 5_000 left are below the minimum: only the merchant was in the run.
    assert (batch["payout_count"], batch["open_count"], batch["failed_count"]) == (1, 1, 0)
    assert batch["total_santim"] == 54_000 and batch["finished_at"] is not None
    assert [p["kind"] for p in weekly.json()["items"]] == ["weekly"]
    assert [p["id"] for p in on_demand.json()["items"]] == [str(payout_id)]


# ---------------------------------------------------------------------------
# Funds check


async def test_funds_check_compares_the_open_payouts_with_the_bank_balance(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    payout_id: uuid.UUID,
    admin_headers: dict[str, str],
) -> None:
    url = f"{ADMIN_PAYOUTS_URL}/funds-check"

    never = (await client.get(url, headers=admin_headers)).json()
    short = await client.post(url, json={"balance_santim": 10_000}, headers=admin_headers)
    enough = await client.post(
        url, json={"balance_santim": 40_000, "note": "Statement 14:00"}, headers=admin_headers
    )

    assert never["open_count"] == 1 and never["open_santim"] == AMOUNT
    assert never["bank_balance_santim"] is None and never["shortfall_santim"] is None
    assert short.status_code == 201, short.text
    assert short.json()["shortfall_santim"] == AMOUNT - 10_000
    assert enough.json()["shortfall_santim"] == 0
    assert enough.json()["reported_by"] == parties.admin.full_name
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "platform_funds.report")
    )
    assert audit is not None
    # Paid since the report: no longer needed, no longer in the bank.
    payout = await db_session.get_one(Payout, payout_id)
    await act(client, admin_headers, payout_id, "mark-paid", PAID)
    await db_session.refresh(payout)
    assert payout.status == PayoutStatus.PAID
    after = (await client.get(url, headers=admin_headers)).json()
    assert after["open_santim"] == 0 and after["paid_since_santim"] == AMOUNT


async def test_finance_reads_guards(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
    admin_headers: dict[str, str],
) -> None:
    operations = await make_admin(user_factory, db_session, "operations")
    for path in ("batches", "account-changes", "funds-check"):
        url = f"{ADMIN_PAYOUTS_URL}/{path}"
        assert (await client.get(url)).status_code == 401
        assert (await client.get(url, headers=auth_headers(parties.owner))).status_code == 403
        denied = await client.get(url, headers=auth_headers(operations))
        assert error_code(denied) == "PERMISSION_DENIED"
        assert (await client.get(url, headers=admin_headers)).status_code == 200
    for path in ("batches", "account-changes"):
        bad_page = await client.get(
            f"{ADMIN_PAYOUTS_URL}/{path}", params={"page": 0}, headers=admin_headers
        )
        assert bad_page.status_code == 422


async def test_report_funds_guards(
    client: AsyncClient, parties: Parties, auth_headers: Headers, admin_headers: dict[str, str]
) -> None:
    url = f"{ADMIN_PAYOUTS_URL}/funds-check"
    body = {"balance_santim": 1}

    assert (await client.post(url, json=body)).status_code == 401
    as_owner = await client.post(url, json=body, headers=auth_headers(parties.owner))
    assert as_owner.status_code == 403
    negative = await client.post(url, json={"balance_santim": -1}, headers=admin_headers)
    assert negative.status_code == 422
