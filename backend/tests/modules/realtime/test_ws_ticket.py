"""POST /realtime/tickets and ``/ws?ticket=``: browsers open the socket without the access token."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.realtime.router import utc_now
from app.modules.realtime.service import TICKET_TTL_SECONDS
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.orders.helpers import Parties, confirm_paid, insert_order
from tests.modules.realtime.conftest import relay
from tests.modules.realtime.wsclient import AsgiWebSocket

TICKETS_URL = "/api/v1/realtime/tickets"
AuthHeaders = Callable[[User], dict[str, str]]


async def ticket_for(client: AsyncClient, auth_headers: AuthHeaders, user: User) -> str:
    response = await client.post(TICKETS_URL, headers=auth_headers(user))
    assert response.status_code == 201, response.text
    ticket: str = response.json()["ticket"]
    return ticket


async def test_ticket_is_issued_for_a_signed_in_user(
    app: FastAPI,
    client: AsyncClient,
    redis: Redis,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
) -> None:
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    app.dependency_overrides[utc_now] = lambda: now
    user = await user_factory(role=UserRole.CUSTOMER)

    response = await client.post(TICKETS_URL, headers=auth_headers(user))

    assert response.status_code == 201, response.text
    body = response.json()
    assert len(body["ticket"]) >= 40
    assert datetime.fromisoformat(body["expires_at"]) == now + timedelta(seconds=TICKET_TTL_SECONDS)
    # Stored as a hash only, with the TTL.
    [key] = await redis.keys("rt:ticket:*")
    assert body["ticket"] not in (key.decode() if isinstance(key, bytes) else key)
    assert 0 < await redis.ttl(key) <= TICKET_TTL_SECONDS


async def test_every_role_may_get_a_ticket(
    client: AsyncClient, redis: Redis, auth_headers: AuthHeaders, user_factory: UserFactory
) -> None:
    # No wrong role: the socket's topics follow the role (merchant, courier, admin...).
    for role in (UserRole.MERCHANT_OWNER, UserRole.COURIER):
        user = await user_factory(role=role)
        response = await client.post(TICKETS_URL, headers=auth_headers(user))
        assert response.status_code == 201, response.text


async def test_ticket_needs_a_session(client: AsyncClient, redis: Redis) -> None:
    response = await client.post(TICKETS_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_suspended_user_gets_no_ticket(
    client: AsyncClient,
    db_session: AsyncSession,
    redis: Redis,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    user.status = UserStatus.SUSPENDED
    await db_session.flush()

    response = await client.post(TICKETS_URL, headers=auth_headers(user))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_SUSPENDED"


async def test_ticket_opens_the_socket_once_with_the_users_topics(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    redis: Redis,
    auth_headers: AuthHeaders,
    parties: Parties,
) -> None:
    ticket = await ticket_for(client, auth_headers, parties.customer)

    async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as ws:
        assert ws.close_code is None
        order = await insert_order(db_session, parties.customer, parties.merchant)
        await confirm_paid(db_session, [order.id])
        await relay(db_session, redis)
        _created, paid = await ws.events(2)
        assert paid["data"]["status"] == "payment_confirmed"

        # Used: the same ticket cannot open a second socket.
        async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as again:
            assert await again.expect_close() == 4401


async def test_unknown_or_expired_ticket_is_closed_with_4401(
    app: FastAPI,
    client: AsyncClient,
    redis: Redis,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    ticket = await ticket_for(client, auth_headers, user)
    for key in await redis.keys("rt:ticket:*"):
        await redis.delete(key)  # what the TTL does after 30 s

    for value in (ticket, "never-issued"):
        async with AsgiWebSocket(app, f"/ws?ticket={value}") as ws:
            assert await ws.expect_close() == 4401
    assert app.state.realtime_hub.connection_count == 0


async def test_user_suspended_after_the_ticket_is_closed_with_4403(
    app: FastAPI,
    client: AsyncClient,
    db_session: AsyncSession,
    redis: Redis,
    auth_headers: AuthHeaders,
    user_factory: UserFactory,
) -> None:
    user = await user_factory(role=UserRole.CUSTOMER)
    ticket = await ticket_for(client, auth_headers, user)
    user.status = UserStatus.SUSPENDED
    await db_session.flush()

    async with AsgiWebSocket(app, f"/ws?ticket={ticket}") as ws:
        assert await ws.expect_close() == 4403
