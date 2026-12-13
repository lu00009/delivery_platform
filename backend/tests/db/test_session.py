from collections.abc import Iterator
from typing import Any

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from httpx import AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.db import session as db_session_module
from app.db.session import get_engine
from app.modules.users.models import User
from tests.database import BACKEND_DIR, TEST_DATABASE_SUFFIX
from tests.factories import UserFactory

# Used by both isolation tests; whichever runs second fails if the first leaked.
ISOLATION_PHONE = "+251900000999"


async def _count_users(session: AsyncSession, phone: str) -> int:
    result = await session.scalar(select(func.count()).where(User.phone == phone))
    return result or 0


@pytest.fixture
def captured_engine_kwargs(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    captured: dict[str, Any] = {}

    def fake_create_async_engine(url: str, **kwargs: Any) -> object:
        captured.update(kwargs, url=url)
        return object()

    monkeypatch.setattr(db_session_module, "create_async_engine", fake_create_async_engine)
    get_engine.cache_clear()
    yield captured
    get_engine.cache_clear()


def test_engine_pool_settings(captured_engine_kwargs: dict[str, Any]) -> None:
    get_engine()

    assert captured_engine_kwargs["pool_size"] == 10
    assert captured_engine_kwargs["max_overflow"] == 20
    assert captured_engine_kwargs["pool_pre_ping"] is True
    assert captured_engine_kwargs["pool_recycle"] == 1800


async def test_tests_use_the_separate_test_database(db_connection: AsyncConnection) -> None:
    name = await db_connection.scalar(text("SELECT current_database()"))

    assert isinstance(name, str)
    assert name.endswith(TEST_DATABASE_SUFFIX)


async def test_test_database_is_migrated_to_head(db_connection: AsyncConnection) -> None:
    head = ScriptDirectory.from_config(Config(BACKEND_DIR / "alembic.ini")).get_current_head()

    version = await db_connection.scalar(text("SELECT version_num FROM alembic_version"))
    extensions = set((await db_connection.scalars(text("SELECT extname FROM pg_extension"))).all())

    assert version == head
    assert {"postgis", "pg_trgm", "citext"} <= extensions


async def test_each_test_runs_in_a_rolled_back_transaction_a(
    db_session: AsyncSession, user_factory: UserFactory
) -> None:
    assert await _count_users(db_session, ISOLATION_PHONE) == 0
    await user_factory(phone=ISOLATION_PHONE)


async def test_each_test_runs_in_a_rolled_back_transaction_b(
    db_session: AsyncSession, user_factory: UserFactory
) -> None:
    assert await _count_users(db_session, ISOLATION_PHONE) == 0
    await user_factory(phone=ISOLATION_PHONE)


async def test_session_dependency_commits_when_endpoint_succeeds(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await client.post("/api/v1/_test/users/+251911000001")

    assert response.status_code == 200
    assert await _count_users(db_session, "+251911000001") == 1


async def test_session_dependency_rolls_back_when_endpoint_raises(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await client.post("/api/v1/_test/users/+251911000002/then-fail")

    assert response.status_code == 409
    assert await _count_users(db_session, "+251911000002") == 0


async def test_failed_commit_returns_error_instead_of_success(
    client: AsyncClient, db_session: AsyncSession, user_factory: UserFactory
) -> None:
    await user_factory(phone="+251911000003")

    # The endpoint does not flush; the duplicate phone fails only at commit,
    # which runs before the response is sent.
    response = await client.post("/api/v1/_test/users/+251911000003")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert await _count_users(db_session, "+251911000003") == 1
