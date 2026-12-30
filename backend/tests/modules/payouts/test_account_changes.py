"""Changing a payout account in use: code, 24-hour pause, SMS, name check, change log."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sms import InMemorySmsAdapter
from app.modules.audit.models import AuditLog
from app.modules.browse.router import utc_now
from app.modules.payouts import notify
from app.modules.payouts.accounts import names_match
from app.modules.payouts.models import PayoutAccount, PayoutAccountChange, PayoutPartyType
from app.modules.users.models import User, UserRole
from tests.conftest import SentTask
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.auth.helpers import code_from
from tests.modules.ledger.helpers import ADMIN_PAYOUTS_URL
from tests.modules.orders.helpers import Parties, error_code
from tests.modules.payouts.helpers import (
    COURIER_ACCOUNT_URL,
    COURIER_NAME,
    COURIER_PAYOUTS_URL,
    add_accounts,
    withdraw,
)

Headers = Callable[[User], dict[str, str]]
OTP_URL = f"{COURIER_ACCOUNT_URL}/otp"
CHANGES_URL = f"{ADMIN_PAYOUTS_URL}/account-changes"
NEW_ACCOUNT: dict[str, Any] = {
    "method": "bank_transfer",
    "account_holder_name": COURIER_NAME,
    "bank_name": "Awash Bank",
    "account_number": "0132212345678",
}


@pytest.fixture
def courier_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.courier_user)


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


@pytest.fixture
async def accounts(db_session: AsyncSession, parties: Parties) -> None:
    await add_accounts(db_session, parties)


def approve_url(party_id: object, party_type: str = "courier") -> str:
    return f"{ADMIN_PAYOUTS_URL}/accounts/{party_type}/{party_id}/approve-name"


async def change(
    client: AsyncClient, headers: dict[str, str], sms: InMemorySmsAdapter, **overrides: Any
) -> Response:
    asked = await client.post(OTP_URL, headers=headers)
    assert asked.status_code == 200, asked.text
    body = {**NEW_ACCOUNT, "otp_code": code_from(sms), **overrides}
    return await client.put(COURIER_ACCOUNT_URL, json=body, headers=headers)


@pytest.mark.usefixtures("earned", "accounts", "settled")
async def test_a_change_pauses_withdrawals_for_24_hours(
    app: FastAPI,
    client: AsyncClient,
    parties: Parties,
    courier_headers: dict[str, str],
    sms: InMemorySmsAdapter,
    sent_tasks: list[SentTask],
) -> None:
    changed = await change(client, courier_headers, sms)
    blocked = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)
    summary = await client.get(f"{COURIER_PAYOUTS_URL}/summary", headers=courier_headers)
    later = datetime.now(UTC) + timedelta(hours=24, minutes=1)
    app.dependency_overrides[utc_now] = lambda: later
    allowed = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)

    assert changed.status_code == 200, changed.text
    assert changed.json()["verified"] is True
    assert changed.json()["withdrawals_blocked_until"] is not None
    assert blocked.status_code == 409 and error_code(blocked) == "WITHDRAWALS_PAUSED"
    assert summary.json()["blocked"] == "account_changed"
    assert allowed.status_code == 201, allowed.text
    assert allowed.json()["sent_to"] == "Awash Bank *********5678"
    # The payee is told, with the number masked.
    [task] = [t for t in sent_tasks if t.name == notify.NOTIFY_TASK]
    assert task.args[0] == "payout_account_changed"
    assert task.args[2] == str(parties.courier_user.id)
    assert task.args[4] == "Awash Bank *********5678"


@pytest.mark.usefixtures("accounts")
async def test_a_change_needs_the_code_sent_to_the_phone(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    courier_headers: dict[str, str],
    sms: InMemorySmsAdapter,
) -> None:
    without = await client.put(COURIER_ACCOUNT_URL, json=NEW_ACCOUNT, headers=courier_headers)
    asked = await client.post(OTP_URL, headers=courier_headers)
    code = code_from(sms)
    wrong_code = "000000" if code != "000000" else "111111"
    wrong = await client.put(
        COURIER_ACCOUNT_URL, json={**NEW_ACCOUNT, "otp_code": wrong_code}, headers=courier_headers
    )
    right = await client.put(
        COURIER_ACCOUNT_URL, json={**NEW_ACCOUNT, "otp_code": code}, headers=courier_headers
    )
    reused = await client.put(
        COURIER_ACCOUNT_URL,
        json={**NEW_ACCOUNT, "bank_name": "Dashen Bank", "otp_code": code},
        headers=courier_headers,
    )

    assert without.status_code == 409 and error_code(without) == "PAYOUT_OTP_REQUIRED"
    assert asked.status_code == 200
    assert sms.outbox[-1].phone == parties.courier_user.phone
    # 422, not 401: the apps would refresh the session and send the code again.
    assert wrong.status_code == 422 and error_code(wrong) == "OTP_INVALID"
    assert right.status_code == 200, right.text
    assert reused.status_code == 422 and error_code(reused) == "OTP_EXPIRED"
    account = await db_session.scalar(
        select(PayoutAccount)
        .where(PayoutAccount.party_id == parties.courier.id)
        .execution_options(populate_existing=True)
    )
    assert account is not None and account.bank_name == "Awash Bank"


@pytest.mark.usefixtures("accounts")
async def test_saving_the_same_values_changes_nothing(
    client: AsyncClient, db_session: AsyncSession, courier_headers: dict[str, str]
) -> None:
    response = await client.put(
        COURIER_ACCOUNT_URL,
        json={
            "method": "telebirr",
            "account_holder_name": COURIER_NAME,
            "telebirr_phone": "0911223344",
        },
        headers=courier_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["withdrawals_blocked_until"] is None
    assert list(await db_session.scalars(select(PayoutAccountChange))) == []


async def test_a_merchant_owner_changes_with_a_code(
    client: AsyncClient,
    parties: Parties,
    accounts: None,
    auth_headers: Headers,
    sms: InMemorySmsAdapter,
) -> None:
    url = f"/api/v1/merchants/{parties.merchant.id}/payout-account"
    headers = auth_headers(parties.owner)
    asked = await client.post(f"{url}/otp", headers=headers)

    response = await client.put(
        url,
        json={
            **NEW_ACCOUNT,
            "account_holder_name": "ADAMA  Burger-House",
            "otp_code": code_from(sms),
        },
        headers=headers,
    )

    assert asked.status_code == 200
    assert response.status_code == 200, response.text
    assert response.json()["verified"] is True
    assert response.json()["expected_name"] == parties.merchant.name


async def test_otp_guards(
    client: AsyncClient,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
    sms: InMemorySmsAdapter,
) -> None:
    merchant_url = f"/api/v1/merchants/{parties.merchant.id}/payout-account/otp"
    new_courier = await user_factory(role=UserRole.COURIER)
    other_owner = await user_factory(role=UserRole.MERCHANT_OWNER)

    for url in (OTP_URL, merchant_url):
        assert (await client.post(url)).status_code == 401
        customer = await client.post(url, headers=auth_headers(parties.customer))
        assert customer.status_code == 403
    no_profile = await client.post(OTP_URL, headers=auth_headers(new_courier))
    not_theirs = await client.post(merchant_url, headers=auth_headers(other_owner))
    assert error_code(no_profile) == "COURIER_NOT_FOUND"
    assert error_code(not_theirs) == "MERCHANT_NOT_FOUND"
    assert sms.outbox == []


# ---------------------------------------------------------------------------
# Names

COURIER, MERCHANT = PayoutPartyType.COURIER, PayoutPartyType.MERCHANT


@pytest.mark.parametrize(
    ("party_type", "expected", "holder", "matches"),
    [
        (COURIER, "Abebe Kebede", "ABEBE  KEBEDE", True),
        (COURIER, "Abebe Kebede", "Abebe Kebede Bekele", True),
        (COURIER, "Abebe Kebede Bekele", "Abebe Kebede", True),
        (COURIER, "Abebe Kebede", "Kebede Abebe", False),
        (COURIER, "Abebe Kebede", "Abebe", False),
        (COURIER, "Abebe Kebede", "Abebe Bekele", False),
        (COURIER, "አበበ ከበደ", "አበበ ከበደ", True),
        (MERCHANT, "Adama Burger House", "adama burger house", True),
        (MERCHANT, "Adama Burger House", "Adama Burger House PLC", False),
        (COURIER, "Abebe Kebede", "...", False),
    ],
)
def test_names_match(
    party_type: PayoutPartyType, expected: str, holder: str, matches: bool
) -> None:
    assert names_match(party_type, expected, holder) is matches


@pytest.mark.usefixtures("earned", "settled", "accounts")
async def test_finance_accepts_another_name_until_the_next_change(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    courier_headers: dict[str, str],
    admin_headers: dict[str, str],
    sms: InMemorySmsAdapter,
) -> None:
    changed = await change(client, courier_headers, sms, account_holder_name="Meron Tadesse")
    later = datetime.now(UTC) + timedelta(hours=25)
    app.dependency_overrides[utc_now] = lambda: later
    refused = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)

    approved = await client.post(
        approve_url(parties.courier.id),
        json={"reason": "Spouse's account, letter on file"},
        headers=admin_headers,
    )
    allowed = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)

    assert changed.json()["verified"] is False
    assert error_code(refused) == "PAYOUT_ACCOUNT_UNVERIFIED"
    assert approved.status_code == 200 and approved.json()["verified"] is True
    assert allowed.status_code == 201, allowed.text
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "payout_account.approve_name")
    )
    assert audit is not None and audit.after is not None
    assert audit.after["reason"] == "Spouse's account, letter on file"
    log = (await client.get(CHANGES_URL, headers=admin_headers)).json()["items"]
    assert {entry["event"] for entry in log} == {"name_approved", "changed"}
    changed_entry = next(entry for entry in log if entry["event"] == "changed")
    assert changed_entry["before"] == f"Telebirr +2519******44, {COURIER_NAME}"
    assert changed_entry["after"] == "Awash Bank *********5678, Meron Tadesse"
    assert changed_entry["party_name"] == COURIER_NAME
    # No number in full anywhere in the log.
    assert "0132212345678" not in str(log)
    others = await client.get(
        CHANGES_URL, params={"party_id": str(parties.merchant.id)}, headers=admin_headers
    )
    assert others.json()["items"] == []


async def test_approve_name_guards(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
    admin_headers: dict[str, str],
) -> None:
    operations = await make_admin(user_factory, db_session, "operations")
    url = approve_url(parties.courier.id)
    body = {"reason": "Checked"}

    assert (await client.post(url, json=body)).status_code == 401
    as_courier = await client.post(url, json=body, headers=auth_headers(parties.courier_user))
    assert as_courier.status_code == 403
    denied = await client.post(url, json=body, headers=auth_headers(operations))
    assert error_code(denied) == "PERMISSION_DENIED"
    assert (await client.post(url, json={}, headers=admin_headers)).status_code == 422
    no_account = await client.post(url, json=body, headers=admin_headers)
    assert error_code(no_account) == "PAYOUT_ACCOUNT_NOT_FOUND"
    for party_type, code in (("courier", "COURIER_NOT_FOUND"), ("merchant", "MERCHANT_NOT_FOUND")):
        missing = await client.post(
            approve_url(uuid.uuid4(), party_type), json=body, headers=admin_headers
        )
        assert missing.status_code == 404 and error_code(missing) == code
