"""Balances, withdrawals and the weekly switch of a courier and a merchant's owner."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.browse.router import utc_now
from app.modules.complaints.models import Complaint, ComplaintCategory, ComplaintPartyRole
from app.modules.couriers.models import CourierStatus
from app.modules.ledger import service as ledger
from app.modules.ledger.models import PAYOUTS_PENDING_ACCOUNT
from app.modules.merchants.models import MerchantStaff, MerchantStaffRole
from app.modules.orders.models import Order
from app.modules.payouts.models import Payout, PayoutAccount
from app.modules.payouts.withdrawals import next_weekly_payout
from app.modules.platform_settings import repository as settings_repository
from app.modules.platform_settings.schemas import WithdrawalSettingsValues
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.ledger.helpers import balances, entries
from tests.modules.orders.helpers import Parties, error_code
from tests.modules.payouts.helpers import (
    COURIER_NET,
    COURIER_PAYOUTS_URL,
    MERCHANT_NET,
    MERCHANT_PAYOUTS_URL,
    add_accounts,
    idem,
    take_back,
    withdraw,
)

Headers = Callable[[User], dict[str, str]]


@pytest.fixture
def courier_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.courier_user)


@pytest.fixture
def owner_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.owner)


@pytest.fixture
async def accounts(db_session: AsyncSession, parties: Parties) -> None:
    await add_accounts(db_session, parties)


async def get_summary(client: AsyncClient, url: str, headers: dict[str, str]) -> dict[str, Any]:
    response = await client.get(f"{url}/summary", headers=headers)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def set_limits(
    session: AsyncSession, *, minimum: int = 10_000, per_day: int = 3, fee: int = 0
) -> None:
    row = await settings_repository.get_latest(session)
    assert row is not None
    row.min_withdrawal_santim = minimum
    row.max_withdrawals_per_day = per_day
    row.withdrawal_fee_santim = fee
    await session.flush()


# ---------------------------------------------------------------------------
# Pending and available


@pytest.mark.usefixtures("earned", "accounts")
async def test_new_earnings_are_pending_until_the_hold_is_over(
    app: FastAPI, client: AsyncClient, courier_headers: dict[str, str]
) -> None:
    fresh = await get_summary(client, COURIER_PAYOUTS_URL, courier_headers)
    refused = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)
    later = datetime.now(UTC) + timedelta(days=2, minutes=1)
    app.dependency_overrides[utc_now] = lambda: later
    settled = await get_summary(client, COURIER_PAYOUTS_URL, courier_headers)

    assert (fresh["available_santim"], fresh["pending_santim"]) == (0, COURIER_NET)
    assert fresh["settlement_hold_days"] == 2
    assert fresh["blocked"] == "below_minimum"
    # Pending money cannot be withdrawn.
    assert refused.status_code == 409
    assert error_code(refused) == "AVAILABLE_BALANCE_TOO_LOW"
    assert refused.json()["error"]["details"] == {
        "amount_santim": 10_000,
        "available_santim": 0,
        "pending_santim": COURIER_NET,
    }
    assert (settled["available_santim"], settled["pending_santim"]) == (COURIER_NET, 0)
    assert settled["blocked"] is None


@pytest.mark.usefixtures("earned", "accounts", "settled")
async def test_money_of_an_order_under_a_complaint_is_pending(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, owner_headers: dict[str, str]
) -> None:
    order_id = await db_session.scalar(
        select(Order.id).where(Order.customer_id == parties.customer.id)
    )
    db_session.add(
        Complaint(
            created_by_user_id=parties.customer.id,
            created_by_role=ComplaintPartyRole.CUSTOMER,
            order_id=order_id,
            category=ComplaintCategory.QUALITY,
            description="The food was cold.",
        )
    )
    await db_session.flush()

    body = await get_summary(client, MERCHANT_PAYOUTS_URL, owner_headers)

    assert (body["available_santim"], body["pending_santim"]) == (0, MERCHANT_NET)


@pytest.mark.usefixtures("settled")
async def test_a_debt_is_shown_as_zero(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, courier_headers: dict[str, str]
) -> None:
    await take_back(db_session, ledger.courier_account(parties.courier.id), 5_000)

    body = await get_summary(client, COURIER_PAYOUTS_URL, courier_headers)

    assert (body["available_santim"], body["pending_santim"]) == (0, 0)


async def test_summary_of_a_new_payee(client: AsyncClient, owner_headers: dict[str, str]) -> None:
    body = await get_summary(client, MERCHANT_PAYOUTS_URL, owner_headers)

    assert body["payout_account"] is None
    assert body["blocked"] == "no_account"
    assert body["min_withdrawal_santim"] == 10_000
    assert body["withdrawal_fee_santim"] == 0
    assert body["max_withdrawals_per_day"] == body["withdrawals_left_today"] == 3
    assert body["auto_weekly_payout"] is True
    assert body["next_auto_payout_at"] is not None


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        # 2026-12-28 is a Monday; 09:00 in Adama is 06:00 UTC.
        (datetime(2026, 12, 28, 5, 59, tzinfo=UTC), datetime(2026, 12, 28, 6, 0, tzinfo=UTC)),
        (datetime(2026, 12, 28, 6, 0, tzinfo=UTC), datetime(2027, 1, 4, 6, 0, tzinfo=UTC)),
        (datetime(2026, 12, 27, 22, 0, tzinfo=UTC), datetime(2026, 12, 28, 6, 0, tzinfo=UTC)),
        (datetime(2027, 1, 3, 12, 0, tzinfo=UTC), datetime(2027, 1, 4, 6, 0, tzinfo=UTC)),
    ],
)
def test_next_weekly_payout(now: datetime, expected: datetime) -> None:
    assert next_weekly_payout(now) == expected


# ---------------------------------------------------------------------------
# Withdraw


@pytest.mark.usefixtures("earned", "accounts", "settled")
async def test_courier_withdraws_and_the_amount_is_reserved(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, courier_headers: dict[str, str]
) -> None:
    response = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 15_000)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "requested" and body["kind"] == "on_demand"
    assert body["amount_santim"] == 15_000 and body["fee_santim"] == 0
    assert body["sent_to"] == "Telebirr +2519******44"
    courier = ledger.courier_account(parties.courier.id)
    assert await entries(db_session, ledger.payout_reserve_key(uuid.UUID(body["id"]))) == {
        (courier, "payout_reserve"): -15_000,
        (PAYOUTS_PENDING_ACCOUNT, "payout_reserve"): 15_000,
    }
    assert sum((await balances(db_session)).values()) == 0
    summary = await get_summary(client, COURIER_PAYOUTS_URL, courier_headers)
    assert summary["available_santim"] == COURIER_NET - 15_000
    assert summary["requested_santim"] == 15_000
    assert summary["withdrawals_left_today"] == 2
    again = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)
    assert error_code(again) == "AVAILABLE_BALANCE_TOO_LOW"


@pytest.mark.usefixtures("earned", "accounts", "settled")
async def test_owner_withdraws_for_the_merchant(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, owner_headers: dict[str, str]
) -> None:
    response = await withdraw(client, MERCHANT_PAYOUTS_URL, owner_headers, MERCHANT_NET)

    assert response.status_code == 201, response.text
    assert response.json()["sent_to"] == "Awash Bank *********6789"
    listed = await client.get(MERCHANT_PAYOUTS_URL, headers=owner_headers)
    assert [p["id"] for p in listed.json()["items"]] == [response.json()["id"]]
    payout = await db_session.get_one(Payout, uuid.UUID(response.json()["id"]))
    # Finance pays the account as it was when the money was asked for.
    assert payout.to_account == "1000123456789" and payout.created_by_admin_id is None


@pytest.mark.usefixtures("earned", "accounts", "settled")
async def test_a_double_tap_withdraws_once(
    client: AsyncClient, db_session: AsyncSession, courier_headers: dict[str, str]
) -> None:
    first = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000, key="tap")
    second = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000, key="tap")
    other = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 11_000, key="tap")

    assert first.status_code == second.status_code == 201
    assert first.json() == second.json()
    assert error_code(other) == "IDEMPOTENCY_KEY_REUSED"
    assert len(list(await db_session.scalars(select(Payout)))) == 1


@pytest.mark.usefixtures("earned", "accounts", "settled")
async def test_the_rules_from_the_settings(
    client: AsyncClient, db_session: AsyncSession, courier_headers: dict[str, str]
) -> None:
    await set_limits(db_session, minimum=2_000, per_day=2, fee=500)

    below = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 1_999)
    first = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 2_000)
    second = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 2_000)
    third = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 2_000)

    assert below.status_code == 422 and error_code(below) == "WITHDRAWAL_BELOW_MINIMUM"
    assert below.json()["error"]["details"] == {"min_withdrawal_santim": 2_000}
    assert first.status_code == second.status_code == 201
    # The fee comes out of the amount.
    assert first.json()["fee_santim"] == 500
    assert third.status_code == 409 and error_code(third) == "WITHDRAWAL_LIMIT_REACHED"
    summary = await get_summary(client, COURIER_PAYOUTS_URL, courier_headers)
    assert summary["available_santim"] == COURIER_NET - 4_000
    assert summary["blocked"] == "daily_limit"


@pytest.mark.usefixtures("earned", "settled")
async def test_withdraw_needs_a_verified_account(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, courier_headers: dict[str, str]
) -> None:
    missing = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)
    await add_accounts(db_session, parties)
    account = await db_session.scalar(
        select(PayoutAccount).where(PayoutAccount.party_id == parties.courier.id)
    )
    assert account is not None
    account.account_holder_name = "Somebody Else"
    await db_session.flush()
    other_name = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)

    assert missing.status_code == 404 and error_code(missing) == "PAYOUT_ACCOUNT_NOT_FOUND"
    assert other_name.status_code == 409
    assert error_code(other_name) == "PAYOUT_ACCOUNT_UNVERIFIED"


@pytest.mark.usefixtures("earned", "accounts", "settled")
async def test_a_suspended_courier_cannot_withdraw(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, courier_headers: dict[str, str]
) -> None:
    parties.courier.status = CourierStatus.SUSPENDED
    await db_session.flush()

    response = await withdraw(client, COURIER_PAYOUTS_URL, courier_headers, 10_000)

    assert response.status_code == 409 and error_code(response) == "PAYEE_NOT_ACTIVE"
    summary = await get_summary(client, COURIER_PAYOUTS_URL, courier_headers)
    assert summary["blocked"] == "not_active"


# ---------------------------------------------------------------------------
# The weekly payout switch


async def test_switch_the_weekly_payout_off_and_on(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, owner_headers: dict[str, str]
) -> None:
    url = f"{MERCHANT_PAYOUTS_URL}/settings"

    off = await client.patch(url, json={"auto_weekly_payout": False}, headers=owner_headers)
    on = await client.patch(url, json={"auto_weekly_payout": True}, headers=owner_headers)

    assert off.status_code == on.status_code == 200, off.text
    assert off.json()["auto_weekly_payout"] is False
    assert off.json()["next_auto_payout_at"] is None
    assert on.json()["auto_weekly_payout"] is True


async def test_courier_switches_the_weekly_payout_off(
    client: AsyncClient, courier_headers: dict[str, str]
) -> None:
    response = await client.patch(
        f"{COURIER_PAYOUTS_URL}/settings",
        json={"auto_weekly_payout": False},
        headers=courier_headers,
    )

    assert response.status_code == 200, response.text
    assert (await get_summary(client, COURIER_PAYOUTS_URL, courier_headers))[
        "auto_weekly_payout"
    ] is False


# ---------------------------------------------------------------------------
# Who may call, and what they may send

ENDPOINTS = [
    ("GET", "summary", None),
    ("PATCH", "settings", {"auto_weekly_payout": False}),
    ("POST", "withdraw", {"amount_santim": 10_000}),
]


@pytest.mark.parametrize("url", [COURIER_PAYOUTS_URL, MERCHANT_PAYOUTS_URL])
@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
async def test_unauthorised(
    client: AsyncClient, url: str, method: str, path: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, f"{url}/{path}", json=body, headers=idem({}))

    assert response.status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
async def test_forbidden_for_other_roles(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    db_session.add(
        MerchantStaff(
            merchant_id=parties.merchant.id, user_id=staff.id, role=MerchantStaffRole.STAFF
        )
    )
    await db_session.flush()

    for url, user in (
        (MERCHANT_PAYOUTS_URL, staff),
        (MERCHANT_PAYOUTS_URL, parties.courier_user),
        (COURIER_PAYOUTS_URL, parties.owner),
        (COURIER_PAYOUTS_URL, parties.customer),
    ):
        response = await client.request(
            method, f"{url}/{path}", json=body, headers=idem(auth_headers(user))
        )
        assert response.status_code == 403, url


@pytest.mark.parametrize(("method", "path", "body"), ENDPOINTS)
async def test_not_found_without_a_profile_or_for_another_merchant(
    client: AsyncClient,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    new_courier = await user_factory(role=UserRole.COURIER)
    other_owner = await user_factory(role=UserRole.MERCHANT_OWNER)

    courier = await client.request(
        method,
        f"{COURIER_PAYOUTS_URL}/{path}",
        json=body,
        headers=idem(auth_headers(new_courier)),
    )
    merchant = await client.request(
        method,
        f"{MERCHANT_PAYOUTS_URL}/{path}",
        json=body,
        params={"merchant_id": str(parties.merchant.id)},
        headers=idem(auth_headers(other_owner)),
    )

    assert courier.status_code == 404 and error_code(courier) == "COURIER_NOT_FOUND"
    assert merchant.status_code == 404 and error_code(merchant) == "MERCHANT_NOT_FOUND"


@pytest.mark.parametrize(
    "body", [{}, {"amount_santim": 0}, {"amount_santim": -1}, {"amount_santim": 1.5}]
)
async def test_withdraw_validation(
    client: AsyncClient, courier_headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.post(
        f"{COURIER_PAYOUTS_URL}/withdraw", json=body, headers=idem(courier_headers)
    )

    assert response.status_code == 422


async def test_withdraw_needs_an_idempotency_key(
    client: AsyncClient, courier_headers: dict[str, str]
) -> None:
    response = await client.post(
        f"{COURIER_PAYOUTS_URL}/withdraw", json={"amount_santim": 10_000}, headers=courier_headers
    )

    assert response.status_code == 422


async def test_settings_validation(client: AsyncClient, courier_headers: dict[str, str]) -> None:
    response = await client.patch(
        f"{COURIER_PAYOUTS_URL}/settings", json={}, headers=courier_headers
    )

    assert response.status_code == 422


def test_the_fee_must_leave_something_to_send() -> None:
    with pytest.raises(ValueError, match="withdrawal_fee_santim"):
        WithdrawalSettingsValues(
            min_withdrawal_santim=500, max_withdrawals_per_day=1, withdrawal_fee_santim=500
        )
