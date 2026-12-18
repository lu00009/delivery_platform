"""``POST /realtime/ticket`` and ``/ws?ticket=``: browsers open the socket without the token."""

from collections.abc import Callable

from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.realtime import service
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.realtime.wsclient import AsgiWebSocket

TICKET_URL = "/api/v1/realtime/ticket"
Headers = Callable[[User], dict[str, str]]


async def _ticket(client: AsyncClient, headers: dict[str, str]) -> str:
    response = await client.post(TICKET_URL, headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["expires_in"] == service.TICKET_TTL_SECONDS
    ticket: str = body["ticket"]
    return ticket


async def test_ticket_opens_the_socket_once(
    app: FastAPI,
    client: AsyncClient,
    redis: Redis,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    admin = await user_factory(role=UserRole.ADMIN)
    ticket = await _ticket(client, auth_headers(admin))

    async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as ws:
        assert ws.close_code is None
        await ws.assert_silent()
        assert app.state.realtime_hub.connection_count == 1

    # Single use: the same ticket is refused the second time.
    async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as ws:
        assert await ws.expect_close() == 4401


async def test_only_the_tickets_hash_is_stored(
    client: AsyncClient, redis: Redis, user_factory: UserFactory, auth_headers: Headers
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    ticket = await _ticket(client, auth_headers(user))

    keys = [k.decode() if isinstance(k, bytes) else k for k in await redis.keys("rt:ws_ticket:*")]
    assert len(keys) == 1
    assert ticket not in keys[0]
    assert 0 < await redis.ttl(keys[0]) <= service.TICKET_TTL_SECONDS


async def test_unknown_ticket_is_closed_with_4401(app: FastAPI, redis: Redis) -> None:
    async with AsgiWebSocket(app, "/ws?ticket=not-a-ticket") as ws:
        assert await ws.expect_close() == 4401
    assert app.state.realtime_hub.connection_count == 0


async def test_ticket_of_a_user_suspended_since_is_closed_with_4403(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    redis: Redis,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    ticket = await _ticket(client, auth_headers(user))
    user.status = UserStatus.SUSPENDED
    await db_session.flush()

    async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as ws:
        assert await ws.expect_close() == 4403


async def test_ticket_needs_a_signed_in_user(client: AsyncClient) -> None:
    response = await client.post(TICKET_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_suspended_user_gets_no_ticket(
    client: AsyncClient,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER, status=UserStatus.SUSPENDED)

    response = await client.post(TICKET_URL, headers=auth_headers(user))

    assert response.status_code == 403
