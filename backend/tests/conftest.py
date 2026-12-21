from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import APIRouter, FastAPI, Request
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field
from redis import Redis as SyncRedis
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.errors import Conflict, NotFound
from app.core.redis import get_redis
from app.core.storage import InMemoryStorage, get_storage
from app.db.session import SessionDep, get_engine, get_sessionmaker
from app.main import create_app
from app.modules.auth.security import create_access_token
from app.modules.notifications import enqueue as notifications_enqueue
from app.modules.orders import outbox
from app.modules.parcels import outbox as parcel_outbox
from app.modules.payments import queue
from app.modules.users.models import User, UserRole
from tests.database import (
    TEST_REDIS_DB,
    create_test_database,
    run_migrations,
    use_test_database,
    use_test_redis,
)
from tests.factories import UserFactory, make_user_factory

# Everything in the test session (app settings, engine, Alembic, Redis) uses
# the separate test database and Redis database. Importing app.main above
# already read the settings, so drop the cached settings, engine and Redis
# client built from the dev DATABASE_URL and REDIS_URL.
TEST_DATABASE_URL = use_test_database()
use_test_redis()
get_settings.cache_clear()
get_engine.cache_clear()
get_sessionmaker.cache_clear()
get_redis.cache_clear()

TEST_ROUTES_PREFIX = "/api/v1/_test"
LEAKY_MESSAGE = "db password is hunter2"


class ItemIn(BaseModel):
    name: str = Field(min_length=1)
    quantity: int = Field(gt=0)


class ItemOut(BaseModel):
    name: str
    quantity: int


class BodySize(BaseModel):
    size: int


class Text(BaseModel):
    text: str


class UserCreated(BaseModel):
    phone: str


# Routes that exist only in tests, to exercise error handling and middleware.
test_router = APIRouter(prefix=TEST_ROUTES_PREFIX)


@test_router.get("/boom")
async def boom() -> None:
    raise RuntimeError(LEAKY_MESSAGE)


@test_router.post("/items", response_model=ItemOut)
async def create_item(item: ItemIn) -> ItemOut:
    return ItemOut(name=item.name, quantity=item.quantity)


@test_router.get("/missing")
async def missing() -> None:
    raise NotFound("Order not found.", details={"order_id": "abc"})


@test_router.post("/body-size", response_model=BodySize)
async def body_size(request: Request) -> BodySize:
    return BodySize(size=len(await request.body()))


@test_router.get("/large", response_model=Text)
async def large() -> Text:
    return Text(text="x" * 5000)


def _add_user(session: AsyncSession, phone: str) -> None:
    session.add(User(phone=phone, role=UserRole.CUSTOMER))


@test_router.post("/users/{phone}", response_model=UserCreated)
async def create_user(phone: str, session: SessionDep) -> UserCreated:
    # No flush: the INSERT runs when get_session commits.
    _add_user(session, phone)
    return UserCreated(phone=phone)


@test_router.post("/users/{phone}/then-fail")
async def create_user_then_fail(phone: str, session: SessionDep) -> None:
    _add_user(session, phone)
    await session.flush()
    raise Conflict("Something failed after the write.")


# ---------------------------------------------------------------------------
# Database


@pytest.fixture(scope="session")
async def test_database() -> AsyncIterator[None]:
    """Create the test database once per session and migrate it to head."""
    await create_test_database(TEST_DATABASE_URL)
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(run_migrations)
    yield
    await engine.dispose()


@pytest.fixture
async def db_connection(test_database: None) -> AsyncIterator[AsyncConnection]:
    """A connection whose transaction is rolled back after the test.

    Every session in the test (the ``db_session`` fixture and the app's
    per-request sessions) is bound to this connection with
    ``join_transaction_mode="create_savepoint"``: their commits and rollbacks
    act on savepoints, and nothing outlives the test.
    """
    async with get_engine().connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()


