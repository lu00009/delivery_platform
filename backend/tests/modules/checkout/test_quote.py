"""POST /checkout/quote: per-merchant pricing, rejections and the quote kept in Redis."""

import math
import uuid
from collections.abc import Callable
from datetime import timedelta

import pytest
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address
from app.modules.catalog.models import Product
from app.modules.checkout import repository as checkout_repository
from app.modules.checkout.quote_store import KEY_PREFIX, QUOTE_TTL_SECONDS, StoredQuote
from app.modules.checkout.service import ROAD_FACTOR
from app.modules.merchants.models import Merchant
from app.modules.platform_settings.models import PlatformSettings
from app.modules.platform_settings.schemas import PlatformSettingsValues
from app.modules.platform_settings.service import quote_delivery_fee
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.checkout.helpers import (
    FAR_POINT,
    OUTSIDE_POINT,
    QUOTE_URL,
    SERVICE_FEE,
    WEDNESDAY_10_00,
    add_to_cart,
    error_code,
    insert_address,
    insert_shop,
    request_quote,
    set_platform_settings,
)

Headers = Callable[[User], dict[str, str]]

pytestmark = pytest.mark.usefixtures("fixed_now", "platform")


# ---------------------------------------------------------------------------
# Success


async def test_quote_one_merchant(
    client: AsyncClient,
    headers: dict[str, str],
    address: Address,
    shop: tuple[Merchant, Product],
    platform: PlatformSettings,
    redis: Redis,
) -> None:
    merchant, burger = shop
    await add_to_cart(client, headers, burger, quantity=2)

    response = await request_quote(client, headers, address)

    assert response.status_code == 200, response.text
    body = response.json()
    (group,) = body["groups"]
    # About 1.1 km straight, 1.4 km by road: within the 2 km base distance.
    assert group == {
        "merchant_id": str(merchant.id),
        "merchant_name": merchant.name,
        "distance_m": group["distance_m"],
        "subtotal_santim": 50_000,
        "delivery_fee_santim": 4_000,
        "service_fee_santim": SERVICE_FEE,
        "discount_santim": 0,
        "total_santim": 54_500,
    }
    assert 1_300 < group["distance_m"] < 1_600
    assert body["subtotal_santim"] == 50_000
    assert body["delivery_fee_santim"] == 4_000
    assert body["service_fee_santim"] == SERVICE_FEE
    assert body["discount_santim"] == 0
    assert body["total_santim"] == 54_500
    assert body["address_id"] == str(address.id)
    assert body["promo_code"] is None
    assert body["settings_version"] == platform.version
    assert body["expires_at"] == (WEDNESDAY_10_00 + timedelta(minutes=10)).isoformat().replace(
        "+00:00", "Z"
    )

    # The exact numbers are kept in Redis for 10 minutes.
    key = KEY_PREFIX + body["quote_id"]
    assert QUOTE_TTL_SECONDS - 5 <= await redis.ttl(key) <= QUOTE_TTL_SECONDS
    raw = await redis.get(key)
    assert raw is not None
    stored = StoredQuote.model_validate_json(raw)
    assert stored.numbers.settings_version == platform.version
    assert [g.total_santim for g in stored.numbers.groups] == [54_500]
    (line,) = stored.numbers.lines
    assert line.quantity == 2
    assert line.unit_price_santim == 25_000


