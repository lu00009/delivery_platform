"""Admin CRUD of platform categories, and the public category tree."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.catalog.models import PlatformCategory
from app.modules.merchants.models import MerchantCategory
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import (
    ADMIN_CATEGORIES_URL,
    CATEGORIES_URL,
    error_code,
    insert_category,
    insert_merchant,
    insert_product,
    insert_section,
)

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


def category_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "name_en": "Burgers",
        "name_am": "በርገር",
        "name_om": "Baargarii",
        "slug": "burgers",
        "merchant_category": "food",
    }
    body.update(overrides)
    return body


# ---------------------------------------------------------------------------
# Admin: create


async def test_create_category_is_audited(
    client: AsyncClient, headers: dict[str, str], admin: User, db_session: AsyncSession
) -> None:
    response = await client.post(ADMIN_CATEGORIES_URL, json=category_body(), headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["slug"] == "burgers"
    assert body["name_am"] == "በርገር"
    assert body["parent_id"] is None
    assert body["is_active"] is True
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.entity_id == uuid.UUID(body["id"]))
    )
    assert audit is not None
    assert audit.action == "platform_category.create"
    assert audit.actor_user_id == admin.id
    assert audit.before is None and audit.after is not None
    assert audit.after["slug"] == "burgers"


async def test_create_subcategory(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    parent = await insert_category(db_session, "fast-food")

    response = await client.post(
        ADMIN_CATEGORIES_URL, json=category_body(parent_id=str(parent.id)), headers=headers
    )

    assert response.status_code == 201
    assert response.json()["parent_id"] == str(parent.id)


@pytest.mark.parametrize(
    "overrides",
    [
        {"slug": "Burgers"},
        {"slug": "bur gers"},
        {"slug": "-burgers"},
        {"name_en": ""},
        {"merchant_category": "electronics"},
        {"sort_order": -1},
    ],
)
async def test_create_category_validation_errors(
    client: AsyncClient, headers: dict[str, str], overrides: dict[str, Any]
) -> None:
    response = await client.post(
        ADMIN_CATEGORIES_URL, json=category_body(**overrides), headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_create_category_slug_taken(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await insert_category(db_session, "burgers")

    response = await client.post(ADMIN_CATEGORIES_URL, json=category_body(), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "CATEGORY_SLUG_TAKEN"


async def test_create_category_parent_must_match_merchant_category(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    parent = await insert_category(
        db_session, "medicine", merchant_category=MerchantCategory.PHARMACY
    )

    response = await client.post(
        ADMIN_CATEGORIES_URL, json=category_body(parent_id=str(parent.id)), headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_PARENT_CATEGORY"
    assert response.json()["error"]["details"]["reason"] == "merchant_category_mismatch"


async def test_create_category_unknown_parent(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(
        ADMIN_CATEGORIES_URL, json=category_body(parent_id=str(uuid.uuid4())), headers=headers
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"]["reason"] == "not_found"


async def test_categories_admin_needs_authentication(client: AsyncClient) -> None:
    response = await client.post(ADMIN_CATEGORIES_URL, json=category_body())

    assert response.status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER])
async def test_categories_admin_forbidden_for_other_roles(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.post(
        ADMIN_CATEGORIES_URL, json=category_body(), headers=auth_headers(user)
    )

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# Admin: read, update, delete


async def test_list_categories_for_admin_includes_inactive(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await insert_category(db_session, "a-active", sort_order=1)
    await insert_category(db_session, "b-inactive", is_active=False, sort_order=2)
    await insert_category(db_session, "c-pharma", merchant_category=MerchantCategory.PHARMACY)

    response = await client.get(
        ADMIN_CATEGORIES_URL, params={"merchant_category": "food"}, headers=headers
    )

    assert response.status_code == 200
    assert [c["slug"] for c in response.json()["items"]] == ["a-active", "b-inactive"]
    assert response.json()["has_next"] is False


async def test_get_category_for_admin(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    category = await insert_category(db_session, "pizza")

    found = await client.get(f"{ADMIN_CATEGORIES_URL}/{category.id}", headers=headers)
    missing = await client.get(f"{ADMIN_CATEGORIES_URL}/{uuid.uuid4()}", headers=headers)

    assert found.status_code == 200
    assert found.json()["slug"] == "pizza"
    assert missing.status_code == 404
    assert error_code(missing) == "CATEGORY_NOT_FOUND"


async def test_update_category_is_audited(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    category = await insert_category(db_session, "pizza")

    response = await client.patch(
        f"{ADMIN_CATEGORIES_URL}/{category.id}",
        json={"name_om": "Piizaa", "is_active": False},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["name_om"] == "Piizaa"
    assert response.json()["is_active"] is False
    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == category.id, AuditLog.action == "platform_category.update"
        )
    )
    assert audit is not None and audit.before is not None and audit.after is not None
    assert (audit.before["is_active"], audit.after["is_active"]) == (True, False)


async def test_update_category_merchant_category_is_fixed(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    category = await insert_category(db_session, "pizza")

    response = await client.patch(
        f"{ADMIN_CATEGORIES_URL}/{category.id}",
        json={"merchant_category": "pharmacy"},
        headers=headers,
    )

    assert response.status_code == 422


async def test_update_category_rejects_a_cycle(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    root = await insert_category(db_session, "root")
    child = await insert_category(db_session, "child", parent=root)
    grandchild = await insert_category(db_session, "grandchild", parent=child)

    response = await client.patch(
        f"{ADMIN_CATEGORIES_URL}/{root.id}",
        json={"parent_id": str(grandchild.id)},
        headers=headers,
    )
    to_itself = await client.patch(
        f"{ADMIN_CATEGORIES_URL}/{root.id}", json={"parent_id": str(root.id)}, headers=headers
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"]["reason"] == "cycle"
    assert to_itself.status_code == 422


async def test_update_category_slug_taken(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await insert_category(db_session, "pizza")
    other = await insert_category(db_session, "burgers")

    response = await client.patch(
        f"{ADMIN_CATEGORIES_URL}/{other.id}", json={"slug": "pizza"}, headers=headers
    )
    same = await client.patch(
        f"{ADMIN_CATEGORIES_URL}/{other.id}", json={"slug": "burgers"}, headers=headers
    )

    assert response.status_code == 409
    assert same.status_code == 200


async def test_move_category_to_root(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    root = await insert_category(db_session, "root")
    child = await insert_category(db_session, "child", parent=root)

    response = await client.patch(
        f"{ADMIN_CATEGORIES_URL}/{child.id}", json={"parent_id": None}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["parent_id"] is None


async def test_delete_category(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    category = await insert_category(db_session, "pizza")

    response = await client.delete(f"{ADMIN_CATEGORIES_URL}/{category.id}", headers=headers)

    assert response.status_code == 204
    assert (
        await db_session.scalar(select(PlatformCategory).where(PlatformCategory.id == category.id))
        is None
    )
    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.action == "platform_category.delete")
    )
    assert audit is not None and audit.after is None


async def test_delete_category_in_use(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    user_factory: UserFactory,
) -> None:
    parent = await insert_category(db_session, "parent")
    await insert_category(db_session, "child", parent=parent)
    used = await insert_category(db_session, "used")
    merchant = await insert_merchant(db_session, await user_factory(role=UserRole.MERCHANT_OWNER))
    await insert_product(
        db_session, await insert_section(db_session, merchant), platform_category_id=used.id
    )

    with_children = await client.delete(f"{ADMIN_CATEGORIES_URL}/{parent.id}", headers=headers)
    with_products = await client.delete(f"{ADMIN_CATEGORIES_URL}/{used.id}", headers=headers)

    assert with_children.status_code == 409
    assert error_code(with_children) == "CATEGORY_IN_USE"
    assert with_children.json()["error"]["details"] == {"has_children": True, "has_products": False}
    assert with_products.json()["error"]["details"] == {"has_children": False, "has_products": True}


async def test_delete_unknown_category(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.delete(f"{ADMIN_CATEGORIES_URL}/{uuid.uuid4()}", headers=headers)

    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Public tree


async def test_public_category_tree(client: AsyncClient, db_session: AsyncSession) -> None:
    food = await insert_category(db_session, "fast-food", sort_order=1)
    await insert_category(db_session, "pizza", parent=food, sort_order=2)
    await insert_category(db_session, "burgers", parent=food, sort_order=1)
    await insert_category(db_session, "retired", parent=food, is_active=False)
    hidden_root = await insert_category(db_session, "hidden-root", is_active=False)
    await insert_category(db_session, "orphaned-child", parent=hidden_root)
    await insert_category(db_session, "vitamins", merchant_category=MerchantCategory.PHARMACY)

    response = await client.get(CATEGORIES_URL, params={"merchant_category": "food"})

    assert response.status_code == 200
    (root,) = response.json()["items"]
    assert root["slug"] == "fast-food"
    assert root["name_am"] == "fast-food (am)"
    assert [c["slug"] for c in root["children"]] == ["burgers", "pizza"]
    assert root["children"][0]["children"] == []


async def test_public_categories_without_filter(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await insert_category(db_session, "food-root")
    await insert_category(db_session, "pharma-root", merchant_category=MerchantCategory.PHARMACY)

    response = await client.get(CATEGORIES_URL)

    assert {c["slug"] for c in response.json()["items"]} == {"food-root", "pharma-root"}


async def test_public_categories_validation_error(client: AsyncClient) -> None:
    response = await client.get(CATEGORIES_URL, params={"merchant_category": "cars"})

    assert response.status_code == 422
