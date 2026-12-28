"""Merchant endpoints: sections, products, availability, option groups and options."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models import Product, ProductOption, ProductOptionGroup
from app.modules.merchants.models import Merchant, MerchantCategory
from app.modules.uploads.models import UploadPurpose, UploadStatus
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import (
    add_staff,
    catalog_url,
    error_code,
    insert_category,
    insert_merchant,
    insert_option_group,
    insert_product,
    insert_section,
)
from tests.modules.merchants.helpers import confirmed_upload

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
async def merchant(db_session: AsyncSession, owner: User) -> Merchant:
    return await insert_merchant(db_session, owner)


@pytest.fixture
def headers(owner: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(owner)


@pytest.fixture
async def other_owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
async def other_merchant(db_session: AsyncSession, other_owner: User) -> Merchant:
    return await insert_merchant(db_session, other_owner, name="Other Place")


@pytest.fixture
def other_headers(other_owner: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(other_owner)


@pytest.fixture
async def customer_headers(user_factory: UserFactory, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(await user_factory(role=UserRole.CUSTOMER))


def product_body(section_id: object, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "section_id": str(section_id),
        "name": "Classic Beef Burger",
        "description": "Beef, lettuce, tomato",
        "price_santim": 28000,
    }
    body.update(overrides)
    return body


# ---------------------------------------------------------------------------
# Sections


async def test_create_and_list_sections(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant
) -> None:
    for name, order in (("Drinks", 2), ("Breakfast", 1)):
        response = await client.post(
            catalog_url(merchant.id, "sections"),
            json={"name": f"  {name} ", "sort_order": order},
            headers=headers,
        )
        assert response.status_code == 201, response.text
        assert response.json()["name"] == name

    response = await client.get(catalog_url(merchant.id, "sections"), headers=headers)

    assert response.status_code == 200
    assert [s["name"] for s in response.json()["items"]] == ["Breakfast", "Drinks"]


async def test_create_section_validation_error(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant
) -> None:
    response = await client.post(
        catalog_url(merchant.id, "sections"), json={"name": "  "}, headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_sections_need_authentication(client: AsyncClient, merchant: Merchant) -> None:
    response = await client.get(catalog_url(merchant.id, "sections"))

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


async def test_sections_forbidden_for_customers(
    client: AsyncClient, customer_headers: dict[str, str], merchant: Merchant
) -> None:
    response = await client.post(
        catalog_url(merchant.id, "sections"), json={"name": "X"}, headers=customer_headers
    )

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_sections_of_another_merchant_are_not_found(
    client: AsyncClient, other_headers: dict[str, str], merchant: Merchant
) -> None:
    response = await client.post(
        catalog_url(merchant.id, "sections"), json={"name": "Mine now"}, headers=other_headers
    )

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


async def test_update_section(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    section = await insert_section(db_session, merchant)

    response = await client.patch(
        catalog_url(merchant.id, f"sections/{section.id}"),
        json={"name": "Lunch"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Lunch"
    assert response.json()["sort_order"] == 0


async def test_update_section_rejects_null_name(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    section = await insert_section(db_session, merchant)

    response = await client.patch(
        catalog_url(merchant.id, f"sections/{section.id}"), json={"name": None}, headers=headers
    )

    assert response.status_code == 422


async def test_delete_empty_section(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    section = await insert_section(db_session, merchant)

    response = await client.delete(
        catalog_url(merchant.id, f"sections/{section.id}"), headers=headers
    )

    assert response.status_code == 204
    listed = await client.get(catalog_url(merchant.id, "sections"), headers=headers)
    assert listed.json()["items"] == []


async def test_delete_section_with_products_conflicts(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    section = await insert_section(db_session, merchant)
    await insert_product(db_session, section)

    response = await client.delete(
        catalog_url(merchant.id, f"sections/{section.id}"), headers=headers
    )

    assert response.status_code == 409
    assert error_code(response) == "SECTION_NOT_EMPTY"


async def test_unknown_section_is_not_found(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant
) -> None:
    response = await client.patch(
        catalog_url(merchant.id, f"sections/{uuid.uuid4()}"), json={"name": "X"}, headers=headers
    )

    assert response.status_code == 404
    assert error_code(response) == "SECTION_NOT_FOUND"


# ---------------------------------------------------------------------------
# Products


async def test_create_product(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    owner: User,
    db_session: AsyncSession,
) -> None:
    section = await insert_section(db_session, merchant)
    category = await insert_category(db_session, "burgers")
    image = await confirmed_upload(db_session, owner, purpose=UploadPurpose.PRODUCT_IMAGE)

    response = await client.post(
        catalog_url(merchant.id, "products"),
        json=product_body(
            section.id, platform_category_id=str(category.id), image_keys=[image], stock_qty=5
        ),
        headers=headers,
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["merchant_id"] == str(merchant.id)
    assert body["section_id"] == str(section.id)
    assert body["platform_category_id"] == str(category.id)
    assert body["price_santim"] == 28000
    assert body["image_keys"] == [image]
    assert body["image_urls"][0].endswith(image)
    assert body["thumbnail_url"] == body["image_urls"][0]
    assert body["stock_qty"] == 5
    assert body["is_available"] is True and body["is_active"] is True
    assert body["requires_prescription"] is False
    assert body["option_groups"] == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"price_santim": 0},
        {"price_santim": -100},
        {"price_santim": 12.5},
        {"name": ""},
        {"stock_qty": -1},
        {"image_keys": ["a/b.png", "a/b.png"]},
        {"unknown": True},
    ],
)
async def test_create_product_validation_errors(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    db_session: AsyncSession,
    overrides: dict[str, Any],
) -> None:
    section = await insert_section(db_session, merchant)

    response = await client.post(
        catalog_url(merchant.id, "products"),
        json=product_body(section.id, **overrides),
        headers=headers,
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_create_product_needs_authentication(
    client: AsyncClient, merchant: Merchant, db_session: AsyncSession
) -> None:
    section = await insert_section(db_session, merchant)

    response = await client.post(
        catalog_url(merchant.id, "products"), json=product_body(section.id)
    )

    assert response.status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.ADMIN])
async def test_create_product_forbidden_for_other_roles(
    client: AsyncClient,
    merchant: Merchant,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
) -> None:
    section = await insert_section(db_session, merchant)
    user = await user_factory(role=role)

    response = await client.post(
        catalog_url(merchant.id, "products"),
        json=product_body(section.id),
        headers=auth_headers(user),
    )

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_create_product_in_another_merchants_section_is_not_found(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    other_merchant: Merchant,
    db_session: AsyncSession,
) -> None:
    foreign_section = await insert_section(db_session, other_merchant)

    response = await client.post(
        catalog_url(merchant.id, "products"),
        json=product_body(foreign_section.id),
        headers=headers,
    )

    assert response.status_code == 404
    assert error_code(response) == "SECTION_NOT_FOUND"


@pytest.mark.parametrize("problem", ["unknown", "inactive", "other_merchant_category"])
async def test_create_product_with_invalid_platform_category(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    db_session: AsyncSession,
    problem: str,
) -> None:
    section = await insert_section(db_session, merchant)
    if problem == "unknown":
        category_id = uuid.uuid4()
    elif problem == "inactive":
        category_id = (await insert_category(db_session, "old", is_active=False)).id
    else:
        category_id = (
            await insert_category(
                db_session, "vitamins", merchant_category=MerchantCategory.PHARMACY
            )
        ).id

    response = await client.post(
        catalog_url(merchant.id, "products"),
        json=product_body(section.id, platform_category_id=str(category_id)),
        headers=headers,
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_PLATFORM_CATEGORY"


@pytest.mark.parametrize(
    ("purpose", "status", "code"),
    [
        (UploadPurpose.PRODUCT_IMAGE, UploadStatus.PENDING, "UPLOAD_NOT_CONFIRMED"),
        (UploadPurpose.MERCHANT_LOGO, UploadStatus.CONFIRMED, "UPLOAD_PURPOSE_MISMATCH"),
    ],
)
async def test_create_product_rejects_bad_images(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    owner: User,
    db_session: AsyncSession,
    purpose: UploadPurpose,
    status: UploadStatus,
    code: str,
) -> None:
    section = await insert_section(db_session, merchant)
    key = await confirmed_upload(db_session, owner, purpose=purpose, status=status)

    response = await client.post(
        catalog_url(merchant.id, "products"),
        json=product_body(section.id, image_keys=[key]),
        headers=headers,
    )

    assert response.json()["error"]["code"] == code


async def test_staff_member_can_manage_products(
    client: AsyncClient,
    merchant: Merchant,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await add_staff(db_session, merchant, staff)
    section = await insert_section(db_session, merchant)

    response = await client.post(
        catalog_url(merchant.id, "products"),
        json=product_body(section.id),
        headers=auth_headers(staff),
    )

    assert response.status_code == 201


async def test_staff_member_of_another_merchant_is_refused(
    client: AsyncClient,
    merchant: Merchant,
    other_merchant: Merchant,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await add_staff(db_session, other_merchant, staff)
    section = await insert_section(db_session, merchant)

    response = await client.post(
        catalog_url(merchant.id, "products"),
        json=product_body(section.id),
        headers=auth_headers(staff),
    )

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


async def test_list_products_paginates(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    section = await insert_section(db_session, merchant)
    for i in range(3):
        await insert_product(db_session, section, name=f"Item {i}", sort_order=i)
    await insert_product(db_session, section, name="Hidden", is_active=False, sort_order=9)

    first = await client.get(
        catalog_url(merchant.id, "catalog/products"), params={"page_size": 3}, headers=headers
    )
    second = await client.get(
        catalog_url(merchant.id, "catalog/products"),
        params={"page_size": 3, "page": 2},
        headers=headers,
    )

    assert first.status_code == 200
    assert [p["name"] for p in first.json()["items"]] == ["Item 0", "Item 1", "Item 2"]
    assert first.json()["has_next"] is True
    # Inactive products are still listed for the merchant.
    assert [p["name"] for p in second.json()["items"]] == ["Hidden"]
    assert second.json()["has_next"] is False


async def test_list_products_page_size_is_capped(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant
) -> None:
    response = await client.get(
        catalog_url(merchant.id, "catalog/products"), params={"page_size": 51}, headers=headers
    )

    assert response.status_code == 422


async def test_get_product_with_option_groups(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))
    await insert_option_group(db_session, product)

    response = await client.get(catalog_url(merchant.id, f"products/{product.id}"), headers=headers)

    assert response.status_code == 200
    (group,) = response.json()["option_groups"]
    assert group["name"] == "Size" and group["required"] is True
    assert [o["name"] for o in group["options"]] == ["Regular", "Large"]


async def test_update_product(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    section = await insert_section(db_session, merchant)
    product = await insert_product(db_session, section, description="Old")
    drinks = await insert_section(db_session, merchant, "Drinks")

    response = await client.patch(
        catalog_url(merchant.id, f"products/{product.id}"),
        json={"price_santim": 30000, "description": None, "section_id": str(drinks.id)},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["price_santim"] == 30000
    assert body["description"] is None
    assert body["section_id"] == str(drinks.id)
    assert body["name"] == "Classic Beef Burger"


async def test_update_product_rejects_null_price(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))

    response = await client.patch(
        catalog_url(merchant.id, f"products/{product.id}"),
        json={"price_santim": None},
        headers=headers,
    )

    assert response.status_code == 422


async def test_update_product_keeps_existing_images_without_reconfirming(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    db_session: AsyncSession,
    user_factory: UserFactory,
) -> None:
    # An image uploaded by someone else (e.g. staff) can stay on the product.
    other = await user_factory(role=UserRole.MERCHANT_STAFF)
    old_key = await confirmed_upload(db_session, other, purpose=UploadPurpose.PRODUCT_IMAGE)
    product = await insert_product(
        db_session, await insert_section(db_session, merchant), image_keys=[old_key]
    )

    response = await client.patch(
        catalog_url(merchant.id, f"products/{product.id}"),
        json={"image_keys": [old_key], "name": "Renamed"},
        headers=headers,
    )

    assert response.status_code == 200, response.text


async def test_delete_product_removes_its_options(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))
    group = await insert_option_group(db_session, product)

    response = await client.delete(
        catalog_url(merchant.id, f"products/{product.id}"), headers=headers
    )

    assert response.status_code == 204
    assert await db_session.get(Product, product.id, populate_existing=True) is None
    remaining = await db_session.scalars(
        select(ProductOption).where(ProductOption.group_id == group.id)
    )
    assert remaining.all() == []


async def test_unknown_product_is_not_found(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant
) -> None:
    response = await client.get(
        catalog_url(merchant.id, f"products/{uuid.uuid4()}"), headers=headers
    )

    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"


# ---------------------------------------------------------------------------
# Merchant A cannot touch merchant B's products


@pytest.fixture
async def foreign_product(db_session: AsyncSession, other_merchant: Merchant) -> Product:
    product = await insert_product(db_session, await insert_section(db_session, other_merchant))
    await insert_option_group(db_session, product)
    return product


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "products/{pid}", None),
        ("PATCH", "products/{pid}", {"price_santim": 1}),
        ("DELETE", "products/{pid}", None),
        ("PATCH", "products/{pid}/availability", {"is_available": False}),
        ("POST", "products/{pid}/option-groups", {"name": "Hack"}),
    ],
)
async def test_merchant_cannot_edit_another_merchants_product_through_own_merchant(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    foreign_product: Product,
    db_session: AsyncSession,
    method: str,
    path: str,
    body: dict[str, Any] | None,
) -> None:
    """Merchant A, using its own merchant id, names merchant B's product id."""
    response = await client.request(
        method,
        catalog_url(merchant.id, path.format(pid=foreign_product.id)),
        json=body,
        headers=headers,
    )

    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"
    await db_session.refresh(foreign_product)
    assert foreign_product.price_santim == 25000
    assert foreign_product.is_available is True


