"""GET/PUT /admin/settings, versioning, audit and the Redis cache."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import BackgroundTasks
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.dependencies import AdminActor
from app.modules.audit.models import AuditLog
from app.modules.platform_settings import cache, service
from app.modules.platform_settings.models import DEFAULT_VALUES, PlatformSettings
from app.modules.platform_settings.schemas import PlatformSettingsValues
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory

URL = "/api/v1/admin/settings"

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


def settings_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "commission_rate_bps": 1000,
        "delivery_base_fee_santim": 4000,
        "delivery_base_km": 2.0,
        "delivery_per_km_santim": 1000,
        "delivery_max_fee_santim": 20000,
        "service_fee_santim": 0,
        "courier_share_bps": 8000,
        "merchant_accept_timeout_sec": 300,
        "courier_offer_timeout_sec": 45,
        "max_delivery_distance_km": 15,
        "min_order_santim": 5000,
        "allow_prescription_products": False,
    }
    body.update(overrides)
    return body


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


async def version_count(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(PlatformSettings)) or 0


# ---------------------------------------------------------------------------
# GET


async def test_get_returns_the_initial_defaults(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.get(URL, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["version"] == 1
    assert body["created_by_user_id"] is None
    assert {k: body[k] for k in settings_body()} == settings_body()
    # Kilometres are JSON numbers, not decimal strings.
    assert body["delivery_base_km"] == 2.0 and isinstance(body["delivery_base_km"], float)


async def test_migration_defaults_match_the_model_defaults(db_session: AsyncSession) -> None:
    row = await db_session.scalar(select(PlatformSettings).where(PlatformSettings.version == 1))

    assert row is not None
    assert {name: getattr(row, name) for name in DEFAULT_VALUES} == DEFAULT_VALUES


async def test_get_requires_authentication(client: AsyncClient) -> None:
    response = await client.get(URL)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.COURIER])
async def test_get_is_admin_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(URL, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# PUT


async def test_put_creates_a_new_version_and_is_audited(
    client: AsyncClient, headers: dict[str, str], admin: User, db_session: AsyncSession
) -> None:
    body = settings_body(commission_rate_bps=1500, delivery_base_km=2.5)

    response = await client.put(URL, json=body, headers=headers)

    assert response.status_code == 200, response.text
    out = response.json()
    assert out["version"] == 2
    assert out["commission_rate_bps"] == 1500
    assert out["delivery_base_km"] == 2.5
    assert out["created_by_user_id"] == str(admin.id)
    # The old version is kept: orders priced with it will reference it.
    assert await version_count(db_session) == 2
    current = await client.get(URL, headers=headers)
    assert current.json()["version"] == 2

    audit = await db_session.scalar(
        select(AuditLog).where(AuditLog.entity_id == uuid.UUID(out["id"]))
    )
    assert audit is not None
    assert audit.action == "platform_settings.update"
    assert audit.entity_type == "platform_settings"
    assert audit.actor_user_id == admin.id
    assert audit.before is not None and audit.after is not None
    assert audit.before["version"] == 1 and audit.after["version"] == 2
    assert audit.before["commission_rate_bps"] == 1000
    assert audit.after["commission_rate_bps"] == 1500
    assert audit.after["delivery_base_km"] == 2.5


async def test_each_put_adds_the_next_version(client: AsyncClient, headers: dict[str, str]) -> None:
    first = await client.put(URL, json=settings_body(service_fee_santim=500), headers=headers)
    second = await client.put(URL, json=settings_body(service_fee_santim=700), headers=headers)

    assert (first.json()["version"], second.json()["version"]) == (2, 3)


async def test_put_with_unchanged_values_creates_no_version(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    response = await client.put(URL, json=settings_body(), headers=headers)

    assert response.status_code == 200
    assert response.json()["version"] == 1
    assert await version_count(db_session) == 1
    audits = await db_session.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(AuditLog.entity_type == "platform_settings")
    )
    assert audits == 0


@pytest.mark.parametrize(
    "overrides",
    [
        {"commission_rate_bps": 5001},
        {"commission_rate_bps": -1},
        {"courier_share_bps": 10001},
        {"delivery_base_fee_santim": -1},
        {"delivery_base_fee_santim": 100001},
        {"delivery_max_fee_santim": 3999},  # below the base fee
        {"delivery_base_km": 2.123},  # more than two decimals
        {"delivery_base_km": -0.5},
        {"max_delivery_distance_km": 0},
        {"max_delivery_distance_km": 101},
        {"merchant_accept_timeout_sec": 29},
        {"courier_offer_timeout_sec": 601},
        {"min_order_santim": 1000001},
        {"service_fee_santim": 12.5},
        {"allow_prescription_products": "maybe"},
        {"unknown_setting": 1},
    ],
)
async def test_put_validation_errors(
    client: AsyncClient, headers: dict[str, str], overrides: dict[str, Any]
) -> None:
    response = await client.put(URL, json=settings_body(**overrides), headers=headers)

    assert response.status_code == 422, overrides
    assert error_code(response) == "VALIDATION_FAILED"


async def test_put_requires_every_field(client: AsyncClient, headers: dict[str, str]) -> None:
    body = settings_body()
    del body["min_order_santim"]

    response = await client.put(URL, json=body, headers=headers)

    assert response.status_code == 422


async def test_put_accepts_the_range_limits(client: AsyncClient, headers: dict[str, str]) -> None:
    body = settings_body(
        commission_rate_bps=5000,
        courier_share_bps=0,
        delivery_base_fee_santim=0,
        delivery_max_fee_santim=0,
        delivery_per_km_santim=100000,
        merchant_accept_timeout_sec=30,
        courier_offer_timeout_sec=600,
        max_delivery_distance_km=100,
    )

    response = await client.put(URL, json=body, headers=headers)

    assert response.status_code == 200, response.text


async def test_put_requires_authentication(client: AsyncClient) -> None:
    response = await client.put(URL, json=settings_body())

    assert response.status_code == 401


async def test_put_is_admin_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    owner = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.put(URL, json=settings_body(), headers=auth_headers(owner))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


# ---------------------------------------------------------------------------
# Cache


async def test_current_settings_are_cached_for_60_seconds(
    db_session: AsyncSession, redis: Redis
) -> None:
    snapshot = await service.get_current_settings(db_session, redis)

    assert snapshot.version == 1
    ttl = await redis.ttl(cache.CACHE_KEY)
    assert 0 < ttl <= 60
    # The next read is served from Redis, not the database.
    await redis.set(
        cache.CACHE_KEY, snapshot.model_copy(update={"min_order_santim": 1}).model_dump_json()
    )
    assert (await service.get_current_settings(db_session, redis)).min_order_santim == 1


async def test_put_invalidates_the_cache(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession, redis: Redis
) -> None:
    await service.get_current_settings(db_session, redis)
    assert await redis.exists(cache.CACHE_KEY)

    response = await client.put(URL, json=settings_body(min_order_santim=7000), headers=headers)

    assert response.status_code == 200
    assert not await redis.exists(cache.CACHE_KEY)
    current = await service.get_current_settings(db_session, redis)
    assert (current.version, current.min_order_santim) == (2, 7000)


async def test_update_invalidates_again_after_the_commit(
    db_session: AsyncSession, redis: Redis, admin: User
) -> None:
    background_tasks = BackgroundTasks()
    data = PlatformSettingsValues.model_validate(settings_body(service_fee_santim=300))

    await service.update_settings(
        db_session, redis, background_tasks, AdminActor(user=admin, ip=None), data
    )
    # A reader caches the old version before the commit...
    await redis.set(cache.CACHE_KEY, "stale")
    await background_tasks()  # ...and the post-commit task clears it.

    assert not await redis.exists(cache.CACHE_KEY)


async def test_unreadable_cache_entry_falls_back_to_the_database(
    db_session: AsyncSession, redis: Redis
) -> None:
    await redis.set(cache.CACHE_KEY, "not json")

    snapshot = await service.get_current_settings(db_session, redis)

    assert snapshot.version == 1


class BrokenRedis:
    async def get(self, *args: object, **kwargs: object) -> None:
        raise RedisConnectionError("down")

    async def set(self, *args: object, **kwargs: object) -> None:
        raise RedisConnectionError("down")

    async def delete(self, *args: object, **kwargs: object) -> None:
        raise RedisConnectionError("down")


async def test_redis_errors_fall_back_to_the_database(
    db_session: AsyncSession, admin: User
) -> None:
    broken: Any = BrokenRedis()

    snapshot = await service.get_current_settings(db_session, broken)
    updated = await service.update_settings(
        db_session,
        broken,
        BackgroundTasks(),
        AdminActor(user=admin, ip=None),
        PlatformSettingsValues.model_validate(settings_body(service_fee_santim=100)),
    )

    assert snapshot.version == 1
    assert updated.version == 2
