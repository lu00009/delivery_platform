"""PUT /admin/settings/parcels, and parcel settings kept across both save paths."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.platform_settings import cache
from app.modules.platform_settings.models import PARCEL_DEFAULT_VALUES, PlatformSettings
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.platform_settings.test_settings import settings_body

URL = "/api/v1/admin/settings"
PARCELS_URL = f"{URL}/parcels"

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


def size(base: int, km: float, per_km: int, cap: int) -> dict[str, Any]:
    return {"base_fee_santim": base, "base_km": km, "per_km_santim": per_km, "max_fee_santim": cap}


def parcel_body(**overrides: Any) -> dict[str, Any]:
    """The migration's defaults, as the API writes them."""
    body: dict[str, Any] = {
        "enabled": False,
        "sizes": {
            "envelope": size(4_000, 2.0, 1_000, 20_000),
            "small": size(5_000, 2.0, 1_200, 25_000),
            "medium": size(7_000, 2.0, 1_500, 35_000),
            "large": size(10_000, 2.0, 2_000, 50_000),
        },
        "free_wait_min": 10,
        "wait_fee_per_min_santim": 200,
        "cancellation_fee_santim": 3_000,
        "return_fee_bps": 5_000,
        "max_declared_value_santim": 500_000,
        "courier_share_bps": 8_000,
    }
    body.update(overrides)
    return body


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


async def version_count(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(PlatformSettings)) or 0


async def test_defaults_are_parcels_off(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(URL, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["parcels"] == parcel_body()


async def test_migration_defaults_match_the_model_defaults(db_session: AsyncSession) -> None:
    row = await db_session.scalar(select(PlatformSettings).where(PlatformSettings.version == 1))

    assert row is not None
    assert {name: getattr(row, name) for name in PARCEL_DEFAULT_VALUES} == PARCEL_DEFAULT_VALUES


async def test_put_parcels_creates_an_audited_version_and_keeps_the_rest(
    client: AsyncClient,
    headers: dict[str, str],
    admin: User,
    db_session: AsyncSession,
    redis: Redis,
) -> None:
    before = (await client.get(URL, headers=headers)).json()
    sizes = parcel_body()["sizes"]
    sizes["large"] = size(12_000, 1.5, 2_500, 60_000)
    body = parcel_body(enabled=True, sizes=sizes, courier_share_bps=7_500)

    response = await client.put(PARCELS_URL, json=body, headers=headers)

    assert response.status_code == 200, response.text
    out = response.json()
    assert out["version"] == before["version"] + 1
    assert out["created_by_user_id"] == str(admin.id)
    assert out["parcels"] == body
    # Everything else is carried over.
    assert {k: out[k] for k in settings_body()} == {k: before[k] for k in settings_body()}

    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.entity_id == uuid.UUID(out["id"]))
    )
    assert audit is not None
    assert audit.action == "platform_settings.update"
    assert audit.before is not None and audit.after is not None
    assert audit.before["parcels"]["enabled"] is False
    assert audit.after["parcels"]["enabled"] is True
    assert audit.after["parcels"]["courier_share_bps"] == 7_500
    # The cache now serves the new version.
    assert await cache.read(redis) is None


async def test_put_parcels_with_the_values_in_force_changes_nothing(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    count = await version_count(db_session)

    response = await client.put(PARCELS_URL, json=parcel_body(), headers=headers)

    assert response.status_code == 200, response.text
    assert await version_count(db_session) == count


async def test_put_general_settings_keeps_the_parcel_settings(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    enabled = parcel_body(enabled=True, cancellation_fee_santim=4_000)
    await client.put(PARCELS_URL, json=enabled, headers=headers)

    response = await client.put(URL, json=settings_body(commission_rate_bps=1_200), headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["commission_rate_bps"] == 1_200
    assert response.json()["parcels"] == enabled


async def test_the_general_put_body_is_unchanged(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    # Existing clients send no "parcels"; sending it to the general endpoint is refused.
    body = {**settings_body(), "parcels": parcel_body()}

    response = await client.put(URL, json=body, headers=headers)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "overrides",
    [
        {"courier_share_bps": 10_001},
        {"return_fee_bps": -1},
        {"max_declared_value_santim": 10_000_001},
        {"free_wait_min": 121},
        {"on_foot_max_km": 3.0},  # removed: couriers on foot no longer exist
        {"enabled": None},
        {"surprise": 1},
        {
            "sizes": {
                **parcel_body()["sizes"],
                "small": size(5_000, 2.0, 1_200, 4_999),  # cap below the base fee
            }
        },
        {"sizes": {"envelope": size(4_000, 2.0, 1_000, 20_000)}},  # sizes missing
    ],
)
async def test_put_parcels_validation(
    client: AsyncClient, headers: dict[str, str], overrides: dict[str, Any]
) -> None:
    response = await client.put(PARCELS_URL, json=parcel_body(**overrides), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_put_parcels_requires_authentication(client: AsyncClient) -> None:
    response = await client.put(PARCELS_URL, json=parcel_body())

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER])
async def test_put_parcels_is_admin_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.put(PARCELS_URL, json=parcel_body(), headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