async def test_merchant_cannot_edit_another_merchants_product_through_its_merchant_id(
    client: AsyncClient,
    headers: dict[str, str],
    other_merchant: Merchant,
    foreign_product: Product,
    db_session: AsyncSession,
) -> None:
    """Merchant A names merchant B's merchant id directly."""
    response = await client.patch(
        catalog_url(other_merchant.id, f"products/{foreign_product.id}"),
        json={"price_santim": 1},
        headers=headers,
    )

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"
    await db_session.refresh(foreign_product)
    assert foreign_product.price_santim == 25000


async def test_merchant_cannot_edit_another_merchants_option_groups_and_options(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    foreign_product: Product,
    db_session: AsyncSession,
) -> None:
    group = await db_session.scalar(
        select(ProductOptionGroup).where(ProductOptionGroup.product_id == foreign_product.id)
    )
    assert group is not None
    option = await db_session.scalar(
        select(ProductOption).where(ProductOption.group_id == group.id)
    )
    assert option is not None

    group_response = await client.patch(
        catalog_url(merchant.id, f"option-groups/{group.id}"), json={"name": "X"}, headers=headers
    )
    option_response = await client.delete(
        catalog_url(merchant.id, f"options/{option.id}"), headers=headers
    )

    assert group_response.status_code == 404
    assert error_code(group_response) == "OPTION_GROUP_NOT_FOUND"
    assert option_response.status_code == 404
    assert error_code(option_response) == "OPTION_NOT_FOUND"


