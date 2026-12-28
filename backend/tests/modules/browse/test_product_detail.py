"""GET /products/{id}: one public product with its merchant (the web product page).

Public, like the rest of browse: no unauthorised or wrong-role cases.
"""

from datetime import UTC, datetime, time
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.browse.router import utc_now
from app.modules.catalog.models import MenuSection, Product
from app.modules.merchants.models import Merchant, MerchantStatus
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import (
    API,
    error_code,
    insert_merchant,
    insert_option_group,
    insert_product,
    insert_section,
)

WEDNESDAY_10_00 = datetime(2026, 12, 9, 7, 0, tzinfo=UTC)
ALL_DAY: dict[int, tuple[time, time] | None] = dict.fromkeys(range(7), (time(0, 0), time(23, 59)))


def url(product_id: object) -> str:
    return f"{API}/products/{product_id}"


@pytest.fixture(autouse=True)
def pinned_clock(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
async def merchant(db_session: AsyncSession, owner: User) -> Merchant:
    return await insert_merchant(db_session, owner, slug="burger-house", hours=ALL_DAY)


@pytest.fixture
async def section(db_session: AsyncSession, merchant: Merchant) -> MenuSection:
    return await insert_section(db_session, merchant)


async def test_returns_the_product_with_available_options_and_its_merchant(
    client: AsyncClient, db_session: AsyncSession, merchant: Merchant, section: MenuSection
) -> None:
    product = await insert_product(db_session, section, description="Beef, cheese, onion")
    await insert_option_group(
        db_session,
        product,
        options=(("Regular", 0, True), ("Large", 5000, True), ("XL", 9000, False)),
    )

    response = await client.get(url(product.id))

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["id"], body["name"], body["price_santim"]) == (
        str(product.id),
        "Classic Beef Burger",
        25000,
    )
    assert body["description"] == "Beef, cheese, onion"
    [group] = body["option_groups"]
    assert [o["name"] for o in group["options"]] == ["Regular", "Large"]
    assert body["merchant"] == {
        "id": str(merchant.id),
        "slug": "burger-house",
        "name": "Adama Burger House",
        "category": "food",
        "logo_url": None,
        "is_open_now": True,
    }


@pytest.mark.parametrize(
    ("image_keys", "small"),
    [
        ([], None),
        # Uploaded before small copies existed: the photo itself.
        (["product-images/old.webp", "product-images/b.webp"], "product-images/old.webp"),
        (["product-images/new_t.webp"], "product-images/new_t_small.webp"),
    ],
)
async def test_thumbnail_is_the_first_photo_small(
    client: AsyncClient,
    db_session: AsyncSession,
    section: MenuSection,
    image_keys: list[str],
    small: str | None,
) -> None:
    product = await insert_product(db_session, section, image_keys=image_keys)

    response = await client.get(url(product.id))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["image_urls"] == [f"https://storage.test/public/{key}" for key in image_keys]
    assert body["thumbnail_url"] == (small and f"https://storage.test/public/{small}")


async def test_merchant_closed_by_its_switch_is_reported(
    client: AsyncClient, db_session: AsyncSession, owner: User
) -> None:
    closed = await insert_merchant(db_session, owner, slug="closed", hours=ALL_DAY, is_open=False)
    product = await insert_product(db_session, await insert_section(db_session, closed))

    response = await client.get(url(product.id))

    assert response.status_code == 200, response.text
    assert response.json()["merchant"]["is_open_now"] is False


async def test_invalid_id_is_a_validation_error(client: AsyncClient) -> None:
    response = await client.get(url("not-a-uuid"))

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_unknown_product_is_not_found(client: AsyncClient) -> None:
    response = await client.get(url(uuid7()))

    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"


@pytest.mark.parametrize(
    "fields",
    [
        {"is_available": False},
        {"is_active": False},
        {"stock_qty": 0},
        {"requires_prescription": True},
    ],
    ids=["unavailable", "inactive", "out-of-stock", "prescription"],
)
async def test_products_the_menu_hides_are_not_found(
    client: AsyncClient, db_session: AsyncSession, section: MenuSection, fields: dict[str, Any]
) -> None:
    product: Product = await insert_product(db_session, section, **fields)

    response = await client.get(url(product.id))

    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"


async def test_product_of_a_merchant_not_approved_is_not_found(
    client: AsyncClient, db_session: AsyncSession, owner: User
) -> None:
    suspended = await insert_merchant(db_session, owner, status=MerchantStatus.SUSPENDED)
    product = await insert_product(db_session, await insert_section(db_session, suspended))

    response = await client.get(url(product.id))

    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"
