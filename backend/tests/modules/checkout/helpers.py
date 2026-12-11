"""Rows and calls shared by the checkout tests."""

import uuid
from datetime import UTC, datetime, time
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address, AddressLabel
from app.modules.addresses.repository import point
from app.modules.catalog.models import Product
from app.modules.merchants.models import Merchant
from app.modules.platform_settings.models import PlatformSettings
from app.modules.platform_settings.schemas import PlatformSettingsValues
from app.modules.promos.models import DiscountType, PromoCode
from app.modules.users.models import User
from app.modules.zones import repository as zones_repository
from app.modules.zones.models import DeliveryZone
from tests.modules.catalog.helpers import (
    API,
    insert_merchant,
    insert_product,
    insert_section,
)

QUOTE_URL = f"{API}/checkout/quote"
PLACE_URL = f"{API}/checkout/place"
CART_URL = f"{API}/cart"
CART_ITEMS_URL = f"{CART_URL}/items"
ADMIN_PROMOS_URL = f"{API}/admin/promo-codes"

# The service fee the ``platform`` fixture sets, per order.
SERVICE_FEE = 500

# Wednesday 9 December 2026, 10:00 in Adama (UTC+3).
WEDNESDAY_10_00 = datetime(2026, 12, 9, 7, 0, tzinfo=UTC)
ALL_DAY: dict[int, tuple[time, time] | None] = dict.fromkeys(range(7), (time(0, 0), time(23, 59)))

# Around central Adama, [longitude, latitude].
ADAMA_RING = [[39.20, 8.48], [39.34, 8.48], [39.34, 8.60], [39.20, 8.60], [39.20, 8.48]]
MERCHANT_POINT = (8.5400, 39.2700)
# About 1.1 km north of MERCHANT_POINT: within the base distance (2 km road).
NEAR_POINT = (8.5500, 39.2700)
# About 4.4 km north of MERCHANT_POINT, still inside the zone.
FAR_POINT = (8.5800, 39.2700)
# Addis Ababa: no zone.
OUTSIDE_POINT = (9.0300, 38.7400)


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


async def insert_zone(session: AsyncSession, *, is_active: bool = True) -> DeliveryZone:
    wkt = zones_repository.polygon_wkt([[(lng, lat) for lng, lat in ADAMA_RING]])
    zone = DeliveryZone(
        name=f"Adama {uuid.uuid4().hex[:8]}",
        polygon=zones_repository.polygon_element(wkt),
        is_active=is_active,
    )
    return await zones_repository.add(session, zone)


async def insert_address(
    session: AsyncSession,
    user: User,
    location: tuple[float, float] = NEAR_POINT,
    **fields: Any,
) -> Address:
    values: dict[str, Any] = {
        "label": AddressLabel.HOME,
        "address_text": "Bole road, house 12",
        "landmark": "Next to the blue kiosk",
        "instructions": "Call at the gate",
    }
    values.update(fields)
    address = Address(user_id=user.id, location=point(*location), **values)
    session.add(address)
    await session.flush()
    await session.refresh(address)
    return address


async def set_platform_settings(session: AsyncSession, **overrides: Any) -> PlatformSettings:
    """Insert the next settings version: the current values with ``overrides``."""
    current = await session.scalar(
        select(PlatformSettings).order_by(PlatformSettings.version.desc()).limit(1)
    )
    assert current is not None
    values = {name: getattr(current, name) for name in PlatformSettingsValues.model_fields}
    values.update(overrides)
    row = PlatformSettings(version=current.version + 1, **values)
    session.add(row)
    await session.flush()
    return row


async def insert_shop(
    session: AsyncSession,
    owner: User,
    *,
    name: str = "Adama Burger House",
    location: tuple[float, float] = MERCHANT_POINT,
    price_santim: int = 25_000,
    stock_qty: int | None = None,
    **merchant_fields: Any,
) -> tuple[Merchant, Product]:
    """An approved merchant open all week with one product."""
    merchant = await insert_merchant(
        session, owner, name=name, latitude=location[0], longitude=location[1], hours=ALL_DAY
    )
    for field, value in merchant_fields.items():  # e.g. commission_rate_bps
        setattr(merchant, field, value)
    section = await insert_section(session, merchant)
    product = await insert_product(
        session, section, name=f"{name} special", price_santim=price_santim, stock_qty=stock_qty
    )
    return merchant, product


async def insert_promo(session: AsyncSession, code: str = "WELCOME10", **fields: Any) -> PromoCode:
    values: dict[str, Any] = {
        "discount_type": DiscountType.PERCENT,
        "discount_value": 1_000,  # 10 %
        "valid_from": datetime(2026, 1, 1, tzinfo=UTC),
    }
    values.update(fields)
    promo = PromoCode(code=code, **values)
    session.add(promo)
    await session.flush()
    return promo


async def add_to_cart(
    client: AsyncClient,
    headers: dict[str, str],
    product: Product,
    quantity: int = 1,
    **fields: Any,
) -> None:
    body: dict[str, Any] = {"product_id": str(product.id), "quantity": quantity, **fields}
    response = await client.post(CART_ITEMS_URL, json=body, headers=headers)
    assert response.status_code == 201, response.text


async def request_quote(
    client: AsyncClient,
    headers: dict[str, str],
    address: Address,
    promo_code: str | None = None,
) -> Response:
    body: dict[str, Any] = {"address_id": str(address.id)}
    if promo_code is not None:
        body["promo_code"] = promo_code
    return await client.post(QUOTE_URL, json=body, headers=headers)


async def quote_id(
    client: AsyncClient, headers: dict[str, str], address: Address, promo_code: str | None = None
) -> str:
    response = await request_quote(client, headers, address, promo_code)
    assert response.status_code == 200, response.text
    value: str = response.json()["quote_id"]
    return value


async def place(
    client: AsyncClient,
    headers: dict[str, str],
    quote: str,
    *,
    key: str | None = None,
    payment_method: str = "telebirr",
) -> Response:
    return await client.post(
        PLACE_URL,
        json={"quote_id": quote, "payment_method": payment_method},
        headers={**headers, "Idempotency-Key": key or uuid.uuid4().hex},
    )
