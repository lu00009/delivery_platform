"""POST /merchants/{id}/products/import: every row or none."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import MenuSection, Product
from app.modules.catalog.schemas import MAX_IMPORT_ROWS
from app.modules.merchants.models import Merchant, MerchantCategory
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import (
    add_staff,
    catalog_url,
    error_code,
    insert_category,
    insert_merchant,
    insert_product,
    insert_section,
)

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
async def merchant(db_session: AsyncSession, owner: User) -> Merchant:
    return await insert_merchant(db_session, owner)


def url(merchant: Merchant) -> str:
    return catalog_url(merchant.id, "products/import")


def row(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {"section": "Burgers", "name": "Cheese Burger", "price_santim": 25000}
    body.update(overrides)
    return body


def headers_for(auth_headers: AuthHeaders, user: User, key: str | None = None) -> dict[str, str]:
    return {**auth_headers(user), "Idempotency-Key": key or uuid.uuid4().hex}


async def product_count(session: AsyncSession, merchant: Merchant) -> int:
    count = await session.scalar(
        select(func.count()).select_from(Product).where(Product.merchant_id == merchant.id)
    )
    return count or 0


async def test_imports_rows_and_creates_missing_sections(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    auth_headers: AuthHeaders,
) -> None:
    existing = await insert_section(db_session, merchant, "Burgers")
    await insert_category(db_session, "burgers")
    rows = [
        row(section="burgers", platform_category="burgers", stock_qty=10),
        row(section="Juice", name="Mango Juice", price_santim=8000, is_available=False),
    ]

    response = await client.post(
        url(merchant), json={"rows": rows}, headers=headers_for(auth_headers, owner)
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["created_count"] == 2
    assert [s["name"] for s in body["sections_created"]] == ["Juice"]
    products = {
        p.name: p
        for p in await db_session.scalars(select(Product).where(Product.merchant_id == merchant.id))
    }
    assert products["Cheese Burger"].section_id == existing.id
    assert products["Cheese Burger"].stock_qty == 10
    assert products["Cheese Burger"].platform_category_id is not None
    assert products["Mango Juice"].is_available is False


async def test_staff_can_import(
    client: AsyncClient,
    db_session: AsyncSession,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await add_staff(db_session, merchant, staff)

    response = await client.post(
        url(merchant), json={"rows": [row()]}, headers=headers_for(auth_headers, staff)
    )

    assert response.status_code == 201, response.text


async def test_any_bad_row_imports_nothing_and_lists_every_error(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    auth_headers: AuthHeaders,
) -> None:
    section = await insert_section(db_session, merchant, "Burgers")
    await insert_product(db_session, section, "Classic Burger")
    await insert_category(db_session, "pills", merchant_category=MerchantCategory.PHARMACY)
    rows = [
        row(name="Fine"),
        row(name="Classic burger"),  # already in the section (any case)
        row(name="Fine"),  # repeated in the file
        row(name="Other", platform_category="pills"),  # another kind of merchant
        row(name="Ghost", platform_category="no-such-category"),
    ]

    response = await client.post(
        url(merchant), json={"rows": rows}, headers=headers_for(auth_headers, owner)
    )

    assert response.status_code == 422, response.text
    assert error_code(response) == "PRODUCT_IMPORT_INVALID"
    assert response.json()["error"]["details"]["rows"] == [
        {"row": 1, "field": "name", "code": "product_exists"},
        {"row": 2, "field": "name", "code": "duplicate_in_file"},
        {"row": 3, "field": "platform_category", "code": "invalid_platform_category"},
        {"row": 4, "field": "platform_category", "code": "invalid_platform_category"},
    ]
    assert await product_count(db_session, merchant) == 1
    sections = await db_session.scalar(
        select(func.count()).select_from(MenuSection).where(MenuSection.merchant_id == merchant.id)
    )
    assert sections == 1


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [row(price_santim=0)],
        [row(name="")],
        [row(stock_qty=-1)],
        [row(unknown="x")],
        [row()] * (MAX_IMPORT_ROWS + 1),
    ],
    ids=["empty", "zero-price", "no-name", "negative-stock", "unknown-field", "too-many"],
)
async def test_validation_error(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    auth_headers: AuthHeaders,
    rows: list[dict[str, Any]],
) -> None:
    response = await client.post(
        url(merchant), json={"rows": rows}, headers=headers_for(auth_headers, owner)
    )

    assert response.status_code == 422
    assert await product_count(db_session, merchant) == 0


async def test_idempotency_key_is_required(
    client: AsyncClient, owner: User, merchant: Merchant, auth_headers: AuthHeaders
) -> None:
    response = await client.post(url(merchant), json={"rows": [row()]}, headers=auth_headers(owner))

    assert response.status_code == 422


async def test_retry_with_the_same_key_imports_once(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    auth_headers: AuthHeaders,
) -> None:
    headers = headers_for(auth_headers, owner, key="import-1")
    first = await client.post(url(merchant), json={"rows": [row()]}, headers=headers)
    second = await client.post(url(merchant), json={"rows": [row()]}, headers=headers)

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert second.json() == first.json()
    assert await product_count(db_session, merchant) == 1


async def test_unauthorised(client: AsyncClient, merchant: Merchant) -> None:
    response = await client.post(
        url(merchant), json={"rows": [row()]}, headers={"Idempotency-Key": "k"}
    )

    assert response.status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.ADMIN])
async def test_forbidden_for_other_roles(
    client: AsyncClient,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
) -> None:
    user = await user_factory(role=role)

    response = await client.post(
        url(merchant), json={"rows": [row()]}, headers=headers_for(auth_headers, user)
    )

    assert response.status_code == 403


async def test_another_merchant_is_404(
    client: AsyncClient, merchant: Merchant, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    stranger = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.post(
        url(merchant), json={"rows": [row()]}, headers=headers_for(auth_headers, stranger)
    )

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"
