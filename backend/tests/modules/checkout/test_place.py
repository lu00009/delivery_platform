"""POST /checkout/place: orders, snapshots, stock, idempotency and quote rules.

Concurrent calls are in ``test_concurrency.py``.
"""

import copy
import re
import uuid
from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address
from app.modules.browse.router import utc_now
from app.modules.cart.models import Cart, CartStatus
from app.modules.catalog.icons import IconKey
from app.modules.catalog.models import Product, ProductOption
from app.modules.checkout.quote_store import KEY_PREFIX
from app.modules.idempotency.models import IdempotencyKey
from app.modules.merchants.models import Merchant, MerchantCategory, MerchantCategorySetting
from app.modules.orders.models import CheckoutGroup, Order, OrderItem
from app.modules.platform_settings.models import PlatformSettings
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import (
    API,
    insert_option_group,
    insert_product,
    insert_section,
)
from tests.modules.checkout.helpers import (
    CART_URL,
    PLACE_URL,
    SERVICE_FEE,
    WEDNESDAY_10_00,
    add_to_cart,
    error_code,
    insert_address,
    insert_shop,
    place,
    quote_id,
    request_quote,
    set_platform_settings,
)

Headers = Callable[[User], dict[str, str]]

pytestmark = pytest.mark.usefixtures("fixed_now", "platform")

SHORT_CODE = re.compile(r"^AD-[23456789ABCDEFGHJKMNPQRSTWXYZ]{5}$")


async def count(session: AsyncSession, model: type[object]) -> int:
    return await session.scalar(select(func.count()).select_from(model)) or 0


async def orders_of(session: AsyncSession, customer: User) -> list[Order]:
    result = await session.scalars(
        select(Order)
        .where(Order.customer_id == customer.id)
        .order_by(Order.created_at, Order.id)
        .execution_options(populate_existing=True)
    )
    return list(result)


# ---------------------------------------------------------------------------
# Success


async def test_place_creates_one_order_per_merchant(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    customer: User,
    owner: User,
    address: Address,
    shop: tuple[Merchant, Product],
    platform: PlatformSettings,
) -> None:
    burger_house, burger = shop
    pizzeria, _ = await insert_shop(
        db_session, owner, name="Pizzeria", commission_rate_bps=1_250, prep_time_default_min=35
    )
    section = await insert_section(db_session, pizzeria, name="Pizza")
    pizza = await insert_product(db_session, section, name="Margherita", price_santim=20_000)
    await insert_option_group(db_session, pizza, "Size")
    large = await db_session.scalar(select(ProductOption).where(ProductOption.name == "Large"))
    assert large is not None
    await add_to_cart(client, headers, burger, quantity=2, note="no onions")
    await add_to_cart(client, headers, pizza, option_ids=[str(large.id)])
    quoted = (await request_quote(client, headers, address)).json()

    response = await place(client, headers, quoted["quote_id"])

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending_payment"
    assert body["payment_method"] == "telebirr"
    assert body["total_santim"] == quoted["total_santim"]
    assert body["discount_santim"] == 0
    assert body["promo_code"] is None
    burger_order, pizza_order = body["orders"]
    for order, group in zip(body["orders"], quoted["groups"], strict=True):
        assert SHORT_CODE.match(order["short_code"])
        assert order["status"] == "pending_payment"
        assert order["merchant_id"] == group["merchant_id"]
        for name in (
            "subtotal_santim",
            "delivery_fee_santim",
            "service_fee_santim",
            "discount_santim",
            "total_santim",
        ):
            assert order[name] == group[name], name
        assert order["delivery_address"] == {
            "latitude": pytest.approx(address.latitude),
            "longitude": pytest.approx(address.longitude),
            "address_text": address.address_text,
            "landmark": address.landmark,
            "instructions": address.instructions,
            "contact_phone": customer.phone,
        }
    assert burger_order["short_code"] != pizza_order["short_code"]
    (burger_line,) = burger_order["items"]
    assert burger_line | {"id": None} == {
        "id": None,
        "product_id": str(burger.id),
        "product_name": burger.name,
        "icon_key": "burger",
        "options": [],
        "unit_price_santim": 25_000,
        "quantity": 2,
        "line_total_santim": 50_000,
        "note": "no onions",
    }
    (pizza_line,) = pizza_order["items"]
    assert pizza_line["options"] == [
        {
            "option_id": str(large.id),
            "group_name": "Size",
            "name": "Large",
            "price_delta_santim": 5_000,
        }
    ]
    assert pizza_line["unit_price_santim"] == 25_000

    # Stored: one group, two orders with the money fields customers do not see.
    group_row = await db_session.scalar(
        select(CheckoutGroup).where(CheckoutGroup.id == uuid.UUID(body["checkout_group_id"]))
    )
    assert group_row is not None
    assert group_row.customer_id == customer.id
    assert group_row.total_santim == quoted["total_santim"]
    first, second = await orders_of(db_session, customer)
    assert first.merchant_id == burger_house.id
    assert first.commission_santim == 5_000  # 10 % (platform default) of 500 ETB
    assert first.courier_earning_santim == 3_200  # 80 % of the 40 ETB delivery fee
    assert first.merchant_prep_min == burger_house.prep_time_default_min
    assert second.commission_santim == 3_125  # the merchant's own 12.5 % of 250 ETB
    assert second.merchant_prep_min == 35
    for order in (first, second):
        assert order.service_fee_santim == SERVICE_FEE
        assert order.settings_version == platform.version
        assert order.contact_phone == customer.phone
        assert order.courier_id is None
        assert order.delivery_otp_hash is None
        assert order.cancel_reason is None
        assert order.version == 1

    # The cart is checked out; a new one starts empty.
    cart = await db_session.scalar(
        select(Cart).where(Cart.user_id == customer.id).execution_options(populate_existing=True)
    )
    assert cart is not None
    assert cart.status == CartStatus.CHECKED_OUT
    assert (await client.get("/api/v1/cart", headers=headers)).json()["merchants"] == []