@pytest.fixture
def db_sessionmaker(db_connection: AsyncConnection) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=db_connection,
        join_transaction_mode="create_savepoint",
        expire_on_commit=False,
    )


@pytest.fixture
async def db_session(
    db_sessionmaker: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with db_sessionmaker() as session:
        yield session


@pytest.fixture
def user_factory(db_session: AsyncSession) -> UserFactory:
    """``await user_factory(role=UserRole.ADMIN, ...)`` inserts and flushes a user."""
    return make_user_factory(db_session)


@pytest.fixture(autouse=True)
def relay_requests(monkeypatch: pytest.MonkeyPatch) -> list[None]:
    """Tests never queue Celery tasks: each after-commit relay request is recorded here."""
    requests: list[None] = []
    monkeypatch.setattr(outbox, "request_relay", lambda: requests.append(None))
    monkeypatch.setattr(parcel_outbox, "request_relay", lambda: requests.append(None))
    return requests


@dataclass(frozen=True)
class SentTask:
    name: str
    args: tuple[Any, ...]
    countdown: float | None


@pytest.fixture(autouse=True)
def sent_tasks(monkeypatch: pytest.MonkeyPatch) -> list[SentTask]:
    """Tests never send Celery tasks queued after a commit: each is recorded here."""
    sent: list[SentTask] = []

    def record(name: str, args: tuple[Any, ...], countdown: float | None = None) -> None:
        sent.append(SentTask(name, args, countdown))

    monkeypatch.setattr(queue, "send", record)
    return sent


@pytest.fixture(autouse=True)
def push_tasks(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Tests never queue the push task: each payload the relay would queue is recorded here."""
    queued: list[dict[str, Any]] = []
    monkeypatch.setattr(notifications_enqueue, "_send", queued.append)
    return queued


@pytest.fixture(autouse=True)
def _empty_test_redis(settings: Settings) -> None:
    """Every test starts with the test Redis database empty, whether or not it asks for ``redis``.

    Rate limits, refresh-grace pairs, GEO sets and connection slots written
    by a test that did not request ``redis`` would otherwise reach the next
    test. A synchronous client, so plain (non-async) tests get it too.
    """
    assert settings.redis_url.endswith(f"/{TEST_REDIS_DB}"), settings.redis_url
    with SyncRedis.from_url(settings.redis_url) as client:
        client.flushdb()


@pytest.fixture
async def redis() -> AsyncIterator[Redis]:
    """The app's Redis client on the test Redis database, emptied before and after the test."""
    client = get_redis()
    await client.flushdb()
    yield client
    await client.flushdb()


# ---------------------------------------------------------------------------
# App and client


@pytest.fixture
def settings() -> Settings:
    return get_settings()


@pytest.fixture
def storage() -> InMemoryStorage:
    """The object storage every request uses; ``storage.put(...)`` stands in for a client upload."""
    return InMemoryStorage()


@pytest.fixture
async def app(
    settings: Settings,
    db_sessionmaker: async_sessionmaker[AsyncSession],
    storage: InMemoryStorage,
) -> AsyncIterator[FastAPI]:
    application = create_app(settings)
    application.include_router(test_router)
    # Requests get the real get_session (commit / rollback) on the test transaction.
    application.dependency_overrides[get_sessionmaker] = lambda: db_sessionmaker
    # Tests never reach real object storage.
    application.dependency_overrides[get_storage] = lambda: storage
    yield application
    application.dependency_overrides.clear()
    # Its WebSocket hub, if a test connected one (the lifespan does this in production).
    await application.state.realtime_hub.stop()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.fixture
def auth_headers(settings: Settings) -> Callable[[User], dict[str, str]]:
    """``auth_headers(user)``: a bearer header with a fresh access token for ``user``."""

    def make(user: User) -> dict[str, str]:
        token = create_access_token(
            settings, user_id=user.id, role=user.role, now=datetime.now(UTC)
        )
        return {"Authorization": f"Bearer {token}"}

    return make
