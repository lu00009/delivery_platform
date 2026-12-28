"""The customer cart: GET/DELETE /cart, POST /cart/items, PATCH/DELETE /cart/items/{id}."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, time
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.browse.router import utc_now
from app.modules.cart.models import CartItem
from app.modules.cart.service import MAX_MERCHANTS_PER_CART
from app.modules.catalog.models import Product, ProductOption, ProductOptionGroup
from app.modules.merchants.models import (
    Merchant,
    MerchantCategory,
    MerchantCategorySetting,
    MerchantStatus,
)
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

CART_URL = f"{API}/cart"
ITEMS_URL = f"{CART_URL}/items"

# Wednesday 9 December 2026, 10:00 in Adama (UTC+3).
WEDNESDAY_10_00 = datetime(2026, 12, 9, 7, 0, tzinfo=UTC)
ALL_DAY: dict[int, tuple[time, time] | None] = dict.fromkeys(range(7), (time(0, 0), time(23, 59)))

Headers = Callable[[User], dict[str, str]]


def item_url(item_id: object) -> str:
    return f"{ITEMS_URL}/{item_id}"


def only_item(response: Response) -> dict[str, Any]:
    (merchant,) = response.json()["merchants"]
    (item,) = merchant["items"]
    result: dict[str, Any] = item
    return result


def problem_codes(item: dict[str, Any]) -> list[str]:
    return [p["code"] for p in item["problems"]]


@pytest.fixture(autouse=True)
def fixed_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00


@pytest.fixture
async def customer(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.CUSTOMER)


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
async def merchant(db_session: AsyncSession, owner: User) -> Merchant:
    return await insert_merchant(db_session, owner, hours=ALL_DAY)


@pytest.fixture
async def burger(db_session: AsyncSession, merchant: Merchant) -> Product:
    """250.00 ETB, no options."""
    section = await insert_section(db_session, merchant)
    return await insert_product(db_session, section, price_santim=25000)


@pytest.fixture
async def pizza(db_session: AsyncSession, merchant: Merchant) -> Product:
    """200.00 ETB; Size: exactly one (Regular +0, Large +50); Extras: 0 to 2 (+10 each)."""
    section = await insert_section(db_session, merchant, name="Pizza")
    product = await insert_product(db_session, section, name="Margherita", price_santim=20000)
    await insert_option_group(db_session, product, "Size")
    await insert_option_group(
        db_session,
        product,
        "Extras",
        min_select=0,
        max_select=2,
        options=(("Cheese", 1000, True), ("Olives", 1000, True), ("Chili", 1000, True)),
    )
    return product


async def options_by_name(session: AsyncSession, product: Product) -> dict[str, ProductOption]:
    result = await session.scalars(
        select(ProductOption)
        .join(ProductOptionGroup, ProductOptionGroup.id == ProductOption.group_id)
        .where(ProductOptionGroup.product_id == product.id)
    )
    return {o.name: o for o in result}


async def add(
    client: AsyncClient, headers: dict[str, str], product: Product, **fields: Any
) -> Response:
    body: dict[str, Any] = {"product_id": str(product.id), **fields}
    for name in ("option_ids",):
        if name in body:
            body[name] = [str(i) for i in body[name]]
    return await client.post(ITEMS_URL, json=body, headers=headers)


async def other_merchant_product(
    session: AsyncSession, owner: User, name: str, **merchant_fields: Any
) -> Product:
    merchant = await insert_merchant(session, owner, name=name, hours=ALL_DAY, **merchant_fields)
    section = await insert_section(session, merchant)
    return await insert_product(session, section, name=f"{name} special", price_santim=10000)


# ---------------------------------------------------------------------------
# Authentication and roles


ENDPOINTS = [
    ("GET", CART_URL, None),
    ("DELETE", CART_URL, None),
    ("POST", ITEMS_URL, {"product_id": str(uuid.uuid4())}),
    ("PATCH", item_url(uuid.uuid4()), {"quantity": 2}),
    ("DELETE", item_url(uuid.uuid4()), None),
]


@pytest.mark.parametrize(("method", "url", "body"), ENDPOINTS)
async def test_requires_authentication(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("role", [UserRole.MERCHANT_OWNER, UserRole.COURIER, UserRole.ADMIN])
@pytest.mark.parametrize(("method", "url", "body"), ENDPOINTS)
async def test_customers_only(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: Headers,
    role: UserRole,
    method: str,
    url: str,
    body: dict[str, Any] | None,
) -> None:
    user = await user_factory(role=role)

    response = await client.request(method, url, json=body, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# GET /cart


async def test_empty_cart_without_any_item(
    client: AsyncClient, customer: User, auth_headers: Headers
) -> None:
    response = await client.get(CART_URL, headers=auth_headers(customer))

    assert response.status_code == 200
    assert response.json() == {
        "merchants": [],
        "max_merchants": MAX_MERCHANTS_PER_CART,
        "item_count": 0,
        "subtotal_santim": 0,
        "has_problems": False,
    }


async def test_items_grouped_by_merchant_with_subtotals(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    owner: User,
    auth_headers: Headers,
    burger: Product,
    pizza: Product,
) -> None:
    headers = auth_headers(customer)
    options = await options_by_name(db_session, pizza)
    juice = await other_merchant_product(db_session, owner, "Juice Bar")
    await add(client, headers, burger, quantity=2)
    await add(client, headers, juice, quantity=1)
    await add(
        client,
        headers,
        pizza,
        option_ids=[options["Large"].id, options["Cheese"].id],
        note="  well done  ",
    )

    response = await client.get(CART_URL, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    first, second = body["merchants"]
    assert first["name"] == "Adama Burger House" and second["name"] == "Juice Bar"
    assert first["is_open_now"] is True
    # 2 x 250 + (200 + 50 + 10)
    assert first["subtotal_santim"] == 2 * 25000 + 26000
    assert second["subtotal_santim"] == 10000
    assert body["subtotal_santim"] == 2 * 25000 + 26000 + 10000
    assert body["item_count"] == 4
    assert body["has_problems"] is False
    pizza_line = first["items"][1]
    assert pizza_line["product_name"] == "Margherita"
    assert pizza_line["note"] == "well done"
    assert pizza_line["unit_price_santim"] == pizza_line["unit_price_snapshot_santim"] == 26000
    assert pizza_line["line_total_santim"] == 26000
    assert {o["name"] for o in pizza_line["options"]} == {"Large", "Cheese"}
    assert pizza_line["problems"] == []


async def test_closed_merchant_is_reported(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    owner: User,
    auth_headers: Headers,
) -> None:
    product = await other_merchant_product(db_session, owner, "Night Cafe", is_open=False)

    added = await add(client, auth_headers(customer), product)

    # Adding is allowed while closed; the cart says so.
    assert added.status_code == 201, added.text
    assert added.json()["merchants"][0]["is_open_now"] is False
    item = only_item(added)
    assert problem_codes(item) == ["MERCHANT_CLOSED"]
    # Not blocking: the line still counts.
    assert added.json()["subtotal_santim"] == 10000


# ---------------------------------------------------------------------------
# Price change detection


async def test_product_price_change_is_reported_with_old_and_new_price(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger, quantity=2)
    burger.price_santim = 30000
    await db_session.flush()

    response = await client.get(CART_URL, headers=headers)

    item = only_item(response)
    assert item["problems"] == [
        {
            "code": "PRICE_CHANGED",
            "old_unit_price_santim": 25000,
            "new_unit_price_santim": 30000,
            "available_qty": None,
            "option_ids": None,
            "group_ids": None,
        }
    ]
    assert item["unit_price_santim"] == 30000
    assert item["unit_price_snapshot_santim"] == 25000
    # Totals are always at the current price.
    assert item["line_total_santim"] == 60000
    assert response.json()["subtotal_santim"] == 60000
    assert response.json()["has_problems"] is True


async def test_option_price_change_is_reported(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    headers = auth_headers(customer)
    options = await options_by_name(db_session, pizza)
    await add(client, headers, pizza, option_ids=[options["Large"].id])
    options["Large"].price_delta_santim = 8000
    await db_session.flush()

    item = only_item(await client.get(CART_URL, headers=headers))

    (problem,) = item["problems"]
    assert problem["code"] == "PRICE_CHANGED"
    assert (problem["old_unit_price_santim"], problem["new_unit_price_santim"]) == (25000, 28000)


async def test_patch_accepts_the_new_price(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    item_id = only_item(await add(client, headers, burger))["id"]
    burger.price_santim = 27500
    await db_session.flush()

    response = await client.patch(item_url(item_id), json={"quantity": 1}, headers=headers)

    assert response.status_code == 200, response.text
    item = only_item(response)
    assert item["problems"] == []
    assert item["unit_price_snapshot_santim"] == 27500


async def test_client_prices_are_never_accepted(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)

    response = await add(client, headers, burger, unit_price_snapshot_santim=1)

    assert response.status_code == 422
    assert await db_session.scalar(select(CartItem)) is None
    # Without it, the price comes from the catalog.
    item = only_item(await add(client, headers, burger))
    assert item["unit_price_snapshot_santim"] == 25000


# ---------------------------------------------------------------------------
# Other problems


async def test_unavailable_product_is_reported_and_left_out_of_subtotal(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)
    burger.is_available = False
    await db_session.flush()

    response = await client.get(CART_URL, headers=headers)

    assert problem_codes(only_item(response)) == ["PRODUCT_UNAVAILABLE"]
    assert response.json()["merchants"][0]["subtotal_santim"] == 0


async def test_suspended_merchant_is_closed_and_its_products_unavailable(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    merchant: Merchant,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)
    merchant.status = MerchantStatus.SUSPENDED
    await db_session.flush()

    item = only_item(await client.get(CART_URL, headers=headers))

    assert problem_codes(item) == ["MERCHANT_CLOSED", "PRODUCT_UNAVAILABLE"]


async def test_stock_below_quantity_is_reported(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger, quantity=3)
    burger.stock_qty = 2
    await db_session.flush()

    item = only_item(await client.get(CART_URL, headers=headers))

    (problem,) = item["problems"]
    assert (problem["code"], problem["available_qty"]) == ("OUT_OF_STOCK", 2)


async def test_unavailable_option_is_reported(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    headers = auth_headers(customer)
    options = await options_by_name(db_session, pizza)
    await add(client, headers, pizza, option_ids=[options["Large"].id, options["Olives"].id])
    options["Olives"].is_available = False
    await db_session.flush()

    response = await client.get(CART_URL, headers=headers)

    item = only_item(response)
    (problem,) = item["problems"]
    assert problem["code"] == "OPTION_INVALID"
    assert problem["option_ids"] == [str(options["Olives"].id)]
    assert problem["group_ids"] == []
    assert response.json()["subtotal_santim"] == 0


async def test_new_required_group_is_reported(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)
    group = await insert_option_group(db_session, burger, "Bun")

    item = only_item(await client.get(CART_URL, headers=headers))

    (problem,) = item["problems"]
    assert problem["code"] == "OPTION_INVALID"
    assert problem["group_ids"] == [str(group.id)]


async def test_deleted_product_leaves_the_cart(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)
    await db_session.delete(burger)
    await db_session.flush()

    response = await client.get(CART_URL, headers=headers)

    assert response.json()["merchants"] == []


# ---------------------------------------------------------------------------
# POST /cart/items


async def test_add_returns_the_cart(
    client: AsyncClient, customer: User, auth_headers: Headers, burger: Product
) -> None:
    response = await add(client, auth_headers(customer), burger, quantity=2, note="no onions")

    assert response.status_code == 201, response.text
    item = only_item(response)
    assert item["product_id"] == str(burger.id)
    assert item["quantity"] == 2
    assert item["note"] == "no onions"
    assert item["line_total_santim"] == 50000


@pytest.mark.parametrize(
    "fields",
    [
        {"quantity": 0},
        {"quantity": 51},
        {"note": "x" * 201},
        {"note": "   "},
        {"option_ids": ["not-a-uuid"]},
        {"extra": True},
    ],
)
async def test_add_validation(
    client: AsyncClient,
    customer: User,
    auth_headers: Headers,
    burger: Product,
    fields: dict[str, Any],
) -> None:
    response = await add(client, auth_headers(customer), burger, **fields)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_add_rejects_repeated_options(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    options = await options_by_name(db_session, pizza)
    large = options["Large"].id

    response = await add(client, auth_headers(customer), pizza, option_ids=[large, large])

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_add_unknown_product(
    client: AsyncClient, customer: User, auth_headers: Headers
) -> None:
    response = await client.post(
        ITEMS_URL, json={"product_id": str(uuid.uuid4())}, headers=auth_headers(customer)
    )

    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"


@pytest.mark.parametrize(
    "hide",
    [
        lambda p, m: setattr(p, "is_active", False),
        lambda p, m: setattr(p, "requires_prescription", True),
        lambda p, m: setattr(m, "status", MerchantStatus.SUSPENDED),
    ],
    ids=["inactive", "prescription", "merchant-suspended"],
)
async def test_add_hidden_product_is_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    merchant: Merchant,
    burger: Product,
    hide: Callable[[Product, Merchant], None],
) -> None:
    hide(burger, merchant)
    await db_session.flush()

    response = await add(client, auth_headers(customer), burger)

    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"


async def test_add_unavailable_product(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    burger.is_available = False
    await db_session.flush()

    response = await add(client, auth_headers(customer), burger)

    assert response.status_code == 409
    assert error_code(response) == "PRODUCT_UNAVAILABLE"


async def test_add_more_than_in_stock(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    burger.stock_qty = 2
    await db_session.flush()

    response = await add(client, auth_headers(customer), burger, quantity=3)

    assert response.status_code == 409
    assert error_code(response) == "OUT_OF_STOCK"
    assert response.json()["error"]["details"] == {"available_qty": 2}


async def test_same_choices_add_to_one_line(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    headers = auth_headers(customer)
    options = await options_by_name(db_session, pizza)
    choice = [options["Large"].id, options["Cheese"].id]
    await add(client, headers, pizza, option_ids=choice, quantity=2)

    # Same options in another order: same line.
    response = await add(client, headers, pizza, option_ids=list(reversed(choice)), quantity=3)

    assert only_item(response)["quantity"] == 5
    # Another note is another line.
    response = await add(client, headers, pizza, option_ids=choice, note="extra crispy")
    assert len(response.json()["merchants"][0]["items"]) == 2


async def test_adding_past_50_in_one_line(
    client: AsyncClient, customer: User, auth_headers: Headers, burger: Product
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger, quantity=45)

    response = await add(client, headers, burger, quantity=6)

    assert response.status_code == 422
    assert error_code(response) == "QUANTITY_LIMIT_EXCEEDED"
    assert response.json()["error"]["details"] == {"max": 50, "in_cart": 45}


async def test_merchant_limit(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    owner: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)
    for n in range(MAX_MERCHANTS_PER_CART - 1):
        product = await other_merchant_product(db_session, owner, f"Shop {n}")
        assert (await add(client, headers, product)).status_code == 201

    fourth = await other_merchant_product(db_session, owner, "One Too Many")
    response = await add(client, headers, fourth)

    assert response.status_code == 409
    assert error_code(response) == "CART_MERCHANT_LIMIT_REACHED"
    assert response.json()["error"]["details"] == {"max": MAX_MERCHANTS_PER_CART}
    # A merchant already in the cart is still fine.
    assert (await add(client, headers, burger, note="second")).status_code == 201


# ---------------------------------------------------------------------------
# Option validation on add


def option_error(response: Response) -> tuple[int, str, dict[str, Any]]:
    error = response.json()["error"]
    return response.status_code, error["code"], error["details"]


async def test_options_priced_by_the_server(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    options = await options_by_name(db_session, pizza)
    chosen = [options["Large"].id, options["Cheese"].id, options["Olives"].id]

    response = await add(client, auth_headers(customer), pizza, option_ids=chosen)

    assert response.status_code == 201, response.text
    assert only_item(response)["unit_price_snapshot_santim"] == 20000 + 5000 + 1000 + 1000


async def test_required_group_left_empty(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    options = await options_by_name(db_session, pizza)

    response = await add(client, auth_headers(customer), pizza, option_ids=[options["Cheese"].id])

    status, code, details = option_error(response)
    assert (status, code) == (422, "OPTION_SELECTION_INVALID")
    (group,) = details["groups"]
    assert group["name"] == "Size"
    assert (group["min_select"], group["max_select"], group["selected"]) == (1, 1, 0)


async def test_too_many_in_a_group(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    options = await options_by_name(db_session, pizza)
    chosen = [options[n].id for n in ("Regular", "Cheese", "Olives", "Chili")]

    response = await add(client, auth_headers(customer), pizza, option_ids=chosen)

    status, code, details = option_error(response)
    assert (status, code) == (422, "OPTION_SELECTION_INVALID")
    (group,) = details["groups"]
    assert (group["name"], group["selected"]) == ("Extras", 3)


async def test_two_sizes_in_a_pick_one_group(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    options = await options_by_name(db_session, pizza)
    chosen = [options["Regular"].id, options["Large"].id]

    response = await add(client, auth_headers(customer), pizza, option_ids=chosen)

    assert (option_error(response))[:2] == (422, "OPTION_SELECTION_INVALID")


async def test_option_of_another_product(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
    pizza: Product,
) -> None:
    options = await options_by_name(db_session, pizza)

    response = await add(client, auth_headers(customer), burger, option_ids=[options["Large"].id])

    status, code, details = option_error(response)
    assert (status, code) == (422, "OPTION_INVALID")
    assert details == {"option_ids": [str(options["Large"].id)]}


async def test_unknown_option(
    client: AsyncClient, customer: User, auth_headers: Headers, burger: Product
) -> None:
    unknown = uuid.uuid4()

    response = await add(client, auth_headers(customer), burger, option_ids=[unknown])

    assert option_error(response) == (422, "OPTION_INVALID", {"option_ids": [str(unknown)]})


async def test_unavailable_option_cannot_be_added(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    options = await options_by_name(db_session, pizza)
    options["Large"].is_available = False
    await db_session.flush()

    response = await add(client, auth_headers(customer), pizza, option_ids=[options["Large"].id])

    assert (option_error(response))[:2] == (422, "OPTION_INVALID")


# ---------------------------------------------------------------------------
# PATCH /cart/items/{id}


async def test_patch_quantity_options_and_note(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    headers = auth_headers(customer)
    options = await options_by_name(db_session, pizza)
    added = await add(client, headers, pizza, option_ids=[options["Regular"].id], note="hot")
    item_id = only_item(added)["id"]

    response = await client.patch(
        item_url(item_id),
        json={"quantity": 3, "option_ids": [str(options["Large"].id)], "note": None},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    item = only_item(response)
    assert item["id"] == item_id
    assert item["quantity"] == 3
    assert item["note"] is None
    assert [o["name"] for o in item["options"]] == ["Large"]
    assert item["unit_price_snapshot_santim"] == 25000
    assert item["line_total_santim"] == 75000


async def test_patch_fixes_an_invalid_option(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    pizza: Product,
) -> None:
    headers = auth_headers(customer)
    options = await options_by_name(db_session, pizza)
    item_id = only_item(await add(client, headers, pizza, option_ids=[options["Large"].id]))["id"]
    options["Large"].is_available = False
    await db_session.flush()

    still_invalid = await client.patch(item_url(item_id), json={"quantity": 2}, headers=headers)
    fixed = await client.patch(
        item_url(item_id), json={"option_ids": [str(options["Regular"].id)]}, headers=headers
    )

    assert error_code(still_invalid) == "OPTION_INVALID"
    assert fixed.status_code == 200, fixed.text
    assert only_item(fixed)["problems"] == []


@pytest.mark.parametrize(
    "body",
    [{}, {"quantity": None}, {"option_ids": None}, {"quantity": 51}, {"price_santim": 1}],
)
async def test_patch_validation(
    client: AsyncClient,
    customer: User,
    auth_headers: Headers,
    burger: Product,
    body: dict[str, Any],
) -> None:
    headers = auth_headers(customer)
    item_id = only_item(await add(client, headers, burger))["id"]

    response = await client.patch(item_url(item_id), json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_patch_above_stock(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    item_id = only_item(await add(client, headers, burger))["id"]
    burger.stock_qty = 1
    await db_session.flush()

    response = await client.patch(item_url(item_id), json={"quantity": 2}, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "OUT_OF_STOCK"


async def test_patch_unavailable_product(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    item_id = only_item(await add(client, headers, burger))["id"]
    burger.is_available = False
    await db_session.flush()

    response = await client.patch(item_url(item_id), json={"quantity": 2}, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "PRODUCT_UNAVAILABLE"


async def test_patch_unknown_item(
    client: AsyncClient, customer: User, auth_headers: Headers, burger: Product
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)

    response = await client.patch(item_url(uuid.uuid4()), json={"quantity": 2}, headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "CART_ITEM_NOT_FOUND"


# ---------------------------------------------------------------------------
# DELETE /cart/items/{id} and DELETE /cart


async def test_delete_item(
    client: AsyncClient,
    customer: User,
    auth_headers: Headers,
    burger: Product,
    pizza: Product,
    db_session: AsyncSession,
) -> None:
    headers = auth_headers(customer)
    options = await options_by_name(db_session, pizza)
    await add(client, headers, burger)
    added = await add(client, headers, pizza, option_ids=[options["Regular"].id])
    burger_line = added.json()["merchants"][0]["items"][0]

    response = await client.delete(item_url(burger_line["id"]), headers=headers)

    assert response.status_code == 204
    remaining = only_item(await client.get(CART_URL, headers=headers))
    assert remaining["product_name"] == "Margherita"


async def test_delete_unknown_item(
    client: AsyncClient, customer: User, auth_headers: Headers
) -> None:
    response = await client.delete(item_url(uuid.uuid4()), headers=auth_headers(customer))

    assert response.status_code == 404
    assert error_code(response) == "CART_ITEM_NOT_FOUND"


async def test_delete_item_bad_id(
    client: AsyncClient, customer: User, auth_headers: Headers
) -> None:
    response = await client.delete(item_url("not-a-uuid"), headers=auth_headers(customer))

    assert response.status_code == 422


async def test_clear_cart(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    owner: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)
    await add(client, headers, await other_merchant_product(db_session, owner, "Juice Bar"))

    response = await client.delete(CART_URL, headers=headers)

    assert response.status_code == 204
    assert (await client.get(CART_URL, headers=headers)).json()["merchants"] == []
    # Clearing again, or with no cart at all, is fine.
    assert (await client.delete(CART_URL, headers=headers)).status_code == 204


# ---------------------------------------------------------------------------
# Cross-user isolation


async def test_users_never_see_or_change_each_others_carts(
    client: AsyncClient,
    user_factory: UserFactory,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    alice, bob = auth_headers(customer), auth_headers(await user_factory())
    alice_item = only_item(await add(client, alice, burger, quantity=2))
    await add(client, bob, burger, quantity=5)

    bob_cart = await client.get(CART_URL, headers=bob)
    bob_patch = await client.patch(item_url(alice_item["id"]), json={"quantity": 9}, headers=bob)
    bob_delete = await client.delete(item_url(alice_item["id"]), headers=bob)
    await client.delete(CART_URL, headers=bob)

    assert only_item(bob_cart)["quantity"] == 5
    assert only_item(bob_cart)["id"] != alice_item["id"]
    for response in (bob_patch, bob_delete):
        assert response.status_code == 404
        assert error_code(response) == "CART_ITEM_NOT_FOUND"
    # Alice's cart is untouched by everything Bob did.
    alice_cart = await client.get(CART_URL, headers=alice)
    assert only_item(alice_cart)["quantity"] == 2
    assert (await client.get(CART_URL, headers=bob)).json()["merchants"] == []


async def test_item_of_user_without_a_cart_is_not_found(
    client: AsyncClient,
    user_factory: UserFactory,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    alice_item = only_item(await add(client, auth_headers(customer), burger))
    newcomer = auth_headers(await user_factory())

    response = await client.patch(
        item_url(alice_item["id"]), json={"quantity": 2}, headers=newcomer
    )

    assert response.status_code == 404
    assert error_code(response) == "CART_ITEM_NOT_FOUND"


# ---------------------------------------------------------------------------
# FX9: Idempotency-Key on POST /cart/items


async def test_same_idempotency_key_twice_adds_once(
    client: AsyncClient,
    customer: User,
    burger: Product,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    headers = {**auth_headers(customer), "Idempotency-Key": "add-burger-1"}

    first = await add(client, headers, burger, quantity=2)
    retried = await add(client, headers, burger, quantity=2)

    assert first.status_code == retried.status_code == 201
    assert retried.json() == first.json()
    assert only_item(retried)["quantity"] == 2
    cart = await client.get(CART_URL, headers=auth_headers(customer))
    assert only_item(cart)["quantity"] == 2


async def test_same_idempotency_key_with_another_body_is_refused(
    client: AsyncClient,
    customer: User,
    burger: Product,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    headers = {**auth_headers(customer), "Idempotency-Key": "add-burger-2"}
    assert (await add(client, headers, burger, quantity=1)).status_code == 201

    response = await add(client, headers, burger, quantity=3)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"
    cart = await client.get(CART_URL, headers=auth_headers(customer))
    assert only_item(cart)["quantity"] == 1


async def test_new_idempotency_key_adds_again(
    client: AsyncClient,
    customer: User,
    burger: Product,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    for key in ("tap-1", "tap-2"):
        headers = {**auth_headers(customer), "Idempotency-Key": key}
        assert (await add(client, headers, burger)).status_code == 201

    cart = await client.get(CART_URL, headers=auth_headers(customer))
    assert only_item(cart)["quantity"] == 2


async def test_without_idempotency_key_every_request_adds(
    client: AsyncClient,
    customer: User,
    burger: Product,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)
    response = await add(client, headers, burger)

    assert response.status_code == 201
    assert only_item(response)["quantity"] == 2


async def test_invalid_idempotency_key_is_a_validation_error(
    client: AsyncClient,
    customer: User,
    burger: Product,
    auth_headers: Callable[[User], dict[str, str]],
) -> None:
    headers = {**auth_headers(customer), "Idempotency-Key": "has space"}

    response = await add(client, headers, burger)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


async def test_add_from_switched_off_category_is_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    db_session.add(MerchantCategorySetting(category=MerchantCategory.FOOD, is_active=False))
    await db_session.flush()

    response = await add(client, auth_headers(customer), burger)

    assert response.status_code == 404
    assert error_code(response) == "PRODUCT_NOT_FOUND"


async def test_cart_reports_switched_off_category(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    burger: Product,
) -> None:
    headers = auth_headers(customer)
    await add(client, headers, burger)
    db_session.add(MerchantCategorySetting(category=MerchantCategory.FOOD, is_active=False))
    await db_session.flush()

    response = await client.get(CART_URL, headers=headers)

    assert response.status_code == 200, response.text
    assert problem_codes(only_item(response)) == ["MERCHANT_CLOSED", "PRODUCT_UNAVAILABLE"]


async def test_items_show_the_small_copy_of_the_photo(
    client: AsyncClient,
    db_session: AsyncSession,
    customer: User,
    auth_headers: Headers,
    merchant: Merchant,
    burger: Product,
) -> None:
    burger.image_keys = ["product-images/a_t.webp", "product-images/b.webp"]
    merchant.logo_key = "merchant-logos/l_t.webp"
    await db_session.flush()

    response = await client.post(
        ITEMS_URL,
        json={"product_id": str(burger.id), "quantity": 1},
        headers=auth_headers(customer),
    )

    base = "https://storage.test/public"
    assert only_item(response)["image_url"] == f"{base}/product-images/a_t_small.webp"
    [store] = response.json()["merchants"]
    assert store["logo_url"] == f"{base}/merchant-logos/l_t_small.webp"