async def test_tracked_stock_is_decremented(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    burger.stock_qty = 5
    untracked = await insert_product(
        db_session,
        await insert_section(db_session, await db_session.get_one(Merchant, burger.merchant_id)),
        name="Fries",
        price_santim=6_000,
    )
    await db_session.flush()
    await add_to_cart(client, headers, burger, quantity=2)
    await add_to_cart(client, headers, burger, quantity=1, note="well done")
    await add_to_cart(client, headers, untracked)

    response = await place(client, headers, await quote_id(client, headers, address))

    assert response.status_code == 201, response.text
    await db_session.refresh(burger)
    await db_session.refresh(untracked)
    assert burger.stock_qty == 2
    assert untracked.stock_qty is None


async def test_order_never_depends_on_the_product_row(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    customer: User,
    address: Address,
    burger: Product,
) -> None:
    await add_to_cart(client, headers, burger)
    assert (
        await place(client, headers, await quote_id(client, headers, address))
    ).status_code == 201

    await db_session.delete(burger)
    await db_session.flush()

    (order,) = await orders_of(db_session, customer)
    item = await db_session.scalar(
        select(OrderItem)
        .where(OrderItem.order_id == order.id)
        .execution_options(populate_existing=True)
    )
    assert item is not None
    assert item.product_id is None
    assert item.product_name == "Adama Burger House special"
    assert item.unit_price_santim == 25_000
    assert order.subtotal_santim == 25_000


async def test_an_order_keeps_its_icon_when_the_product_changes(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    shop: tuple[Merchant, Product],
) -> None:
    _, burger = shop
    burger.name = "Classic Burger"
    await db_session.flush()
    await add_to_cart(client, headers, burger)
    cart = (await client.get(CART_URL, headers=headers)).json()
    assert cart["merchants"][0]["items"][0]["icon_key"] == "burger"
    placed = await place(client, headers, await quote_id(client, headers, address))
    (order,) = placed.json()["orders"]
    assert order["items"][0]["icon_key"] == "burger"

    burger.name = "Classic Pizza"
    burger.icon_key = IconKey.PASTA
    await db_session.flush()

    detail = await client.get(f"{API}/orders/{order['id']}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["items"][0]["icon_key"] == "burger"


async def test_an_order_stores_the_merchants_chosen_icon(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    burger.icon_key = IconKey.SANDWICH
    await db_session.flush()
    await add_to_cart(client, headers, burger)

    placed = await place(client, headers, await quote_id(client, headers, address))

    assert placed.json()["orders"][0]["items"][0]["icon_key"] == "sandwich"
    assert await db_session.scalar(select(OrderItem.icon_key)) is IconKey.SANDWICH


async def test_a_response_stored_before_icons_existed_is_still_replayed(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    first = await place(client, headers, quote, key="before-icons")
    assert first.status_code == 201, first.text
    row = await db_session.scalar(
        select(IdempotencyKey).where(IdempotencyKey.key == "before-icons")
    )
    assert row is not None and row.response_body is not None
    old = copy.deepcopy(row.response_body)
    del old["orders"][0]["items"][0]["icon_key"]
    row.response_body = old
    await db_session.flush()

    again = await place(client, headers, quote, key="before-icons")

    assert again.status_code == 201, again.text
    assert again.json()["orders"][0]["items"][0]["icon_key"] == "item-default"


async def test_another_place_after_success_finds_the_cart_empty(
    client: AsyncClient, headers: dict[str, str], address: Address, burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    assert (await place(client, headers, quote)).status_code == 201

    response = await place(client, headers, quote)  # a new key

    assert response.status_code == 409
    assert error_code(response) == "CART_EMPTY"


# ---------------------------------------------------------------------------
# Idempotency


async def test_same_key_returns_the_same_response(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    burger.stock_qty = 10
    await db_session.flush()
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)

    first = await place(client, headers, quote, key="retry-me")
    second = await place(client, headers, quote, key="retry-me")

    assert first.status_code == second.status_code == 201
    assert second.json() == first.json()
    assert await count(db_session, CheckoutGroup) == 1
    assert await count(db_session, Order) == 1
    await db_session.refresh(burger)
    assert burger.stock_qty == 9
    key = await db_session.scalar(select(IdempotencyKey).where(IdempotencyKey.key == "retry-me"))
    assert key is not None
    assert key.scope == "checkout.place"
    assert key.response_status == 201
    assert key.expires_at == WEDNESDAY_10_00 + timedelta(hours=24)  # the request's clock


async def test_same_key_with_another_body_is_a_conflict(
    client: AsyncClient, headers: dict[str, str], address: Address, burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    assert (await place(client, headers, quote, key="k1")).status_code == 201

    response = await place(client, headers, quote, key="k1", payment_method="chapa")

    assert response.status_code == 409
    assert error_code(response) == "IDEMPOTENCY_KEY_REUSED"


async def test_a_failed_place_does_not_use_up_the_key(
    client: AsyncClient, headers: dict[str, str], address: Address, burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    failed = await place(client, headers, str(uuid.uuid4()), key="k2")
    assert error_code(failed) == "QUOTE_EXPIRED"

    response = await place(client, headers, await quote_id(client, headers, address), key="k2")

    assert response.status_code == 201, response.text


async def test_keys_are_per_customer(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Headers,
    headers: dict[str, str],
    address: Address,
    burger: Product,
) -> None:
    other = await user_factory(role=UserRole.CUSTOMER)
    other_headers = auth_headers(other)
    other_address = await insert_address(db_session, other)
    await add_to_cart(client, headers, burger)
    await add_to_cart(client, other_headers, burger)

    mine = await place(client, headers, await quote_id(client, headers, address), key="same")
    theirs = await place(
        client, other_headers, await quote_id(client, other_headers, other_address), key="same"
    )

    assert mine.status_code == theirs.status_code == 201
    assert mine.json()["checkout_group_id"] != theirs.json()["checkout_group_id"]


# ---------------------------------------------------------------------------
# Validation, authentication and roles


async def test_idempotency_key_is_required(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(
        PLACE_URL,
        json={"quote_id": str(uuid.uuid4()), "payment_method": "telebirr"},
        headers=headers,
    )
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
    assert ["header", "Idempotency-Key"] in [
        e["loc"] for e in response.json()["error"]["details"]["errors"]
    ]


@pytest.mark.parametrize(
    "body",
    [
        {"payment_method": "telebirr"},
        {"quote_id": str(uuid.uuid4())},
        # No cash on delivery.
        {"quote_id": str(uuid.uuid4()), "payment_method": "cash"},
        {"quote_id": str(uuid.uuid4()), "payment_method": "telebirr", "total_santim": 1},
    ],
)
async def test_validation_errors(
    client: AsyncClient, headers: dict[str, str], body: dict[str, object]
) -> None:
    response = await client.post(PLACE_URL, json=body, headers={**headers, "Idempotency-Key": "k"})
    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_requires_authentication(client: AsyncClient) -> None:
    response = await client.post(
        PLACE_URL,
        json={"quote_id": str(uuid.uuid4()), "payment_method": "telebirr"},
        headers={"Idempotency-Key": "k"},
    )
    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("role", [UserRole.COURIER, UserRole.MERCHANT_STAFF, UserRole.ADMIN])
async def test_other_roles_are_forbidden(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)
    response = await place(client, auth_headers(user), str(uuid.uuid4()))
    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# Quote rules


async def test_unknown_quote(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await place(client, headers, str(uuid.uuid4()))
    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"


async def test_quote_expired_after_ten_minutes(
    app: FastAPI, client: AsyncClient, headers: dict[str, str], address: Address, burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    app.dependency_overrides[utc_now] = lambda: WEDNESDAY_10_00 + timedelta(minutes=10)

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"


async def test_quote_gone_from_redis(
    client: AsyncClient,
    headers: dict[str, str],
    redis: Redis,
    address: Address,
    burger: Product,
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    await redis.delete(KEY_PREFIX + quote)  # what the 10-minute TTL does

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"


async def test_quote_of_another_customer(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Headers,
    headers: dict[str, str],
    burger: Product,
) -> None:
    other = await user_factory(role=UserRole.CUSTOMER)
    other_headers = auth_headers(other)
    await add_to_cart(client, other_headers, burger)
    theirs = await quote_id(client, other_headers, await insert_address(db_session, other))
    await add_to_cart(client, headers, burger)

    response = await place(client, headers, theirs)

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_EXPIRED"


async def test_cart_changed_since_the_quote(
    client: AsyncClient, headers: dict[str, str], address: Address, burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    await add_to_cart(client, headers, burger)  # quantity 2 now

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_CHANGED"


async def test_settings_changed_since_the_quote(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    redis: Redis,
    address: Address,
    burger: Product,
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    await set_platform_settings(db_session, delivery_base_fee_santim=5_000)
    await redis.delete("platform_settings:current")  # what PUT /admin/settings does

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_CHANGED"


async def test_address_moved_since_the_quote(
    client: AsyncClient,
    headers: dict[str, str],
    address: Address,
    burger: Product,
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    moved = await client.patch(
        f"/api/v1/me/addresses/{address.id}",
        json={"latitude": 8.5450, "longitude": 39.2750},
        headers=headers,
    )
    assert moved.status_code == 200, moved.text

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_CHANGED"


async def test_product_unavailable_since_the_quote(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    burger.is_available = False
    await db_session.flush()

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "CART_HAS_PROBLEMS"
    assert await count(db_session, CheckoutGroup) == 0


async def test_merchant_closed_since_the_quote(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    shop: tuple[Merchant, Product],
) -> None:
    merchant, burger = shop
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    merchant.is_open = False
    await db_session.flush()

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "MERCHANT_CLOSED"


async def test_category_switched_off_since_the_quote(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    shop: tuple[Merchant, Product],
) -> None:
    _, burger = shop
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address)
    db_session.add(MerchantCategorySetting(category=MerchantCategory.FOOD, is_active=False))
    await db_session.flush()

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "MERCHANT_CLOSED"
    assert await count(db_session, CheckoutGroup) == 0
