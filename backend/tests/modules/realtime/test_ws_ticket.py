"""POST /realtime/ticket and /ws?ticket=...: one-time tickets for browsers."""

from collections.abc import Callable

from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.realtime.service import TICKET_TTL_SECONDS
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.realtime.wsclient import AsgiWebSocket

AuthHeaders = Callable[[User], dict[str, str]]
URL = "/api/v1/realtime/ticket"


async def ticket_for(client: AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post(URL, headers=headers)
    assert response.status_code == 200, response.text
    ticket: str = response.json()["ticket"]
    return ticket


async def test_issues_a_short_lived_ticket(
    client: AsyncClient, redis: Redis, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.post(URL, headers=auth_headers(user))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["expires_in"] == TICKET_TTL_SECONDS
    assert len(body["ticket"]) >= 32
    # Only a hash is stored, never the ticket itself.
    keys = [key.decode() async for key in redis.scan_iter("rt:ticket:*")]
    assert len(keys) == 1
    assert body["ticket"] not in keys[0]


async def test_ticket_connects_once(
    app: FastAPI,
    client: AsyncClient,
    redis: Redis,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    user = await user_factory(role=UserRole.MERCHANT_OWNER)
    ticket = await ticket_for(client, auth_headers(user))

    async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as ws:
        assert ws.close_code is None
        await ws.assert_silent()
        assert app.state.realtime_hub.connection_count == 1

    async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as ws:
        assert await ws.expect_close() == 4401


async def test_unknown_ticket_is_closed_with_4401(app: FastAPI, redis: Redis) -> None:
    async with AsgiWebSocket(app, "/ws?ticket=not-a-ticket") as ws:
        assert await ws.expect_close() == 4401


async def test_suspended_user_is_closed_with_4403(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    redis: Redis,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    ticket = await ticket_for(client, auth_headers(user))
    user.status = UserStatus.SUSPENDED
    await db_session.flush()

    async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as ws:
        assert await ws.expect_close() == 4403


async def test_unauthorised(client: AsyncClient) -> None:
    response = await client.post(URL)

    assert response.status_code == 401


async def test_suspended_user_gets_no_ticket(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER, status=UserStatus.SUSPENDED)

    response = await client.post(URL, headers=auth_headers(user))

    assert response.status_code == 403
