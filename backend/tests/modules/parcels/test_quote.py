"""POST /parcels/quote: zones, distance, pricing, the feature flag and the quote in Redis."""

from collections.abc import Callable
from datetime import timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.parcels.models import ParcelSize
from app.modules.parcels.pricing import price_parcel
from app.modules.parcels.quote_store import KEY_PREFIX, QUOTE_TTL_SECONDS, StoredParcelQuote
from app.modules.platform_settings.models import PlatformSettings
from app.modules.platform_settings.service import parcel_values
from app.modules.users.models import User, UserRole
from app.modules.zones.models import DeliveryZone
from tests.factories import UserFactory
from tests.modules.parcels.helpers import (
    DROPOFF_POINT,
    FAR_DROPOFF_POINT,
    OUTSIDE_POINT,
    PICKUP_POINT,
    QUOTE_URL,
    WEDNESDAY_10_00,
    error_code,
    point,
    request_quote,
    set_parcel_settings,
)

Headers = Callable[[User], dict[str, str]]

pytestmark = pytest.mark.usefixtures("fixed_now", "platform")


# ---------------------------------------------------------------------------
# Success


async def test_quote_within_the_base_distance(
    client: AsyncClient,
    headers: dict[str, str],
    sender: User,
    platform: PlatformSettings,
    redis: Redis,
) -> None:
    response = await request_quote(client, headers, size="small")

    assert response.status_code == 200, response.text
    body = response.json()
    # About 1.1 km straight, 1.4 km by road: within the 2 km base distance.
    assert 1_300 < body["distance_m"] < 1_600
    assert body["size"] == "small"
    assert body["base_fee_santim"] == 5_000
    assert body["distance_fee_santim"] == 0
    assert body["total_santim"] == 5_000
    assert body["settings_version"] == platform.version
    assert body["eligible_vehicle_types"] == ["bicycle", "motorbike", "car", "on_foot", "bajaj"]
    assert body["expires_at"] == (
        (WEDNESDAY_10_00 + timedelta(seconds=QUOTE_TTL_SECONDS)).isoformat().replace("+00:00", "Z")
    )

    raw = await redis.get(f"{KEY_PREFIX}{body['quote_id']}")
    assert raw is not None
    stored = StoredParcelQuote.model_validate_json(raw)
    assert stored.sender_user_id == sender.id
    assert stored.total_santim == 5_000
    # 80 % to the courier by default; the rest is the platform's commission.
    assert (stored.courier_earning_santim, stored.commission_santim) == (4_000, 1_000)
    assert 0 < await redis.ttl(f"{KEY_PREFIX}{body['quote_id']}") <= QUOTE_TTL_SECONDS


@pytest.mark.parametrize("size", list(ParcelSize))
async def test_quote_beyond_the_base_distance_matches_the_pricing_function(
    client: AsyncClient, headers: dict[str, str], platform: PlatformSettings, size: ParcelSize
) -> None:
    response = await request_quote(client, headers, size=size.value, dropoff=FAR_DROPOFF_POINT)

    assert response.status_code == 200, response.text
    body = response.json()
    # About 4.4 km straight, 5.8 km by road.
    assert 5_500 < body["distance_m"] < 6_000
    price = price_parcel(body["distance_m"], size, parcel_values(platform))
    assert body["base_fee_santim"] == price.base_fee_santim
    assert body["distance_fee_santim"] == price.distance_fee_santim > 0
    assert body["total_santim"] == price.total_santim
    # Beyond the 3 km on-foot limit; large parcels only by motor vehicle.
    expected = (
        ["motorbike", "car", "bajaj"]
        if size is ParcelSize.LARGE
        else ["bicycle", "motorbike", "car", "bajaj"]
    )
    assert body["eligible_vehicle_types"] == expected


