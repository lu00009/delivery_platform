"""GET /merchant/earnings and GET /courier/earnings."""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.dependencies import AdminActor
from app.modules.browse.service import LOCAL_TIMEZONE
from app.modules.payments.providers import FakeProvider
from app.modules.payouts import service as payouts_service
from app.modules.payouts.models import PayoutPartyType
from app.modules.payouts.schemas import PayoutCreateIn
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import add_staff, insert_merchant
from tests.modules.ledger.helpers import (
    COURIER_EARNINGS_URL,
    MERCHANT_EARNINGS_URL,
    Prices,
    deliver,
    insert_priced_order,
    pay,
)
from tests.modules.orders.helpers import Parties, error_code

Headers = Callable[[User], dict[str, str]]
PRICES = Prices(subtotal=30_000, commission=3_000, courier_earning=4_200)


def today() -> date:
    return datetime.now(LOCAL_TIMEZONE).date()


def window(days_back: int = 2) -> dict[str, str]:
    return {"from": (today() - timedelta(days=days_back)).isoformat(), "to": today().isoformat()}


async def deliver_two(session: AsyncSession, parties: Parties, provider: FakeProvider) -> None:
    for _ in range(2):
        order = await insert_priced_order(
            session, parties.customer, parties.merchant, PRICES, courier=parties.courier
        )
        await pay(session, provider, order.checkout_group_id)
        await deliver(session, parties.owner, parties.courier_user, order.id)


# ---------------------------------------------------------------------------
# Merchant


async def test_merchant_earnings_by_day(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    await deliver_two(db_session, parties, provider)
    await payouts_service.create_payout(
        db_session,
        AdminActor(user=parties.admin, ip=None),
        datetime.now(UTC),
        "earnings-test",
        PayoutCreateIn(
            party_type=PayoutPartyType.MERCHANT,
            party_id=parties.merchant.id,
            amount_santim=10_000,
            period_start=today(),
            period_end=today(),
        ),
    )

    response = await client.get(
        MERCHANT_EARNINGS_URL, params=window(), headers=auth_headers(parties.owner)
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["merchant_id"] == str(parties.merchant.id)
    assert [d["date"] for d in body["days"]] == [
        (today() - timedelta(days=n)).isoformat() for n in (2, 1, 0)
    ]
    assert body["days"][0]["order_count"] == 0 and body["days"][0]["net_santim"] == 0
    expected = {
        "order_count": 2,
        "gross_santim": 60_000,
        "commission_santim": 6_000,
        "refunds_santim": 0,
        "adjustments_santim": 0,
        "net_santim": 54_000,
        "payouts_santim": 0,
        "parcel_count": 0,
        "parcel_santim": 0,
        "cancellation_fee_santim": 0,
    }
    assert body["days"][2] == {"date": today().isoformat(), **expected}
    assert body["totals"] == expected
    assert body["pending_payout_santim"] == 54_000
    assert body["requested_payout_santim"] == 10_000


async def test_merchant_earnings_empty_range(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        MERCHANT_EARNINGS_URL, params=window(0), headers=auth_headers(parties.owner)
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["days"]) == 1
    assert body["totals"]["net_santim"] == 0
    assert body["pending_payout_santim"] == 0


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-12-10", "to": "2026-12-01"},
        {"from": "2025-01-01", "to": "2026-12-01"},
    ],
    ids=["reversed", "too-long"],
)
async def test_merchant_earnings_invalid_range(
    client: AsyncClient, parties: Parties, auth_headers: Headers, params: dict[str, str]
) -> None:
    response = await client.get(
        MERCHANT_EARNINGS_URL, params=params, headers=auth_headers(parties.owner)
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_DATE_RANGE"


@pytest.mark.parametrize(
    "params", [{"to": "2026-12-01"}, {"from": "yesterday", "to": "2026-12-01"}]
)
async def test_merchant_earnings_validation(
    client: AsyncClient, parties: Parties, auth_headers: Headers, params: dict[str, str]
) -> None:
    response = await client.get(
        MERCHANT_EARNINGS_URL, params=params, headers=auth_headers(parties.owner)
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_merchant_earnings_unauthorised(client: AsyncClient) -> None:
    response = await client.get(MERCHANT_EARNINGS_URL, params=window())

    assert response.status_code == 401


async def test_merchant_earnings_forbidden_for_staff_and_other_roles(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await add_staff(db_session, parties.merchant, staff)

    for user in (staff, parties.customer, parties.courier_user, parties.admin):
        response = await client.get(
            MERCHANT_EARNINGS_URL, params=window(), headers=auth_headers(user)
        )
        assert response.status_code == 403, user.role
        assert error_code(response) == "FORBIDDEN"


async def test_merchant_earnings_of_another_merchant_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    other_owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    await insert_merchant(db_session, other_owner, name="Other shop")

    response = await client.get(
        MERCHANT_EARNINGS_URL,
        params={**window(), "merchant_id": str(parties.merchant.id)},
        headers=auth_headers(other_owner),
    )

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


# ---------------------------------------------------------------------------
# Courier


async def test_courier_earnings_by_day(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    await deliver_two(db_session, parties, provider)

    response = await client.get(
        COURIER_EARNINGS_URL, params=window(1), headers=auth_headers(parties.courier_user)
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["courier_id"] == str(parties.courier.id)
    assert body["days"][1]["date"] == today().isoformat()
    assert body["totals"] == {
        "order_count": 2,
        "gross_santim": 8_400,
        "commission_santim": 0,
        "refunds_santim": 0,
        "adjustments_santim": 0,
        "net_santim": 8_400,
        "payouts_santim": 0,
        "parcel_count": 0,
        "parcel_santim": 0,
        "cancellation_fee_santim": 0,
    }
    assert body["pending_payout_santim"] == 8_400
    assert body["requested_payout_santim"] == 0


async def test_courier_earnings_validation(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        COURIER_EARNINGS_URL,
        params={"from": "2026-12-10", "to": "2026-12-01"},
        headers=auth_headers(parties.courier_user),
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_DATE_RANGE"


async def test_courier_earnings_unauthorised(client: AsyncClient) -> None:
    response = await client.get(COURIER_EARNINGS_URL, params=window())

    assert response.status_code == 401


async def test_courier_earnings_forbidden_for_other_roles(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    for user in (parties.customer, parties.owner, parties.admin):
        response = await client.get(
            COURIER_EARNINGS_URL, params=window(), headers=auth_headers(user)
        )
        assert response.status_code == 403, user.role


async def test_courier_earnings_without_profile_not_found(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    newcomer = await user_factory(role=UserRole.COURIER)

    response = await client.get(
        COURIER_EARNINGS_URL, params=window(), headers=auth_headers(newcomer)
    )

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"
