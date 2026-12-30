"""Admin payouts: /admin/payouts, /{id}/mark-paid, /{id}/cancel."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.ledger import service as ledger
from app.modules.ledger.models import GATEWAY_ACCOUNT, PAYOUTS_PENDING_ACCOUNT, LedgerEntry
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import User
from tests.modules.ledger.helpers import (
    ADMIN_PAYOUTS_URL,
    Prices,
    deliver,
    entries,
    insert_priced_order,
    pay,
)
from tests.modules.orders.helpers import Parties, error_code

Headers = Callable[[User], dict[str, str]]
# The merchant nets 27_000 per delivered order, the courier 4_000.
PRICES = Prices(subtotal=30_000, commission=3_000, courier_earning=4_000)
MERCHANT_NET = 27_000


def payout_url(payout_id: object, action: str = "") -> str:
    return f"{ADMIN_PAYOUTS_URL}/{payout_id}{'/' + action if action else ''}"


def idem(admin_headers: dict[str, str], key: str | None = None) -> dict[str, str]:
    return {**admin_headers, "Idempotency-Key": key or uuid.uuid4().hex}


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


@pytest.fixture
async def earned(db_session: AsyncSession, parties: Parties, provider: FakeProvider) -> None:
    """One delivered order: the merchant is owed 27_000, the courier 4_000."""
    order = await insert_priced_order(
        db_session, parties.customer, parties.merchant, PRICES, courier=parties.courier
    )
    await pay(db_session, provider, order.checkout_group_id)
    await deliver(db_session, parties.owner, parties.courier_user, order.id)


def merchant_payout(parties: Parties, amount: int, **overrides: Any) -> dict[str, Any]:
    return {
        "party_type": "merchant",
        "party_id": str(parties.merchant.id),
        "amount_santim": amount,
        "period_start": "2026-12-01",
        "period_end": "2026-12-07",
        **overrides,
    }


async def create(
    client: AsyncClient, admin_headers: dict[str, str], body: dict[str, Any]
) -> dict[str, Any]:
    response = await client.post(ADMIN_PAYOUTS_URL, json=body, headers=idem(admin_headers))
    assert response.status_code == 201, response.text
    payout: dict[str, Any] = response.json()
    return payout


MARK_PAID = {"method": "telebirr", "reference": "TB-8F2K19QX"}


# ---------------------------------------------------------------------------
# Create


@pytest.mark.usefixtures("earned")
async def test_create_payout(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, admin_headers: dict[str, str]
) -> None:
    body = await create(client, admin_headers, merchant_payout(parties, 20_000, note="Week 49"))

    assert body["status"] == "requested"
    assert body["amount_santim"] == 20_000
    assert body["created_by_admin_id"] == str(parties.admin.id)
    assert body["paid_at"] is None and body["reference"] is None
    # Requested: the amount is already out of the merchant's balance.
    assert await ledger.balance(db_session, ledger.merchant_account(parties.merchant.id)) == (
        MERCHANT_NET - 20_000
    )
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "payout.create"))
    assert audit is not None and str(audit.entity_id) == body["id"]


@pytest.mark.usefixtures("earned")
async def test_create_payout_for_a_courier(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    body = await create(
        client,
        admin_headers,
        merchant_payout(parties, 4_000, party_type="courier", party_id=str(parties.courier.id)),
    )

    assert body["party_type"] == "courier"


@pytest.mark.usefixtures("earned")
async def test_create_payout_above_balance_refused(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    response = await client.post(
        ADMIN_PAYOUTS_URL,
        json=merchant_payout(parties, MERCHANT_NET + 1),
        headers=idem(admin_headers),
    )

    assert response.status_code == 409
    assert error_code(response) == "PAYOUT_EXCEEDS_BALANCE"
    assert response.json()["error"]["details"]["available_santim"] == MERCHANT_NET


@pytest.mark.usefixtures("earned")
async def test_requested_payouts_reserve_the_balance(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    await create(client, admin_headers, merchant_payout(parties, 20_000))

    response = await client.post(
        ADMIN_PAYOUTS_URL, json=merchant_payout(parties, 7_001), headers=idem(admin_headers)
    )

    assert response.status_code == 409
    assert response.json()["error"]["details"] == {
        "amount_santim": 7_001,
        "balance_santim": MERCHANT_NET,
        "requested_santim": 20_000,
        "available_santim": 7_000,
    }
    await create(client, admin_headers, merchant_payout(parties, 7_000))


async def test_create_payout_with_no_balance_refused(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    response = await client.post(
        ADMIN_PAYOUTS_URL, json=merchant_payout(parties, 1), headers=idem(admin_headers)
    )

    assert response.status_code == 409
    assert error_code(response) == "PAYOUT_EXCEEDS_BALANCE"


@pytest.mark.usefixtures("earned")
async def test_create_payout_is_idempotent(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    headers = idem(admin_headers, "payout-retry-1")
    first = await client.post(
        ADMIN_PAYOUTS_URL, json=merchant_payout(parties, 20_000), headers=headers
    )
    again = await client.post(
        ADMIN_PAYOUTS_URL, json=merchant_payout(parties, 20_000), headers=headers
    )
    other_body = await client.post(
        ADMIN_PAYOUTS_URL, json=merchant_payout(parties, 1_000), headers=headers
    )

    assert first.status_code == 201
    assert again.status_code == 201 and again.json() == first.json()
    assert other_body.status_code == 409
    assert error_code(other_body) == "IDEMPOTENCY_KEY_REUSED"
    listed = await client.get(ADMIN_PAYOUTS_URL, headers=admin_headers)
    assert len(listed.json()["items"]) == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount_santim": 0},
        {"amount_santim": -5},
        {"period_start": "2026-12-08", "period_end": "2026-12-01"},
        {"party_type": "customer"},
        {"unexpected": True},
    ],
    ids=["zero", "negative", "period-reversed", "bad-party", "extra-field"],
)
async def test_create_payout_validation(
    client: AsyncClient,
    parties: Parties,
    admin_headers: dict[str, str],
    overrides: dict[str, Any],
) -> None:
    response = await client.post(
        ADMIN_PAYOUTS_URL,
        json=merchant_payout(parties, 1_000, **overrides),
        headers=idem(admin_headers),
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_create_payout_needs_idempotency_key(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    response = await client.post(
        ADMIN_PAYOUTS_URL, json=merchant_payout(parties, 1_000), headers=admin_headers
    )

    assert response.status_code == 422


async def test_create_payout_unknown_party(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    for party_type, code in (("merchant", "MERCHANT_NOT_FOUND"), ("courier", "COURIER_NOT_FOUND")):
        response = await client.post(
            ADMIN_PAYOUTS_URL,
            json=merchant_payout(parties, 1_000, party_type=party_type, party_id=str(uuid.uuid4())),
            headers=idem(admin_headers),
        )
        assert response.status_code == 404
        assert error_code(response) == code


async def test_payouts_unauthorised(client: AsyncClient, parties: Parties) -> None:
    for method, url in (
        ("POST", ADMIN_PAYOUTS_URL),
        ("GET", ADMIN_PAYOUTS_URL),
        ("POST", payout_url(uuid.uuid4(), "mark-paid")),
        ("POST", payout_url(uuid.uuid4(), "cancel")),
    ):
        response = await client.request(method, url, json=MARK_PAID)
        assert response.status_code == 401, url


async def test_payouts_forbidden_for_non_admins(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    for user in (parties.customer, parties.owner, parties.courier_user):
        headers = {**auth_headers(user), "Idempotency-Key": "k"}
        created = await client.post(
            ADMIN_PAYOUTS_URL, json=merchant_payout(parties, 1_000), headers=headers
        )
        paid = await client.post(
            payout_url(uuid.uuid4(), "mark-paid"), json=MARK_PAID, headers=headers
        )
        listed = await client.get(ADMIN_PAYOUTS_URL, headers=headers)
        assert (created.status_code, paid.status_code, listed.status_code) == (403, 403, 403)


# ---------------------------------------------------------------------------
# Mark paid and cancel


@pytest.mark.usefixtures("earned")
async def test_mark_paid_writes_the_ledger(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, admin_headers: dict[str, str]
) -> None:
    payout = await create(client, admin_headers, merchant_payout(parties, 20_000))

    response = await client.post(
        payout_url(payout["id"], "mark-paid"), json=MARK_PAID, headers=idem(admin_headers)
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "paid"
    assert body["method"] == "telebirr" and body["reference"] == "TB-8F2K19QX"
    assert body["paid_by_admin_id"] == str(parties.admin.id) and body["paid_at"] is not None
    merchant = ledger.merchant_account(parties.merchant.id)
    assert await entries(db_session, ledger.payout_key(uuid.UUID(payout["id"]))) == {
        # The reservation is undone and the payout takes its place.
        (merchant, "payout_reserve"): 20_000,
        (PAYOUTS_PENDING_ACCOUNT, "payout_reserve"): -20_000,
        (merchant, "payout"): -20_000,
        (GATEWAY_ACCOUNT, "payout"): 20_000,
    }
    rows = await db_session.scalars(
        select(LedgerEntry.payout_id).where(LedgerEntry.event_key.like("payout:%"))
    )
    assert set(rows) == {uuid.UUID(payout["id"])}
    assert await ledger.balance(db_session, merchant) == MERCHANT_NET - 20_000
    # What is left can still be paid out, and no more.
    over = await client.post(
        ADMIN_PAYOUTS_URL,
        json=merchant_payout(parties, MERCHANT_NET - 20_000 + 1),
        headers=idem(admin_headers),
    )
    assert over.status_code == 409


@pytest.mark.usefixtures("earned")
async def test_mark_paid_twice_refused(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, admin_headers: dict[str, str]
) -> None:
    payout = await create(client, admin_headers, merchant_payout(parties, 20_000))
    await client.post(
        payout_url(payout["id"], "mark-paid"), json=MARK_PAID, headers=idem(admin_headers)
    )

    again = await client.post(
        payout_url(payout["id"], "mark-paid"), json=MARK_PAID, headers=idem(admin_headers)
    )

    assert again.status_code == 409
    assert error_code(again) == "INVALID_PAYOUT_STATUS"
    assert (
        await ledger.balance(db_session, ledger.merchant_account(parties.merchant.id))
        == MERCHANT_NET - 20_000
    )


@pytest.mark.parametrize(
    "body",
    [
        {"method": "telebirr"},
        {"method": "cash", "reference": "X"},
        {"method": "telebirr", "reference": " "},
    ],
    ids=["no-reference", "cash", "blank-reference"],
)
async def test_mark_paid_validation(
    client: AsyncClient, admin_headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.post(
        payout_url(uuid.uuid4(), "mark-paid"), json=body, headers=idem(admin_headers)
    )

    assert response.status_code == 422


async def test_mark_paid_unknown_payout(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    response = await client.post(
        payout_url(uuid.uuid4(), "mark-paid"), json=MARK_PAID, headers=idem(admin_headers)
    )

    assert response.status_code == 404
    assert error_code(response) == "PAYOUT_NOT_FOUND"


@pytest.mark.usefixtures("earned")
async def test_cancel_releases_the_reservation(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, admin_headers: dict[str, str]
) -> None:
    payout = await create(client, admin_headers, merchant_payout(parties, MERCHANT_NET))

    response = await client.post(payout_url(payout["id"], "cancel"), headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert await entries(db_session, ledger.payout_key(uuid.UUID(payout["id"]))) == {}
    await create(client, admin_headers, merchant_payout(parties, MERCHANT_NET))
    paid_again = await client.post(
        payout_url(payout["id"], "mark-paid"), json=MARK_PAID, headers=idem(admin_headers)
    )
    assert paid_again.status_code == 409


async def test_cancel_unknown_payout(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    response = await client.post(payout_url(uuid.uuid4(), "cancel"), headers=admin_headers)

    assert response.status_code == 404


@pytest.mark.usefixtures("earned")
async def test_list_and_get_payouts(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    first = await create(client, admin_headers, merchant_payout(parties, 1_000))
    second = await create(client, admin_headers, merchant_payout(parties, 2_000))
    await client.post(
        payout_url(first["id"], "mark-paid"), json=MARK_PAID, headers=idem(admin_headers)
    )

    everything = await client.get(ADMIN_PAYOUTS_URL, headers=admin_headers)
    requested = await client.get(
        ADMIN_PAYOUTS_URL, params={"status": "requested"}, headers=admin_headers
    )
    one = await client.get(payout_url(first["id"]), headers=admin_headers)
    missing = await client.get(payout_url(uuid.uuid4()), headers=admin_headers)

    assert [p["id"] for p in everything.json()["items"]] == [second["id"], first["id"]]
    assert [p["id"] for p in requested.json()["items"]] == [second["id"]]
    assert one.json()["status"] == "paid"
    assert missing.status_code == 404


@pytest.mark.usefixtures("earned")
async def test_mark_paid_retry_with_the_same_key_replays(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, admin_headers: dict[str, str]
) -> None:
    payout = await create(client, admin_headers, merchant_payout(parties, 20_000))
    headers = idem(admin_headers, "mark-paid-retry")

    first = await client.post(
        payout_url(payout["id"], "mark-paid"), json=MARK_PAID, headers=headers
    )
    retry = await client.post(
        payout_url(payout["id"], "mark-paid"), json=MARK_PAID, headers=headers
    )

    assert first.status_code == 200
    assert retry.status_code == 200 and retry.json() == first.json()
    assert (
        await ledger.balance(db_session, ledger.merchant_account(parties.merchant.id))
        == MERCHANT_NET - 20_000
    )


async def test_mark_paid_needs_idempotency_key(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    response = await client.post(
        payout_url(uuid.uuid4(), "mark-paid"), json=MARK_PAID, headers=admin_headers
    )

    assert response.status_code == 422
