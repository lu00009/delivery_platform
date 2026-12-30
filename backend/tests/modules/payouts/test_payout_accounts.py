"""Payout accounts: /couriers/me/payout-account, /merchants/{id}/payout-account, finance views."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import CourierStatus
from app.modules.merchants.models import MerchantStaff, MerchantStaffRole, MerchantStatus
from app.modules.payouts.models import PayoutAccount, PayoutMethod, PayoutPartyType
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.ledger.helpers import ADMIN_PAYOUTS_URL
from tests.modules.orders.helpers import Parties, error_code
from tests.modules.payouts.test_courier_payouts import add_payout

Headers = Callable[[User], dict[str, str]]
COURIER_URL = "/api/v1/couriers/me/payout-account"
BALANCES_URL = f"{ADMIN_PAYOUTS_URL}/balances"

BANK: dict[str, Any] = {
    "method": "bank_transfer",
    "account_holder_name": "  Abebe Kebede ",
    "bank_name": "Commercial Bank of Ethiopia",
    "account_number": "1000123456789",
}
TELEBIRR: dict[str, Any] = {
    "method": "telebirr",
    "account_holder_name": "Abebe Kebede",
    "telebirr_phone": "0911223344",
}


@pytest.fixture(autouse=True)
async def registering(db_session: AsyncSession, parties: Parties) -> None:
    """Still registering: the account is entered and changed without a code.

    Changes after approval are in ``test_account_changes.py``.
    """
    parties.courier.status = CourierStatus.DRAFT
    parties.merchant.status = MerchantStatus.DRAFT
    await db_session.flush()


def merchant_url(merchant_id: object) -> str:
    return f"/api/v1/merchants/{merchant_id}/payout-account"


async def account_rows(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(PayoutAccount)) or 0)


# ---------------------------------------------------------------------------
# Courier


async def test_courier_has_no_account_at_first(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(COURIER_URL, headers=auth_headers(parties.courier_user))

    assert response.status_code == 404
    assert error_code(response) == "PAYOUT_ACCOUNT_NOT_FOUND"


async def test_courier_enters_a_bank_account(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    headers = auth_headers(parties.courier_user)

    saved = await client.put(COURIER_URL, json=BANK, headers=headers)
    read = await client.get(COURIER_URL, headers=headers)

    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["method"] == "bank_transfer"
    assert body["account_holder_name"] == "Abebe Kebede"
    assert body["bank_name"] == "Commercial Bank of Ethiopia"
    assert body["account_number"] == "1000123456789"
    assert body["telebirr_phone"] is None
    assert body["updated_at"]
    assert read.status_code == 200
    assert read.json() == body


async def test_switching_to_telebirr_replaces_the_bank_account(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    headers = auth_headers(parties.courier_user)
    await client.put(COURIER_URL, json=BANK, headers=headers)

    response = await client.put(COURIER_URL, json=TELEBIRR, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["method"] == "telebirr"
    assert body["telebirr_phone"] == "+251911223344"  # normalised
    assert body["bank_name"] is None
    assert body["account_number"] is None
    assert await account_rows(db_session) == 1


@pytest.mark.parametrize(
    "body",
    [
        {**BANK, "account_number": None},
        {**BANK, "bank_name": None},
        {**BANK, "account_number": "12-34-56"},
        {**BANK, "account_number": "12345"},
        {**BANK, "telebirr_phone": "0911223344"},
        {**TELEBIRR, "telebirr_phone": None},
        {**TELEBIRR, "bank_name": "Awash Bank"},
        {**BANK, "account_holder_name": " "},
        {**BANK, "method": "cash"},
        {**BANK, "iban": "x"},
    ],
)
async def test_courier_account_validation(
    client: AsyncClient, parties: Parties, auth_headers: Headers, body: dict[str, Any]
) -> None:
    response = await client.put(COURIER_URL, json=body, headers=auth_headers(parties.courier_user))

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_courier_telebirr_needs_an_ethiopian_mobile(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.put(
        COURIER_URL,
        json={**TELEBIRR, "telebirr_phone": "0111234567"},
        headers=auth_headers(parties.courier_user),
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_PHONE"


@pytest.mark.parametrize("method", ["GET", "PUT"])
async def test_courier_without_a_profile_is_404(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, method: str
) -> None:
    user = await user_factory(role=UserRole.COURIER)

    response = await client.request(
        method, COURIER_URL, json=BANK if method == "PUT" else None, headers=auth_headers(user)
    )

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


@pytest.mark.parametrize("method", ["GET", "PUT"])
async def test_courier_account_unauthorised(client: AsyncClient, method: str) -> None:
    response = await client.request(method, COURIER_URL, json=BANK)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF, UserRole.ADMIN]
)
async def test_courier_account_forbidden_for_other_roles(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.put(COURIER_URL, json=BANK, headers=auth_headers(user))

    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Merchant (owner only)


async def test_owner_enters_the_merchants_account(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    headers = auth_headers(parties.owner)
    url = merchant_url(parties.merchant.id)

    before = await client.get(url, headers=headers)
    saved = await client.put(url, json=TELEBIRR, headers=headers)
    read = await client.get(url, headers=headers)

    assert before.status_code == 404
    assert error_code(before) == "PAYOUT_ACCOUNT_NOT_FOUND"
    assert saved.status_code == 200, saved.text
    assert saved.json()["telebirr_phone"] == "+251911223344"
    assert read.json() == saved.json()


async def test_merchant_and_courier_accounts_are_separate(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    await client.put(
        merchant_url(parties.merchant.id), json=BANK, headers=auth_headers(parties.owner)
    )
    await client.put(COURIER_URL, json=TELEBIRR, headers=auth_headers(parties.courier_user))

    assert await account_rows(db_session) == 2


async def test_merchant_account_validation(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.put(
        merchant_url(parties.merchant.id),
        json={**BANK, "account_number": None},
        headers=auth_headers(parties.owner),
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize("method", ["GET", "PUT"])
async def test_another_owners_merchant_is_404(
    client: AsyncClient,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
    method: str,
) -> None:
    other = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.request(
        method,
        merchant_url(parties.merchant.id),
        json=BANK if method == "PUT" else None,
        headers=auth_headers(other),
    )

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


async def test_unknown_merchant_is_404(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(merchant_url(uuid.uuid4()), headers=auth_headers(parties.owner))

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


async def test_staff_of_the_merchant_are_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    db_session.add(
        MerchantStaff(
            merchant_id=parties.merchant.id, user_id=staff.id, role=MerchantStaffRole.STAFF
        )
    )
    await db_session.flush()

    response = await client.put(
        merchant_url(parties.merchant.id), json=BANK, headers=auth_headers(staff)
    )

    assert response.status_code == 403


async def test_merchant_account_unauthorised(client: AsyncClient, parties: Parties) -> None:
    response = await client.put(merchant_url(parties.merchant.id), json=BANK)

    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Finance sees where to send the money


async def test_balances_show_the_payout_account(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    await client.put(
        merchant_url(parties.merchant.id), json=BANK, headers=auth_headers(parties.owner)
    )
    admin = auth_headers(parties.admin)

    merchants = await client.get(
        BALANCES_URL, params={"party_type": "merchant", "nonzero_only": False}, headers=admin
    )
    couriers = await client.get(
        BALANCES_URL, params={"party_type": "courier", "nonzero_only": False}, headers=admin
    )

    assert merchants.status_code == 200, merchants.text
    [merchant] = merchants.json()["items"]
    assert merchant["payout_account"]["account_number"] == "1000123456789"
    assert merchant["payout_account"]["bank_name"] == "Commercial Bank of Ethiopia"
    [courier] = couriers.json()["items"]
    assert courier["payout_account"] is None


async def test_payouts_show_the_payout_account(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    await client.put(COURIER_URL, json=TELEBIRR, headers=auth_headers(parties.courier_user))
    courier_payout = await add_payout(
        db_session,
        parties,
        party_type=PayoutPartyType.COURIER,
        party_id=parties.courier.id,
        amount=4_000,
    )
    merchant_payout = await add_payout(
        db_session,
        parties,
        party_type=PayoutPartyType.MERCHANT,
        party_id=parties.merchant.id,
        amount=9_000,
    )
    admin = auth_headers(parties.admin)

    listed = await client.get(ADMIN_PAYOUTS_URL, headers=admin)
    one = await client.get(f"{ADMIN_PAYOUTS_URL}/{courier_payout.id}", headers=admin)

    accounts = {item["id"]: item["payout_account"] for item in listed.json()["items"]}
    assert accounts[str(courier_payout.id)]["telebirr_phone"] == "+251911223344"
    assert accounts[str(merchant_payout.id)] is None
    assert one.json()["payout_account"]["method"] == "telebirr"


# ---------------------------------------------------------------------------
# Database guarantees


@pytest.mark.parametrize(
    "fields",
    [
        {"method": PayoutMethod.TELEBIRR, "bank_name": "Awash Bank", "account_number": "123456"},
        {"method": PayoutMethod.BANK_TRANSFER, "telebirr_phone": "+251911223344"},
        {"method": PayoutMethod.BANK_TRANSFER, "bank_name": "Awash Bank"},
    ],
)
async def test_database_refuses_fields_of_the_other_method(
    db_session: AsyncSession, parties: Parties, fields: dict[str, Any]
) -> None:
    with pytest.raises(IntegrityError, match="fields_match_method"):
        async with db_session.begin_nested():
            db_session.add(
                PayoutAccount(
                    party_type=PayoutPartyType.COURIER,
                    party_id=parties.courier.id,
                    account_holder_name="Abebe Kebede",
                    **fields,
                )
            )
            await db_session.flush()


async def test_database_refuses_a_second_account_for_a_party(
    db_session: AsyncSession, parties: Parties
) -> None:
    def account() -> PayoutAccount:
        return PayoutAccount(
            party_type=PayoutPartyType.COURIER,
            party_id=parties.courier.id,
            method=PayoutMethod.TELEBIRR,
            account_holder_name="Abebe Kebede",
            telebirr_phone="+251911223344",
        )

    db_session.add(account())
    await db_session.flush()
    with pytest.raises(IntegrityError, match="uq_payout_accounts"):
        async with db_session.begin_nested():
            db_session.add(account())
            await db_session.flush()
