"""Promo codes at checkout: the discount, how it is split, and every limit."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address
from app.modules.catalog.models import Product
from app.modules.merchants.models import Merchant
from app.modules.orders.models import (
    CheckoutGroup,
    CheckoutGroupStatus,
    Order,
    PaymentMethod,
)
from app.modules.promos.models import DiscountType, PromoCode
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.checkout.helpers import (
    WEDNESDAY_10_00,
    add_to_cart,
    error_code,
    insert_address,
    insert_promo,
    insert_shop,
    place,
    quote_id,
    request_quote,
)

Headers = Callable[[User], dict[str, str]]

pytestmark = pytest.mark.usefixtures("fixed_now", "platform")


@pytest.fixture
async def two_shops(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    owner: User,
    shop: tuple[Merchant, Product],
) -> tuple[Merchant, Merchant]:
    """A cart of 300 ETB from Adama Burger House and 100 ETB from Adama Coffee."""
    burger_house, burger = shop
    burger.price_santim = 30_000
    coffee_house, coffee = await insert_shop(
        db_session, owner, name="Adama Coffee", price_santim=10_000
    )
    await add_to_cart(client, headers, burger)
    await add_to_cart(client, headers, coffee)
    return burger_house, coffee_house


async def insert_redemption(
    session: AsyncSession,
    customer: User,
    promo: PromoCode,
    status: CheckoutGroupStatus = CheckoutGroupStatus.PENDING_PAYMENT,
) -> None:
    """A checkout group that used ``promo`` (no orders needed to count)."""
    session.add(
        CheckoutGroup(
            customer_id=customer.id,
            status=status,
            payment_method=PaymentMethod.TELEBIRR,
            total_santim=10_000,
            promo_code_id=promo.id,
            discount_santim=1_000,
        )
    )
    await session.flush()


def discounts(body: dict[str, Any]) -> list[int]:
    return [g["discount_santim"] for g in body["groups"]]


# ---------------------------------------------------------------------------
# The discount


async def test_percent_discount_split_by_subtotal(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    customer: User,
    address: Address,
    two_shops: tuple[Merchant, Merchant],
) -> None:
    promo = await insert_promo(db_session, "WELCOME10")  # 10 %

    quoted = (await request_quote(client, headers, address, "welcome10")).json()

    assert quoted["promo_code"] == "WELCOME10"
    assert quoted["discount_santim"] == 4_000  # 10 % of 400 ETB
    assert discounts(quoted) == [3_000, 1_000]  # 300 : 100
    for group in quoted["groups"]:
        assert group["total_santim"] == (
            group["subtotal_santim"]
            + group["delivery_fee_santim"]
            + group["service_fee_santim"]
            - group["discount_santim"]
        )

    placed = await place(client, headers, quoted["quote_id"])

    assert placed.status_code == 201, placed.text
    body = placed.json()
    assert body["promo_code"] == "WELCOME10"
    assert body["discount_santim"] == 4_000
    assert [o["discount_santim"] for o in body["orders"]] == [3_000, 1_000]
    group = await db_session.scalar(
        select(CheckoutGroup).where(CheckoutGroup.customer_id == customer.id)
    )
    assert group is not None
    assert group.promo_code_id == promo.id
    assert group.discount_santim == 4_000
    # The platform funds the discount: commission is 10 % of the full subtotals.
    orders = list(
        await db_session.scalars(
            select(Order).where(Order.customer_id == customer.id).order_by(Order.created_at)
        )
    )
    assert [o.commission_santim for o in orders] == [3_000, 1_000]


async def test_split_never_loses_a_santim(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    two_shops: tuple[Merchant, Merchant],
) -> None:
    await insert_promo(db_session, "ODD", discount_type=DiscountType.FIXED, discount_value=1_001)

    quoted = (await request_quote(client, headers, address, "ODD")).json()

    assert quoted["discount_santim"] == 1_001
    assert discounts(quoted) == [751, 250]  # 750.75 and 250.25: the larger remainder gets 1


async def test_percent_discount_capped(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    two_shops: tuple[Merchant, Merchant],
) -> None:
    await insert_promo(db_session, "HALF", discount_value=5_000, max_discount_santim=2_000)

    quoted = (await request_quote(client, headers, address, "HALF")).json()

    assert quoted["discount_santim"] == 2_000
    assert discounts(quoted) == [1_500, 500]


async def test_fixed_discount_never_exceeds_the_subtotal(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    await insert_promo(
        db_session, "BIG", discount_type=DiscountType.FIXED, discount_value=1_000_000
    )
    await add_to_cart(client, headers, burger)

    quoted = (await request_quote(client, headers, address, "BIG")).json()

    (group,) = quoted["groups"]
    assert group["discount_santim"] == group["subtotal_santim"] == 25_000
    assert group["total_santim"] == group["delivery_fee_santim"] + group["service_fee_santim"]
    assert (await place(client, headers, quoted["quote_id"])).status_code == 201


# ---------------------------------------------------------------------------
# Validity


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"is_active": False}, "inactive"),
        ({"valid_from": WEDNESDAY_10_00 + timedelta(seconds=1)}, "not_started"),
        (
            {
                "valid_from": datetime(2026, 1, 1, tzinfo=UTC),
                "valid_to": WEDNESDAY_10_00,  # the end is exclusive
            },
            "expired",
        ),
    ],
)
async def test_code_not_valid_now(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
    fields: dict[str, Any],
    reason: str,
) -> None:
    await insert_promo(db_session, "SOMETIMES", **fields)
    await add_to_cart(client, headers, burger)

    response = await request_quote(client, headers, address, "SOMETIMES")

    assert response.status_code == 422
    assert error_code(response) == "PROMO_CODE_INVALID"
    assert response.json()["error"]["details"] == {"reason": reason}


async def test_unknown_code(
    client: AsyncClient, headers: dict[str, str], address: Address, burger: Product
) -> None:
    await add_to_cart(client, headers, burger)
    response = await request_quote(client, headers, address, "NOPE")
    assert response.status_code == 422
    assert response.json()["error"]["details"] == {"reason": "not_found"}


async def test_minimum_subtotal(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    await insert_promo(db_session, "BIGSPENDER", min_subtotal_santim=50_000)
    await add_to_cart(client, headers, burger)  # 250 ETB

    response = await request_quote(client, headers, address, "BIGSPENDER")

    assert response.status_code == 422
    assert error_code(response) == "PROMO_MIN_SUBTOTAL_NOT_MET"
    assert response.json()["error"]["details"] == {"min_subtotal_santim": 50_000}

    await add_to_cart(client, headers, burger)  # 500 ETB: exactly the minimum
    assert (await request_quote(client, headers, address, "BIGSPENDER")).status_code == 200


# ---------------------------------------------------------------------------
# Limits


async def test_usage_limit(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    user_factory: UserFactory,
    address: Address,
    burger: Product,
) -> None:
    promo = await insert_promo(db_session, "FIRST2", usage_limit=2)
    others = [await user_factory(role=UserRole.CUSTOMER) for _ in range(2)]
    await insert_redemption(db_session, others[0], promo)
    await add_to_cart(client, headers, burger)

    # One use left.
    assert (await request_quote(client, headers, address, "FIRST2")).status_code == 200

    await insert_redemption(db_session, others[1], promo)
    response = await request_quote(client, headers, address, "FIRST2")

    assert response.status_code == 409
    assert error_code(response) == "PROMO_USAGE_LIMIT_REACHED"


async def test_cancelled_checkouts_do_not_count(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    user_factory: UserFactory,
    address: Address,
    burger: Product,
) -> None:
    promo = await insert_promo(db_session, "ONCE", usage_limit=1)
    other = await user_factory(role=UserRole.CUSTOMER)
    await insert_redemption(db_session, other, promo, CheckoutGroupStatus.CANCELLED)
    await add_to_cart(client, headers, burger)

    assert (await request_quote(client, headers, address, "ONCE")).status_code == 200


async def test_per_user_limit(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Headers,
    address: Address,
    burger: Product,
) -> None:
    await insert_promo(db_session, "ONEEACH", per_user_limit=1)
    await add_to_cart(client, headers, burger)
    first = await place(client, headers, await quote_id(client, headers, address, "ONEEACH"))
    assert first.status_code == 201, first.text
    await add_to_cart(client, headers, burger)

    mine = await request_quote(client, headers, address, "ONEEACH")

    assert mine.status_code == 409
    assert error_code(mine) == "PROMO_PER_USER_LIMIT_REACHED"
    assert mine.json()["error"]["details"] == {"per_user_limit": 1}

    # Another customer can still use it.
    other = await user_factory(role=UserRole.CUSTOMER)
    other_headers = auth_headers(other)
    await add_to_cart(client, other_headers, burger)
    other_address = await insert_address(db_session, other)
    assert (await request_quote(client, other_headers, other_address, "ONEEACH")).status_code == 200


async def test_limit_reached_between_quote_and_place(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    user_factory: UserFactory,
    address: Address,
    burger: Product,
) -> None:
    promo = await insert_promo(db_session, "LAST", usage_limit=1)
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address, "LAST")
    await insert_redemption(db_session, await user_factory(role=UserRole.CUSTOMER), promo)

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "PROMO_USAGE_LIMIT_REACHED"


async def test_code_deactivated_between_quote_and_place(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    promo = await insert_promo(db_session, "FLASH")
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address, "FLASH")
    promo.is_active = False
    await db_session.flush()

    response = await place(client, headers, quote)

    assert response.status_code == 422
    assert error_code(response) == "PROMO_CODE_INVALID"


async def test_code_deleted_between_quote_and_place(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    promo = await insert_promo(db_session, "GONE")
    await add_to_cart(client, headers, burger)
    quote = await quote_id(client, headers, address, "GONE")
    await db_session.delete(promo)
    await db_session.flush()

    response = await place(client, headers, quote)

    assert response.status_code == 409
    assert error_code(response) == "QUOTE_CHANGED"


async def test_quote_without_code_is_unaffected_by_codes(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    address: Address,
    burger: Product,
) -> None:
    await insert_promo(db_session, "UNUSED", per_user_limit=1)
    await add_to_cart(client, headers, burger)
    body = (await request_quote(client, headers, address)).json()
    assert body["discount_santim"] == 0
    assert body["promo_code"] is None
    assert uuid.UUID(body["quote_id"])