async def test_delivery_fee_uses_road_distance(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    customer: User,
    shop: tuple[Merchant, Product],
    platform: PlatformSettings,
) -> None:
    merchant, burger = shop
    far = await insert_address(db_session, customer, FAR_POINT)
    await add_to_cart(client, headers, burger)

    response = await request_quote(client, headers, far)

    assert response.status_code == 200, response.text
    (group,) = response.json()["groups"]
    straight = (
        await checkout_repository.straight_line_distances_m(db_session, [merchant.id], far.id)
    )[merchant.id]
    assert straight is not None
    road = math.ceil(straight * ROAD_FACTOR)
    assert group["distance_m"] == road
    assert 5_600 < road < 5_900  # about 4.4 km straight x 1.3
    values = PlatformSettingsValues.model_validate(
        {name: getattr(platform, name) for name in PlatformSettingsValues.model_fields}
    )
    # 40 ETB base for 2 km, then 10 ETB/km: about 77.8 ETB.
    assert group["delivery_fee_santim"] == quote_delivery_fee(road, values)
    assert 7_600 < group["delivery_fee_santim"] < 7_900


async def test_one_group_per_merchant_in_cart_order(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    owner: User,
    address: Address,
    burger: Product,
) -> None:
    _, coffee = await insert_shop(db_session, owner, name="Adama Coffee", price_santim=8_000)
    await add_to_cart(client, headers, coffee)
    await add_to_cart(client, headers, burger)

    response = await request_quote(client, headers, address)

    assert response.status_code == 200, response.text
    body = response.json()
    assert [g["merchant_name"] for g in body["groups"]] == [
        "Adama Coffee",
        "Adama Burger House",
    ]
    assert [g["subtotal_santim"] for g in body["groups"]] == [8_000, 25_000]
    # Delivery and service fees are charged per order.
    assert body["service_fee_santim"] == 2 * SERVICE_FEE
    assert body["total_santim"] == sum(g["total_santim"] for g in body["groups"])


