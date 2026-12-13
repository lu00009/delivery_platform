from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.redis import get_redis
from app.db.session import get_engine

# Nothing listens on port 1, so connections are refused straight away:
# a stand-in for a database or Redis that is down.
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none"
UNREACHABLE_REDIS_URL = "redis://127.0.0.1:1/0"


@pytest.fixture
async def unreachable_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(UNREACHABLE_DATABASE_URL)
    yield engine
    await engine.dispose()


@pytest.fixture
async def unreachable_redis() -> AsyncIterator[Redis]:
    redis = Redis.from_url(UNREACHABLE_REDIS_URL, socket_connect_timeout=1)
    yield redis
    await redis.aclose()


async def test_health_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_is_not_served_outside_api_prefix(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 404


async def test_ready_returns_ok_when_dependencies_are_up(client: AsyncClient) -> None:
    response = await client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok", "redis": "ok"}}


async def test_ready_returns_503_when_database_is_unreachable(
    app: FastAPI, client: AsyncClient, unreachable_engine: AsyncEngine
) -> None:
    app.dependency_overrides[get_engine] = lambda: unreachable_engine

    response = await client.get("/api/v1/ready")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "NOT_READY"
    assert error["details"] == {"checks": {"database": "error", "redis": "ok"}}
    assert error["request_id"] == response.headers["X-Request-ID"]
    assert "nobody" not in response.text


async def test_ready_returns_503_when_redis_is_unreachable(
    app: FastAPI, client: AsyncClient, unreachable_redis: Redis
) -> None:
    app.dependency_overrides[get_redis] = lambda: unreachable_redis

    response = await client.get("/api/v1/ready")

    assert response.status_code == 503
    assert response.json()["error"]["details"] == {"checks": {"database": "ok", "redis": "error"}}
