"""Admin finance: /admin/payments, /admin/refunds/{id}/mark-refunded, /admin/payouts/balances."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.ledger import service as ledger
from app.modules.orders.models import Order
from app.modules.payments import service as payments_service
from app.modules.payments.models import Payment, PaymentProviderName, PaymentStatus, Refund
from app.modules.payments.providers import FakeProvider, PaymentProvider
from app.modules.users.models import User
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.ledger.helpers import (
    ADMIN_PAYOUTS_URL,
    Prices,
    deliver,
    insert_priced_order,
    pay,
)
from tests.modules.orders.helpers import Parties, error_code

Headers = Callable[[User], dict[str, str]]
API = "/api/v1"
PAYMENTS_URL = f"{API}/admin/payments"
BALANCES_URL = f"{ADMIN_PAYOUTS_URL}/balances"
PRICES = Prices(subtotal=30_000, commission=3_000, courier_earning=4_000)
MERCHANT_NET = 27_000
MARK = {"provider_reference": "CH-RF-1", "note": "Refunded from the Chapa dashboard"}


def mark_url(refund_id: object) -> str:
    return f"{API}/admin/refunds/{refund_id}/mark-refunded"


def idem(headers: dict[str, str], key: str | None = None) -> dict[str, str]:
    return {**headers, "Idempotency-Key": key or uuid.uuid4().hex}


class _OtherProvider:
    """A provider other than the one the payment used: its refund must be done by hand."""

    name = PaymentProviderName.CHAPA


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


@pytest.fixture
async def paid(db_session: AsyncSession, parties: Parties, provider: FakeProvider) -> Payment:
    order = await insert_priced_order(
        db_session, parties.customer, parties.merchant, PRICES, courier=parties.courier
    )
    return await pay(db_session, provider, order.checkout_group_id)


@pytest.fixture
async def manual_refund(db_session: AsyncSession, paid: Payment) -> Refund:
    refund = await payments_service.request_refund(
        db_session,
        cast(PaymentProvider, _OtherProvider()),
        paid.id,
        amount_santim=paid.amount_santim,
        reason="Customer charged twice",
        now=datetime.now(UTC),
    )
    assert refund.status == "manual_required"
    return refund


# ---------------------------------------------------------------------------
# Payments list


async def test_payments_list_with_filters(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    paid: Payment,
    provider: FakeProvider,
    admin_headers: dict[str, str],
) -> None:
    failed_order = await insert_priced_order(db_session, parties.customer, parties.merchant, PRICES)
    failed = await pay(db_session, provider, failed_order.checkout_group_id, succeed=False)

    everything = await client.get(PAYMENTS_URL, headers=admin_headers)
    succeeded = await client.get(
        PAYMENTS_URL, params={"status": "succeeded"}, headers=admin_headers
    )
    by_ref = await client.get(PAYMENTS_URL, params={"q": failed.tx_ref}, headers=admin_headers)

    assert everything.status_code == 200, everything.text
    # One transaction: both share created_at, so only the set is fixed.
    assert {p["id"] for p in everything.json()["items"]} == {str(failed.id), str(paid.id)}
    [row] = succeeded.json()["items"]
    assert row["id"] == str(paid.id)
    assert row["customer_name"] == parties.customer.full_name
    assert len(row["order_short_codes"]) == 1
    assert row["refunded_santim"] == 0
    assert [p["id"] for p in by_ref.json()["items"]] == [str(failed.id)]


async def test_payments_list_finds_a_payment_by_order_code(
    client: AsyncClient,
    db_session: AsyncSession,
    paid: Payment,
    admin_headers: dict[str, str],
) -> None:
    listed = await client.get(PAYMENTS_URL, headers=admin_headers)
    code = listed.json()["items"][0]["order_short_codes"][0]

    response = await client.get(PAYMENTS_URL, params={"q": code.lower()}, headers=admin_headers)

    assert [p["id"] for p in response.json()["items"]] == [str(paid.id)]


async def test_payments_list_validation(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    bad_status = await client.get(PAYMENTS_URL, params={"status": "x"}, headers=admin_headers)
    reversed_range = await client.get(
        PAYMENTS_URL,
        params={"from_date": "2026-12-10", "to_date": "2026-12-01"},
        headers=admin_headers,
    )

    assert bad_status.status_code == 422
    assert error_code(reversed_range) == "INVALID_DATE_RANGE"


async def test_payments_list_needs_finance_view(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    support = await make_admin(user_factory, db_session, "support")

    anonymous = await client.get(PAYMENTS_URL)
    as_customer = await client.get(PAYMENTS_URL, headers=auth_headers(parties.customer))
    as_support = await client.get(PAYMENTS_URL, headers=auth_headers(support))

    assert anonymous.status_code == 401
    assert as_customer.status_code == 403
    assert error_code(as_support) == "PERMISSION_DENIED"


# ---------------------------------------------------------------------------
# Mark refunded


async def test_mark_refunded_records_the_reference_and_audits(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    paid: Payment,
    manual_refund: Refund,
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(mark_url(manual_refund.id), json=MARK, headers=idem(admin_headers))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "processed"
    assert body["provider_reference"] == "CH-RF-1"
    assert body["processed_at"] is not None
    payment = await db_session.scalar(
        select(Payment).where(Payment.id == paid.id).execution_options(populate_existing=True)
    )
    assert payment is not None and payment.status == PaymentStatus.REFUNDED
    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == manual_refund.id, AuditLog.action == "refund.mark_refunded"
        )
    )
    assert audit is not None and audit.after is not None
    assert audit.before == {
        "status": "manual_required",
        "provider_reference": None,
        "processed_at": None,
    }
    assert audit.after["note"] == MARK["note"]


async def test_mark_refunded_leaves_the_ledger_alone(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    manual_refund: Refund,
    admin_headers: dict[str, str],
) -> None:
    customer = ledger.customer_account(parties.customer.id)
    before = await ledger.balance(db_session, customer)

    await client.post(mark_url(manual_refund.id), json=MARK, headers=idem(admin_headers))

    # The refund was posted when it was requested: marking it adds nothing.
    assert await ledger.balance(db_session, customer) == before == 0


async def test_mark_refunded_twice_is_409_and_a_retry_replays(
    client: AsyncClient, manual_refund: Refund, admin_headers: dict[str, str]
) -> None:
    headers = idem(admin_headers, "same-key")
    first = await client.post(mark_url(manual_refund.id), json=MARK, headers=headers)
    retry = await client.post(mark_url(manual_refund.id), json=MARK, headers=headers)
    again = await client.post(mark_url(manual_refund.id), json=MARK, headers=idem(admin_headers))

    assert first.status_code == retry.status_code == 200
    assert retry.json() == first.json()
    assert again.status_code == 409
    assert error_code(again) == "INVALID_REFUND_STATUS"


async def test_mark_refunded_of_a_missing_refund_is_404(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    response = await client.post(mark_url(uuid.uuid4()), json=MARK, headers=idem(admin_headers))

    assert response.status_code == 404
    assert error_code(response) == "REFUND_NOT_FOUND"


@pytest.mark.parametrize(
    "body",
    [{}, {"provider_reference": "x"}, {"note": "x"}, {**MARK, "provider_reference": ""}],
    ids=["empty", "no-note", "no-reference", "blank-reference"],
)
async def test_mark_refunded_validation(
    client: AsyncClient,
    manual_refund: Refund,
    admin_headers: dict[str, str],
    body: dict[str, Any],
) -> None:
    response = await client.post(mark_url(manual_refund.id), json=body, headers=idem(admin_headers))

    assert response.status_code == 422


async def test_mark_refunded_needs_an_idempotency_key(
    client: AsyncClient, manual_refund: Refund, admin_headers: dict[str, str]
) -> None:
    response = await client.post(mark_url(manual_refund.id), json=MARK, headers=admin_headers)

    assert response.status_code == 422


async def test_mark_refunded_needs_finance_payout(
    client: AsyncClient,
    db_session: AsyncSession,
    manual_refund: Refund,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    operations = await make_admin(user_factory, db_session, "operations")

    anonymous = await client.post(mark_url(manual_refund.id), json=MARK)
    as_operations = await client.post(
        mark_url(manual_refund.id), json=MARK, headers=idem(auth_headers(operations))
    )

    assert anonymous.status_code == 401
    assert as_operations.status_code == 403
    assert error_code(as_operations) == "PERMISSION_DENIED"


# ---------------------------------------------------------------------------
# Balances


@pytest.fixture
async def earned(db_session: AsyncSession, parties: Parties, paid: Payment) -> None:
    order = await db_session.scalar(
        select(Order).where(Order.checkout_group_id == paid.checkout_group_id)
    )
    assert order is not None
    await deliver(db_session, parties.owner, parties.courier_user, order.id)


async def test_balances_show_owed_requested_and_available(
    client: AsyncClient, parties: Parties, earned: None, admin_headers: dict[str, str]
) -> None:
    created = await client.post(
        ADMIN_PAYOUTS_URL,
        json={
            "party_type": "merchant",
            "party_id": str(parties.merchant.id),
            "amount_santim": 7_000,
            "period_start": "2026-12-01",
            "period_end": "2026-12-07",
        },
        headers=idem(admin_headers),
    )
    assert created.status_code == 201, created.text

    merchants = await client.get(
        BALANCES_URL, params={"party_type": "merchant"}, headers=admin_headers
    )
    couriers = await client.get(
        BALANCES_URL, params={"party_type": "courier"}, headers=admin_headers
    )
    payouts = await client.get(ADMIN_PAYOUTS_URL, headers=admin_headers)

    assert merchants.status_code == 200, merchants.text
    [merchant] = merchants.json()["items"]
    assert merchant["party_id"] == str(parties.merchant.id)
    assert merchant["name"] == parties.merchant.name
    assert merchant["balance_santim"] == MERCHANT_NET
    assert merchant["requested_santim"] == 7_000
    assert merchant["available_santim"] == MERCHANT_NET - 7_000
    [courier] = couriers.json()["items"]
    assert courier["balance_santim"] == PRICES.courier_earning
    assert courier["available_santim"] == PRICES.courier_earning
    assert payouts.json()["items"][0]["party_name"] == parties.merchant.name


async def test_balances_leave_out_zero_parties_unless_asked(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str]
) -> None:
    default = await client.get(
        BALANCES_URL, params={"party_type": "merchant"}, headers=admin_headers
    )
    everyone = await client.get(
        BALANCES_URL,
        params={"party_type": "merchant", "nonzero_only": "false", "q": parties.merchant.name},
        headers=admin_headers,
    )

    assert default.json()["items"] == []
    assert [m["party_id"] for m in everyone.json()["items"]] == [str(parties.merchant.id)]
    assert everyone.json()["items"][0]["balance_santim"] == 0


async def test_balances_need_a_party_type(
    client: AsyncClient, admin_headers: dict[str, str]
) -> None:
    missing = await client.get(BALANCES_URL, headers=admin_headers)
    wrong = await client.get(BALANCES_URL, params={"party_type": "customer"}, headers=admin_headers)

    assert missing.status_code == wrong.status_code == 422


async def test_balances_need_finance_view(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    operations = await make_admin(user_factory, db_session, "operations")
    params = {"party_type": "merchant"}

    anonymous = await client.get(BALANCES_URL, params=params)
    as_courier = await client.get(
        BALANCES_URL, params=params, headers=auth_headers(parties.courier_user)
    )
    as_operations = await client.get(BALANCES_URL, params=params, headers=auth_headers(operations))

    assert anonymous.status_code == 401
    assert as_courier.status_code == 403
    assert error_code(as_operations) == "PERMISSION_DENIED"
