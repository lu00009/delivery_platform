"""``/ws`` refuses connections without a valid access token for an active user."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.auth.security import create_access_token
from app.modules.users.models import UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.realtime.conftest import Connect
from tests.modules.realtime.wsclient import AsgiWebSocket


@pytest.mark.parametrize(
    "url",
    ["/ws", "/ws?token=", "/ws?token=not-a-jwt", "/ws?token=eyJhbGciOiJIUzI1NiJ9.e30.x"],
    ids=["missing", "empty", "garbage", "bad-signature"],
)
async def test_invalid_token_is_closed_with_4401(app: FastAPI, redis: Redis, url: str) -> None:
    async with AsgiWebSocket(app, url) as ws:
        assert await ws.expect_close() == 4401
    assert app.state.realtime_hub.connection_count == 0


async def test_expired_token_is_closed_with_4401(
    app: FastAPI, redis: Redis, settings: Settings, user_factory: UserFactory
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    token = create_access_token(
        settings, user_id=user.id, role=user.role, now=datetime.now(UTC) - timedelta(days=1)
    )

    async with AsgiWebSocket(app, f"/ws?token={token}") as ws:
        assert await ws.expect_close() == 4401


async def test_token_signed_with_another_secret_is_closed_with_4401(
    app: FastAPI, redis: Redis, settings: Settings, user_factory: UserFactory
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    forged = create_access_token(
        settings.model_copy(update={"jwt_access_secret": settings.jwt_refresh_secret}),
        user_id=user.id,
        role=user.role,
        now=datetime.now(UTC),
    )

    async with AsgiWebSocket(app, f"/ws?token={forged}") as ws:
        assert await ws.expect_close() == 4401


async def test_suspended_user_is_closed_with_4403(
    db_session: AsyncSession, connect: Connect, user_factory: UserFactory
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    user.status = UserStatus.SUSPENDED
    await db_session.flush()

    async with connect(user) as ws:
        assert await ws.expect_close() == 4403


async def test_valid_token_is_accepted_and_stays_open(
    app: FastAPI, connect: Connect, user_factory: UserFactory
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)

    async with connect(user) as ws:
        assert ws.close_code is None
        await ws.assert_silent()
        assert app.state.realtime_hub.connection_count == 1
    assert app.state.realtime_hub.connection_count == 0