async def test_each_quote_has_a_new_id(
    client: AsyncClient, headers: dict[str, str], address: Address, burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    first = await request_quote(client, headers, address)
    second = await request_quote(client, headers, address)
    assert first.json()["quote_id"] != second.json()["quote_id"]


# ---------------------------------------------------------------------------
# Validation, authentication and roles


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"address_id": "not-a-uuid"},
        {"address_id": str(uuid.uuid4()), "promo_code": "a"},
        {"address_id": str(uuid.uuid4()), "promo_code": "NO SPACES"},
        {"address_id": str(uuid.uuid4()), "subtotal_santim": 1},
    ],
)
async def test_validation_errors(
    client: AsyncClient, headers: dict[str, str], body: dict[str, object]
) -> None:
    response = await client.post(QUOTE_URL, json=body, headers=headers)
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_requires_authentication(client: AsyncClient) -> None:
    response = await client.post(QUOTE_URL, json={"address_id": str(uuid.uuid4())})
    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("role", [UserRole.COURIER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_other_roles_are_forbidden(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)
    response = await client.post(
        QUOTE_URL, json={"address_id": str(uuid.uuid4())}, headers=auth_headers(user)
    )
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_requires_a_verified_phone(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER, phone=None, email="g@example.com")
    response = await client.post(
        QUOTE_URL, json={"address_id": str(uuid.uuid4())}, headers=auth_headers(user)
    )
    assert response.status_code == 403
    assert error_code(response) == "PHONE_REQUIRED"


# ---------------------------------------------------------------------------
# Rejections


async def test_unknown_address(
    client: AsyncClient, headers: dict[str, str], burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    response = await client.post(QUOTE_URL, json={"address_id": str(uuid.uuid4())}, headers=headers)
    assert response.status_code == 404
    assert error_code(response) == "ADDRESS_NOT_FOUND"


async def test_another_customers_address(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    user_factory: UserFactory,
    burger: Product,
) -> None:
    other = await user_factory(role=UserRole.CUSTOMER)
    their_address = await insert_address(db_session, other)
    await add_to_cart(client, headers, burger)

    response = await request_quote(client, headers, their_address)

    assert response.status_code == 404
    assert error_code(response) == "ADDRESS_NOT_FOUND"


async def test_no_cart(client: AsyncClient, headers: dict[str, str], address: Address) -> None:
    response = await request_quote(client, headers, address)
    assert response.status_code == 409
    assert error_code(response) == "CART_EMPTY"


async def test_emptied_cart(
    client: AsyncClient, headers: dict[str, str], address: Address, burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    assert (await client.delete("/api/v1/cart", headers=headers)).status_code == 204

    response = await request_quote(client, headers, address)

    assert response.status_code == 409
    assert error_code(response) == "CART_EMPTY"


async def test_address_outside_every_zone(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    customer: User,
    burger: Product,
) -> None:
    addis = await insert_address(db_session, customer, OUTSIDE_POINT)
    await add_to_cart(client, headers, burger)

    response = await request_quote(client, headers, addis)

    assert response.status_code == 422
    assert error_code(response) == "ADDRESS_NOT_SERVED"


async def test_merchant_closed(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    shop: tuple[Merchant, Product],
) -> None:
    merchant, burger = shop
    await add_to_cart(client, headers, burger)
    merchant.is_open = False
    await db_session.flush()

    response = await request_quote(client, headers, address)

    assert response.status_code == 409
    assert error_code(response) == "MERCHANT_CLOSED"
    assert response.json()["error"]["details"]["merchant_ids"] == [str(merchant.id)]


async def test_price_changed_is_a_cart_problem(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    await add_to_cart(client, headers, burger)
    burger.price_santim = 27_000
    await db_session.flush()

    response = await request_quote(client, headers, address)

    assert response.status_code == 409
    assert error_code(response) == "CART_HAS_PROBLEMS"
    (item,) = response.json()["error"]["details"]["items"]
    assert item["product_id"] == str(burger.id)
    assert item["problems"] == ["PRICE_CHANGED"]


async def test_out_of_stock_counts_every_line_of_the_product(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    burger.stock_qty = 3
    await db_session.flush()
    await add_to_cart(client, headers, burger, quantity=2)
    await add_to_cart(client, headers, burger, quantity=2, note="no onions")

    response = await request_quote(client, headers, address)

    assert response.status_code == 409
    assert error_code(response) == "CART_HAS_PROBLEMS"
    items = response.json()["error"]["details"]["items"]
    assert [i["problems"] for i in items] == [["OUT_OF_STOCK"], ["OUT_OF_STOCK"]]
    assert items[0]["available_qty"] == 3


async def test_unavailable_product(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    await add_to_cart(client, headers, burger)
    burger.is_available = False
    await db_session.flush()

    response = await request_quote(client, headers, address)

    assert response.status_code == 409
    (item,) = response.json()["error"]["details"]["items"]
    assert item["problems"] == ["PRODUCT_UNAVAILABLE"]


async def test_delivery_too_far(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    customer: User,
    shop: tuple[Merchant, Product],
) -> None:
    merchant, burger = shop
    await set_platform_settings(db_session, max_delivery_distance_km=5)
    far = await insert_address(db_session, customer, FAR_POINT)  # about 5.8 km by road
    await add_to_cart(client, headers, burger)

    response = await request_quote(client, headers, far)

    assert response.status_code == 422
    assert error_code(response) == "DELIVERY_TOO_FAR"
    details = response.json()["error"]["details"]
    assert details["merchant_id"] == str(merchant.id)
    assert details["max_distance_m"] == 5_000
    assert details["distance_m"] > 5_000


async def test_below_minimum_order(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    owner: User,
    address: Address,
    burger: Product,
) -> None:
    merchant, tea = await insert_shop(db_session, owner, name="Tea House", price_santim=1_500)
    await add_to_cart(client, headers, burger)
    await add_to_cart(client, headers, tea, quantity=3)  # 45 ETB, minimum 50 ETB

    response = await request_quote(client, headers, address)

    assert response.status_code == 422
    assert error_code(response) == "BELOW_MIN_ORDER"
    assert response.json()["error"]["details"] == {
        "merchant_id": str(merchant.id),
        "subtotal_santim": 4_500,
        "min_order_santim": 5_000,
    }
