from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.storage import InMemoryStorage, get_storage
from app.db.session import get_sessionmaker
from app.main import create_app
from app.modules.auth.security import create_access_token
from app.modules.dispatch.geo import CourierGeo
from app.modules.orders.outbox import RedisEventPublisher, relay_batch
from app.modules.users.models import User
from tests.modules.orders.helpers import Parties, insert_parties
from tests.modules.realtime.wsclient import AsgiWebSocket

Connect = Callable[..., AsgiWebSocket]


@pytest.fixture
async def app(app: FastAPI) -> FastAPI:
    """The app with its routes built.

    FastAPI builds them on the first request of the process, which takes
    seconds with coverage on: longer than the client waits for a handshake.
    """
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        await client.get("/no-such-path")
    return app


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
async def other(db_session: AsyncSession) -> Parties:
    """A second customer, merchant (with owner) and courier, unrelated to ``parties``."""
    return await insert_parties(db_session)


@pytest.fixture
def geo(redis: Redis) -> CourierGeo:
    return CourierGeo(redis)


@pytest.fixture
def now() -> datetime:
    return datetime.now(UTC)


@pytest.fixture
async def second_app(
    settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    storage: InMemoryStorage,
) -> AsyncIterator[FastAPI]:
    """Another API instance: its own hub and Redis subscription, the same database."""
    application = create_app(settings)
    application.dependency_overrides[get_sessionmaker] = lambda: db_sessionmaker
    application.dependency_overrides[get_storage] = lambda: storage
    yield application
    application.dependency_overrides.clear()
    await application.state.realtime_hub.stop()


@pytest.fixture
def token_for(settings: Settings) -> Callable[[User], str]:
    def make(user: User) -> str:
        return create_access_token(settings, user_id=user.id, role=user.role, now=datetime.now(UTC))

    return make


@pytest.fixture
def connect(app: FastAPI, redis: Redis, token_for: Callable[[User], str]) -> Connect:
    """``async with connect(user) as ws`` (or ``connect(user, on=second_app)``).

    Depends on ``redis`` so connection slots start empty.
    """

    def make(user: User, *, on: FastAPI | None = None) -> AsgiWebSocket:
        return AsgiWebSocket(on or app, f"/ws?token={token_for(user)}")

    return make


async def relay(session: AsyncSession, redis: Redis) -> int:
    """Publish every unprocessed order event to Redis, as the relay task does."""
    result = await relay_batch(session, RedisEventPublisher(redis))
    return result.published
