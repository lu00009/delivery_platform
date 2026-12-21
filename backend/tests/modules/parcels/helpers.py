"""Rows and calls shared by the parcel tests."""

import uuid
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.platform_settings.models import PlatformSettings
from app.modules.platform_settings.schemas import ParcelSettingsValues, PlatformSettingsValues
from app.modules.platform_settings.service import parcel_columns, parcel_values
from tests.modules.checkout.helpers import (
    FAR_POINT,
    MERCHANT_POINT,
    NEAR_POINT,
    OUTSIDE_POINT,
    WEDNESDAY_10_00,
    error_code,
)

API = "/api/v1"
QUOTE_URL = f"{API}/parcels/quote"
PARCELS_URL = f"{API}/parcels"
ADMIN_PARCELS_URL = f"{API}/admin/parcels"

# Inside the test zone (see tests.modules.checkout.helpers.ADAMA_RING).
PICKUP_POINT = MERCHANT_POINT
# About 1.1 km from PICKUP_POINT (1.4 km by road): within every size's base distance.
DROPOFF_POINT = NEAR_POINT
# About 4.4 km from PICKUP_POINT (5.8 km by road): beyond the base and the on-foot limit.
FAR_DROPOFF_POINT = FAR_POINT

__all__ = [
    "ADMIN_PARCELS_URL",
    "DROPOFF_POINT",
    "FAR_DROPOFF_POINT",
    "OUTSIDE_POINT",
    "PARCELS_URL",
    "PICKUP_POINT",
    "QUOTE_URL",
    "WEDNESDAY_10_00",
    "error_code",
]


async def set_parcel_settings(
    session: AsyncSession, *, general: dict[str, Any] | None = None, **parcels: Any
) -> PlatformSettings:
    """Insert the next settings version: the current values with ``parcels`` (and
    ``general``) overrides. ``parcels`` keys are ``ParcelSettingsValues`` fields."""
    current = await session.scalar(
        select(PlatformSettings).order_by(PlatformSettings.version.desc()).limit(1)
    )
    assert current is not None
    values = {name: getattr(current, name) for name in PlatformSettingsValues.model_fields}
    values.update(general or {})
    parcel = parcel_values(current).model_dump()
    parcel.update(parcels)
    row = PlatformSettings(
        version=current.version + 1,
        **values,
        **parcel_columns(ParcelSettingsValues.model_validate(parcel)),
    )
    session.add(row)
    await session.flush()
    return row


def point(location: tuple[float, float]) -> dict[str, float]:
    return {"latitude": location[0], "longitude": location[1]}


async def request_quote(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    size: str = "small",
    pickup: tuple[float, float] = PICKUP_POINT,
    dropoff: tuple[float, float] = DROPOFF_POINT,
) -> Response:
    body = {"pickup": point(pickup), "dropoff": point(dropoff), "size": size}
    return await client.post(QUOTE_URL, json=body, headers=headers)


async def quote_id(client: AsyncClient, headers: dict[str, str], **kwargs: Any) -> str:
    response = await request_quote(client, headers, **kwargs)
    assert response.status_code == 200, response.text
    value: str = response.json()["quote_id"]
    return value


def create_body(quote: str, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "quote_id": quote,
        "pickup": {
            "address_text": "Kebele 04, near Adama stadium",
            "landmark": "Green gate",
            "instructions": "Ask for Abebe",
            "contact_name": "Abebe Kebede",
            "contact_phone": "0911000001",
        },
        "dropoff": {
            "address_text": "Bole area, house 7",
            "landmark": None,
            "instructions": None,
            "recipient_name": "Hana Tesfaye",
            "recipient_phone": "0911000002",
        },
        "description": "Two books",
        "declared_value_santim": 50_000,
        "photo_keys": [],
        "prohibited_items_confirmed": True,
    }
    body.update(overrides)
    return body


async def create_parcel(
    client: AsyncClient,
    headers: dict[str, str],
    body: dict[str, Any],
    *,
    key: str | None = None,
) -> Response:
    return await client.post(
        PARCELS_URL,
        json=body,
        headers={**headers, "Idempotency-Key": key or uuid.uuid4().hex},
    )