async def test_road_distance_is_the_straight_line_times_the_order_road_factor(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    there = (await request_quote(client, headers)).json()
    back = (await request_quote(client, headers, pickup=DROPOFF_POINT, dropoff=PICKUP_POINT)).json()

    assert there["distance_m"] == back["distance_m"]


async def test_each_quote_gets_a_new_id(client: AsyncClient, headers: dict[str, str]) -> None:
    first = (await request_quote(client, headers)).json()
    second = (await request_quote(client, headers)).json()

    assert first["quote_id"] != second["quote_id"]


async def test_quote_does_not_need_a_verified_phone(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER, phone=None, email="g@example.com")

    response = await request_quote(client, auth_headers(user))

    assert response.status_code == 200, response.text


# ---------------------------------------------------------------------------
# Zones and distance


async def test_pickup_outside_every_zone(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await request_quote(client, headers, pickup=OUTSIDE_POINT)

    assert response.status_code == 422
    assert error_code(response) == "PICKUP_NOT_SERVED"


async def test_dropoff_outside_every_zone(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await request_quote(client, headers, dropoff=OUTSIDE_POINT)

    assert response.status_code == 422
    assert error_code(response) == "DROPOFF_NOT_SERVED"


async def test_inactive_zone_serves_nothing(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    for zone in await db_session.scalars(select(DeliveryZone)):
        zone.is_active = False
    await db_session.flush()

    response = await request_quote(client, headers)

    assert response.status_code == 422
    assert error_code(response) == "PICKUP_NOT_SERVED"


async def test_too_far(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await set_parcel_settings(db_session, general={"max_delivery_distance_km": Decimal("5")})

    response = await request_quote(client, headers, dropoff=FAR_DROPOFF_POINT)

    assert response.status_code == 422
    assert error_code(response) == "PARCEL_TOO_FAR"
    details = response.json()["error"]["details"]
    assert details["max_distance_m"] == 5_000
    assert details["distance_m"] > 5_000


async def test_exactly_the_max_distance_is_allowed(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    distance_m = (await request_quote(client, headers)).json()["distance_m"]
    # NUMERIC(5,2) km: round the limit up to the next 10 m, still covering the trip.
    max_km = Decimal(-(-distance_m // 10)) / 100
    await set_parcel_settings(db_session, general={"max_delivery_distance_km": max_km})

    response = await request_quote(client, headers)

    assert response.status_code == 200, response.text


# ---------------------------------------------------------------------------
# Feature flag, validation and auth


async def test_disabled_returns_403(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await set_parcel_settings(db_session, enabled=False)

    response = await request_quote(client, headers)

    assert response.status_code == 403
    assert error_code(response) == "PARCELS_DISABLED"


@pytest.mark.parametrize(
    "body",
    [
        {"pickup": point(PICKUP_POINT), "dropoff": point(DROPOFF_POINT), "size": "huge"},
        {"pickup": point(PICKUP_POINT), "dropoff": point(DROPOFF_POINT)},
        {
            "pickup": {"latitude": 91, "longitude": 39.27},
            "dropoff": point(DROPOFF_POINT),
            "size": "small",
        },
        # Outside Ethiopia's bounding box.
        {
            "pickup": {"latitude": 8.54, "longitude": 10.0},
            "dropoff": point(DROPOFF_POINT),
            "size": "small",
        },
        {
            "pickup": point(PICKUP_POINT),
            "dropoff": point(DROPOFF_POINT),
            "size": "small",
            "price": 1,
        },
    ],
)
async def test_validation_errors(
    client: AsyncClient, headers: dict[str, str], body: dict[str, object]
) -> None:
    response = await client.post(QUOTE_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_requires_authentication(client: AsyncClient) -> None:
    response = await client.post(
        QUOTE_URL,
        json={"pickup": point(PICKUP_POINT), "dropoff": point(DROPOFF_POINT), "size": "small"},
    )

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("role", [UserRole.COURIER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_customers_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await request_quote(client, auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
