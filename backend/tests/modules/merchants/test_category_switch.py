"""Merchant categories switched on and off by an admin.

Browse, cart and checkout effects are tested in their own modules.
"""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.merchants.models import (
    MerchantCategory,
    MerchantCategorySetting,
    MerchantStatus,
)
from app.modules.merchants.service import CATEGORY_AUDIT_ENTITY_TYPE
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.merchants.helpers import (
    attach_document,
    create_merchant,
    error_code,
    insert_merchant,
    merchant_body,
    merchant_url,
)

AuthHeaders = Callable[[User], dict[str, str]]

PUBLIC_URL = "/api/v1/merchant-categories"
ADMIN_URL = "/api/v1/admin/merchant-categories"


def category_url(category: str) -> str:
    return f"{ADMIN_URL}/{category}"


async def switch(session: AsyncSession, category: MerchantCategory, *, on: bool) -> None:
    session.add(MerchantCategorySetting(category=category, is_active=on))
    await session.flush()


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def admin_headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
def headers(owner: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(owner)


async def audit_rows(session: AsyncSession) -> list[AuditLog]:
    result = await session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_type == CATEGORY_AUDIT_ENTITY_TYPE)
        .order_by(AuditLog.created_at, AuditLog.id)
    )
    return list(result)


# ---------------------------------------------------------------------------
# Public list


async def test_public_list_has_every_category_by_default(client: AsyncClient) -> None:
    response = await client.get(PUBLIC_URL)

    assert response.status_code == 200, response.text
    assert response.json() == {"categories": ["food", "grocery_shop", "pharmacy"]}


async def test_public_list_leaves_out_switched_off(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await switch(db_session, MerchantCategory.PHARMACY, on=False)
    await switch(db_session, MerchantCategory.FOOD, on=True)

    response = await client.get(PUBLIC_URL)

    assert response.json() == {"categories": ["food", "grocery_shop"]}


# ---------------------------------------------------------------------------
# Admin list and switch


async def test_admin_list_counts_merchants(
    client: AsyncClient, admin_headers: dict[str, str], db_session: AsyncSession, owner: User
) -> None:
    await insert_merchant(db_session, owner, status=MerchantStatus.APPROVED)
    await insert_merchant(db_session, owner, status=MerchantStatus.DRAFT)
    await insert_merchant(
        db_session, owner, status=MerchantStatus.APPROVED, category=MerchantCategory.PHARMACY
    )
    await switch(db_session, MerchantCategory.PHARMACY, on=False)

    response = await client.get(ADMIN_URL, headers=admin_headers)

    assert response.status_code == 200, response.text
    rows = {r["category"]: r for r in response.json()}
    assert {c: (r["is_active"], r["merchant_count"]) for c, r in rows.items()} == {
        "food": (True, 2),
        "grocery_shop": (True, 0),
        "pharmacy": (False, 1),
    }
    assert rows["food"]["updated_at"] is None
    assert rows["pharmacy"]["updated_at"] is not None


async def test_switch_off_and_on_is_audited(
    client: AsyncClient, admin_headers: dict[str, str], admin: User, db_session: AsyncSession
) -> None:
    off = await client.patch(
        category_url("pharmacy"), json={"is_active": False}, headers=admin_headers
    )

    assert off.status_code == 200, off.text
    assert off.json()["category"] == "pharmacy"
    assert off.json()["is_active"] is False
    assert (await client.get(PUBLIC_URL)).json()["categories"] == ["food", "grocery_shop"]

    on = await client.patch(
        category_url("pharmacy"), json={"is_active": True}, headers=admin_headers
    )

    assert on.json()["is_active"] is True
    rows = await audit_rows(db_session)
    assert [r.action for r in rows] == [
        "merchant_category.deactivate",
        "merchant_category.activate",
    ]
    assert rows[0].actor_user_id == admin.id
    assert rows[0].before == {"category": "pharmacy", "is_active": True}
    assert rows[0].after == {"category": "pharmacy", "is_active": False}
    assert rows[0].entity_id == rows[1].entity_id


async def test_switch_to_the_same_value_is_not_audited(
    client: AsyncClient, admin_headers: dict[str, str], db_session: AsyncSession
) -> None:
    for _ in range(2):
        response = await client.patch(
            category_url("food"), json={"is_active": True}, headers=admin_headers
        )
        assert response.status_code == 200, response.text

    assert await audit_rows(db_session) == []


@pytest.mark.parametrize(
    ("category", "body"),
    [
        ("restaurants", {"is_active": False}),
        ("food", {}),
        ("food", {"is_active": "maybe"}),
    ],
    ids=["unknown-category", "missing-flag", "not-a-bool"],
)
async def test_switch_validation_error(
    client: AsyncClient, admin_headers: dict[str, str], category: str, body: dict[str, Any]
) -> None:
    response = await client.patch(category_url(category), json=body, headers=admin_headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


ADMIN_ENDPOINTS = [
    ("GET", ADMIN_URL, None),
    ("PATCH", category_url("food"), {"is_active": False}),
]


@pytest.mark.parametrize(("method", "url", "body"), ADMIN_ENDPOINTS)
async def test_admin_endpoints_need_authentication(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "role",
    [UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF, UserRole.CUSTOMER, UserRole.COURIER],
)
@pytest.mark.parametrize(("method", "url", "body"), ADMIN_ENDPOINTS)
async def test_admin_endpoints_forbid_other_roles(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
    method: str,
    url: str,
    body: dict[str, Any] | None,
) -> None:
    user = await user_factory(role=role)

    response = await client.request(method, url, json=body, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_switch_needs_settings_edit(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    operations = await make_admin(user_factory, db_session, "operations")

    response = await client.patch(
        category_url("food"), json={"is_active": False}, headers=auth_headers(operations)
    )

    assert response.status_code == 403
    assert error_code(response) == "PERMISSION_DENIED"
    assert (await client.get(PUBLIC_URL)).json()["categories"] == [
        "food",
        "grocery_shop",
        "pharmacy",
    ]


# ---------------------------------------------------------------------------
# Merchant registration


async def test_create_in_switched_off_category_is_refused(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await switch(db_session, MerchantCategory.PHARMACY, on=False)

    response = await client.post(
        "/api/v1/merchants", json=merchant_body(category="pharmacy"), headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "MERCHANT_CATEGORY_DISABLED"
    assert response.json()["error"]["details"] == {"category": "pharmacy"}


async def test_change_to_switched_off_category_is_refused(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    created = await create_merchant(client, headers)
    await switch(db_session, MerchantCategory.PHARMACY, on=False)

    response = await client.patch(
        merchant_url(created["id"]), json={"category": "pharmacy"}, headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "MERCHANT_CATEGORY_DISABLED"


async def test_other_edits_are_allowed_while_switched_off(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    created = await create_merchant(client, headers)
    await switch(db_session, MerchantCategory.FOOD, on=False)

    response = await client.patch(
        merchant_url(created["id"]), json={"name": "Renamed", "category": "food"}, headers=headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["name"] == "Renamed"


async def test_submit_in_switched_off_category_is_refused(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    created = await create_merchant(client, headers)
    await attach_document(client, headers, db_session, owner, created["id"])
    await switch(db_session, MerchantCategory.FOOD, on=False)

    response = await client.post(merchant_url(created["id"], "submit"), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "MERCHANT_CATEGORY_DISABLED"
