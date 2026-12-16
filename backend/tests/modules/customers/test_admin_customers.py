"""Customers for admins: search, detail, order history filter, suspend and reactivate."""

import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.auth.models import RefreshToken
from app.modules.orders.models import OrderStatus
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.admins.helpers import AuthHeaders, error_code, make_admin
from tests.modules.orders.helpers import advance, insert_order, insert_parties

CUSTOMERS_URL = "/api/v1/admin/customers"


def customer_url(customer_id: object, action: str = "") -> str:
    return f"{CUSTOMERS_URL}/{customer_id}" + (f"/{action}" if action else "")


@pytest.fixture
async def headers(
    user_factory: UserFactory, db_session: AsyncSession, auth_headers: AuthHeaders
) -> dict[str, str]:
    return auth_headers(await make_admin(user_factory, db_session, "support"))


# ---------------------------------------------------------------------------
# List


@pytest.mark.parametrize("q", ["0911 77 66 55", "911776655", "+251911776655", "7766", "Abebe"])
async def test_search_by_phone_or_name(
    client: AsyncClient, headers: dict[str, str], user_factory: UserFactory, q: str
) -> None:
    wanted = await user_factory(phone="+251911776655", full_name="Abebe Kebede")
    await user_factory(phone="+251922000111", full_name="Tigist Alemu")
    await user_factory(role=UserRole.COURIER, phone="+251911776600", full_name="Abebe Courier")

    response = await client.get(CUSTOMERS_URL, params={"q": q}, headers=headers)

    assert response.status_code == 200, response.text
    assert [c["id"] for c in response.json()["items"]] == [str(wanted.id)]