# ---------------------------------------------------------------------------
# Availability


async def test_patch_availability(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(
        db_session, await insert_section(db_session, merchant), stock_qty=3
    )

    response = await client.patch(
        catalog_url(merchant.id, f"products/{product.id}/availability"),
        json={"is_available": False, "stock_qty": None},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["is_available"] is False
    assert response.json()["stock_qty"] is None


@pytest.mark.parametrize("body", [{}, {"is_available": None}, {"stock_qty": -2}])
async def test_patch_availability_validation_errors(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    db_session: AsyncSession,
    body: dict[str, Any],
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))

    response = await client.patch(
        catalog_url(merchant.id, f"products/{product.id}/availability"), json=body, headers=headers
    )

    assert response.status_code == 422


async def test_bulk_availability(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    section = await insert_section(db_session, merchant)
    products = [await insert_product(db_session, section, name=f"P{i}") for i in range(3)]

    response = await client.post(
        catalog_url(merchant.id, "products/availability"),
        json={"product_ids": [str(p.id) for p in products[:2]], "is_available": False},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["is_available"] is False
    for product in products:
        await db_session.refresh(product)
    assert [p.is_available for p in products] == [False, False, True]


async def test_bulk_availability_with_a_foreign_product_changes_nothing(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    foreign_product: Product,
    db_session: AsyncSession,
) -> None:
    own = await insert_product(db_session, await insert_section(db_session, merchant))

    response = await client.post(
        catalog_url(merchant.id, "products/availability"),
        json={"product_ids": [str(own.id), str(foreign_product.id)], "is_available": False},
        headers=headers,
    )

    assert response.status_code == 404
    assert response.json()["error"]["details"]["missing"] == [str(foreign_product.id)]
    await db_session.refresh(own)
    await db_session.refresh(foreign_product)
    assert own.is_available is True and foreign_product.is_available is True


@pytest.mark.parametrize(
    "body",
    [
        {"product_ids": [], "is_available": True},
        {"product_ids": ["not-a-uuid"], "is_available": True},
        {"product_ids": [str(uuid.UUID(int=1))] * 2, "is_available": True},
        {"product_ids": [str(uuid.UUID(int=1))]},
    ],
)
async def test_bulk_availability_validation_errors(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, body: dict[str, Any]
) -> None:
    response = await client.post(
        catalog_url(merchant.id, "products/availability"), json=body, headers=headers
    )

    assert response.status_code == 422


async def test_bulk_availability_forbidden_for_customers(
    client: AsyncClient, customer_headers: dict[str, str], merchant: Merchant
) -> None:
    response = await client.post(
        catalog_url(merchant.id, "products/availability"),
        json={"product_ids": [str(uuid.uuid4())], "is_available": True},
        headers=customer_headers,
    )

    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Option groups and options


async def test_create_option_group_with_options(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))

    response = await client.post(
        catalog_url(merchant.id, f"products/{product.id}/option-groups"),
        json={
            "name": "Extras",
            "min_select": 0,
            "max_select": 3,
            "options": [
                {"name": "Cheese", "price_delta_santim": 2500},
                {"name": "Egg", "price_delta_santim": 2000, "sort_order": 1},
            ],
        },
        headers=headers,
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["min_select"], body["max_select"], body["required"]) == (0, 3, False)
    assert [(o["name"], o["price_delta_santim"]) for o in body["options"]] == [
        ("Cheese", 2500),
        ("Egg", 2000),
    ]
    product_response = await client.get(
        catalog_url(merchant.id, f"products/{product.id}"), headers=headers
    )
    assert [g["name"] for g in product_response.json()["option_groups"]] == ["Extras"]


@pytest.mark.parametrize(
    ("min_select", "max_select", "required"),
    [(3, 2, True), (0, 1, True), (1, 1, False)],
)
async def test_create_option_group_invalid_selection_range(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    db_session: AsyncSession,
    min_select: int,
    max_select: int,
    required: bool,
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))

    response = await client.post(
        catalog_url(merchant.id, f"products/{product.id}/option-groups"),
        json={
            "name": "Size",
            "min_select": min_select,
            "max_select": max_select,
            "required": required,
        },
        headers=headers,
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_SELECTION_RANGE"


@pytest.mark.parametrize(
    "body",
    [
        {"name": "X", "max_select": 0},
        {"name": "X", "min_select": -1},
        {"name": "X", "options": [{"name": "A", "price_delta_santim": -1}]},
    ],
)
async def test_create_option_group_validation_errors(
    client: AsyncClient,
    headers: dict[str, str],
    merchant: Merchant,
    db_session: AsyncSession,
    body: dict[str, Any],
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))

    response = await client.post(
        catalog_url(merchant.id, f"products/{product.id}/option-groups"), json=body, headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_update_option_group_checks_the_merged_range(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))
    group = await insert_option_group(db_session, product, min_select=1, max_select=2)

    too_high = await client.patch(
        catalog_url(merchant.id, f"option-groups/{group.id}"),
        json={"min_select": 3},
        headers=headers,
    )
    ok = await client.patch(
        catalog_url(merchant.id, f"option-groups/{group.id}"),
        json={"min_select": 0, "required": False, "max_select": 4},
        headers=headers,
    )

    assert too_high.status_code == 422
    assert error_code(too_high) == "INVALID_SELECTION_RANGE"
    assert ok.status_code == 200, ok.text
    assert (ok.json()["min_select"], ok.json()["max_select"]) == (0, 4)


async def test_delete_option_group(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))
    group = await insert_option_group(db_session, product)

    response = await client.delete(
        catalog_url(merchant.id, f"option-groups/{group.id}"), headers=headers
    )

    assert response.status_code == 204
    product_response = await client.get(
        catalog_url(merchant.id, f"products/{product.id}"), headers=headers
    )
    assert product_response.json()["option_groups"] == []


async def test_option_crud(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))
    group = await insert_option_group(db_session, product, options=())

    created = await client.post(
        catalog_url(merchant.id, f"option-groups/{group.id}/options"),
        json={"name": "Large", "price_delta_santim": 5000},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    option_id = created.json()["id"]

    updated = await client.patch(
        catalog_url(merchant.id, f"options/{option_id}"),
        json={"is_available": False},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["is_available"] is False
    assert updated.json()["price_delta_santim"] == 5000

    deleted = await client.delete(catalog_url(merchant.id, f"options/{option_id}"), headers=headers)
    assert deleted.status_code == 204
    missing = await client.patch(
        catalog_url(merchant.id, f"options/{option_id}"), json={"name": "X"}, headers=headers
    )
    assert missing.status_code == 404
    assert error_code(missing) == "OPTION_NOT_FOUND"


async def test_option_rejects_negative_price_delta(
    client: AsyncClient, headers: dict[str, str], merchant: Merchant, db_session: AsyncSession
) -> None:
    product = await insert_product(db_session, await insert_section(db_session, merchant))
    group = await insert_option_group(db_session, product)

    response = await client.post(
        catalog_url(merchant.id, f"option-groups/{group.id}/options"),
        json={"name": "Discount", "price_delta_santim": -500},
        headers=headers,
    )

    assert response.status_code == 422