async def test_list_filter_sort_and_order_count(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    parties = await insert_parties(db_session)
    await insert_order(db_session, parties.customer, parties.merchant)
    await insert_order(db_session, parties.customer, parties.merchant)
    suspended = await user_factory(status=UserStatus.SUSPENDED, full_name="Zz Suspended")

    by_orders = await client.get(
        CUSTOMERS_URL, params={"sort": "-order_count", "page_size": 1}, headers=headers
    )
    only_suspended = await client.get(
        CUSTOMERS_URL, params={"status": "suspended", "q": "Zz Susp"}, headers=headers
    )

    top = by_orders.json()
    assert top["items"][0]["id"] == str(parties.customer.id)
    assert top["items"][0]["order_count"] == 2
    assert top["has_next"] is True
    assert [c["id"] for c in only_suspended.json()["items"]] == [str(suspended.id)]


@pytest.mark.parametrize("params", [{"status": "gone"}, {"sort": "phone"}, {"q": ""}, {"page": 0}])
async def test_list_validation_error(
    client: AsyncClient, headers: dict[str, str], params: dict[str, Any]
) -> None:
    response = await client.get(CUSTOMERS_URL, params=params, headers=headers)

    assert (response.status_code, error_code(response)) == (422, "VALIDATION_FAILED")


async def test_unauthorised_and_forbidden(
    client: AsyncClient,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    customer = await user_factory()
    finance = await make_admin(user_factory, db_session, "finance")
    no_role = await make_admin(user_factory, db_session, None)

    assert (await client.get(CUSTOMERS_URL)).status_code == 401
    assert (await client.get(CUSTOMERS_URL, headers=auth_headers(customer))).status_code == 403
    assert (await client.get(CUSTOMERS_URL, headers=auth_headers(no_role))).status_code == 403
    # Finance may look but not suspend.
    assert (await client.get(CUSTOMERS_URL, headers=auth_headers(finance))).status_code == 200
    suspend = await client.post(
        customer_url(customer.id, "suspend"),
        json={"reason": "fraud"},
        headers=auth_headers(finance),
    )
    assert (suspend.status_code, error_code(suspend)) == (403, "PERMISSION_DENIED")


# ---------------------------------------------------------------------------
# Detail and order history


async def test_detail_with_order_totals_and_history(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    parties = await insert_parties(db_session)
    delivered = await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )
    await advance(db_session, parties, delivered.id, OrderStatus.DELIVERED)
    pending = await insert_order(db_session, parties.customer, parties.merchant)
    other = await insert_order(db_session, parties.owner, parties.merchant)

    detail = await client.get(customer_url(parties.customer.id), headers=headers)
    history = await client.get(
        "/api/v1/admin/orders", params={"customer_id": str(parties.customer.id)}, headers=headers
    )

    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert (body["order_count"], body["delivered_count"], body["cancelled_count"]) == (2, 1, 0)
    assert body["spent_santim"] == delivered.total_santim
    assert body["last_order_at"] is not None
    assert body["phone_verified"] is True
    ids = [o["id"] for o in history.json()["items"]]
    assert set(ids) == {str(delivered.id), str(pending.id)}
    assert str(other.id) not in ids
    assert history.json()["items"][0]["merchant_name"] == "Adama Burger House"


async def test_detail_not_found(
    client: AsyncClient, headers: dict[str, str], user_factory: UserFactory
) -> None:
    courier = await user_factory(role=UserRole.COURIER)

    for customer_id in (uuid.uuid4(), courier.id):
        response = await client.get(customer_url(customer_id), headers=headers)
        assert (response.status_code, error_code(response)) == (404, "CUSTOMER_NOT_FOUND")


# ---------------------------------------------------------------------------
# Suspend and reactivate


async def test_suspend_revokes_sessions_then_reactivate(
    client: AsyncClient,
    headers: dict[str, str],
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    customer = await user_factory()
    db_session.add(
        RefreshToken(
            user_id=customer.id,
            token_hash=uuid.uuid4().hex,
            family_id=uuid.uuid4(),
            expires_at=customer.created_at.replace(year=customer.created_at.year + 1),
        )
    )
    await db_session.flush()

    suspended = await client.post(
        customer_url(customer.id, "suspend"), json={"reason": "Chargeback fraud"}, headers=headers
    )
    again = await client.post(
        customer_url(customer.id, "suspend"), json={"reason": "again"}, headers=headers
    )
    me = await client.get("/api/v1/me", headers=auth_headers(customer))
    tokens = list(
        await db_session.scalars(select(RefreshToken).where(RefreshToken.user_id == customer.id))
    )

    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["status"] == "suspended"
    assert (again.status_code, error_code(again)) == (409, "INVALID_CUSTOMER_STATUS")
    assert (me.status_code, error_code(me)) == (403, "ACCOUNT_SUSPENDED")
    assert tokens and all(t.revoked_at is not None for t in tokens)

    reactivated = await client.post(customer_url(customer.id, "reactivate"), headers=headers)

    assert reactivated.status_code == 200
    assert reactivated.json()["status"] == "active"
    rows = list(
        await db_session.scalars(
            select(AuditLog)
            .where(AuditLog.entity_type == "customer", AuditLog.entity_id == customer.id)
            .order_by(AuditLog.created_at, AuditLog.id)
        )
    )
    assert [r.action for r in rows] == ["customer.suspend", "customer.reactivate"]
    assert rows[0].after == {"status": "suspended", "reason": "Chargeback fraud"}


@pytest.mark.parametrize("body", [None, {}, {"reason": ""}, {"reason": "x" * 501}])
async def test_suspend_needs_reason(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    body: dict[str, Any] | None,
) -> None:
    customer = await user_factory()

    response = await client.post(customer_url(customer.id, "suspend"), json=body, headers=headers)

    assert (response.status_code, error_code(response)) == (422, "VALIDATION_FAILED")


async def test_reactivate_active_or_missing(
    client: AsyncClient, headers: dict[str, str], user_factory: UserFactory
) -> None:
    customer: User = await user_factory()

    active = await client.post(customer_url(customer.id, "reactivate"), headers=headers)
    missing = await client.post(customer_url(uuid.uuid4(), "reactivate"), headers=headers)

    assert (active.status_code, error_code(active)) == (409, "INVALID_CUSTOMER_STATUS")
    assert (missing.status_code, error_code(missing)) == (404, "CUSTOMER_NOT_FOUND")
