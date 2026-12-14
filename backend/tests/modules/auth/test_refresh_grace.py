"""FX3: the grace window for concurrent refreshes of one token (REFRESH_REUSE_GRACE_SECONDS).

A rotated token presented again within the window, while its replacement is
unused, gets the same replacement pair; any other reuse revokes the family.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.sms import InMemorySmsAdapter
from app.core.storage import InMemoryStorage, get_storage
from app.db.session import get_sessionmaker
from app.main import create_app
from app.modules.auth import refresh_grace, repository
from app.modules.auth import service as auth_service
from app.modules.auth.models import RefreshToken
from app.modules.auth.security import hash_refresh_token
from app.modules.users.models import User
from tests.factories import make_user_factory
from tests.modules.auth.helpers import REFRESH_URL, error_code, login

PHONE = "0911000444"
MEET_TIMEOUT_SECONDS = 0.5


async def post_refresh(client: AsyncClient, token: str) -> Response:
    return await client.post(REFRESH_URL, json={"refresh_token": token})


async def family_rows(session: AsyncSession, token: str) -> list[RefreshToken]:
    row = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(token))
    )
    assert row is not None
    result = await session.scalars(
        select(RefreshToken)
        .where(RefreshToken.family_id == row.family_id)
        .execution_options(populate_existing=True)
    )
    return list(result)


def travel(monkeypatch: pytest.MonkeyPatch, seconds: float) -> None:
    """Make the auth service's clock ``seconds`` ahead of now."""
    later = datetime.now(UTC) + timedelta(seconds=seconds)
    monkeypatch.setattr(auth_service, "_now", lambda: later)


# ---------------------------------------------------------------------------
# Within the grace window


async def test_reuse_within_grace_returns_the_same_replacement_pair(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, PHONE)

    first = await post_refresh(client, tokens["refresh_token"])
    again = await post_refresh(client, tokens["refresh_token"])

    assert first.status_code == 200, first.text
    assert again.status_code == 200, again.text
    assert again.json() == first.json()
    rows = await family_rows(db_session, tokens["refresh_token"])
    assert len(rows) == 2  # no third token was issued
    revoked = {r.token_hash: r.revoked_at is not None for r in rows}
    assert revoked == {
        hash_refresh_token(tokens["refresh_token"]): True,
        hash_refresh_token(first.json()["refresh_token"]): False,
    }
    # The replacement still works as normal.
    assert (await post_refresh(client, first.json()["refresh_token"])).status_code == 200


async def test_grace_pair_is_stored_encrypted_and_expires(
    client: AsyncClient, sms: InMemorySmsAdapter, redis: Redis, settings: Settings
) -> None:
    tokens = await login(client, sms, PHONE)

    new = (await post_refresh(client, tokens["refresh_token"])).json()

    key = refresh_grace.grace_key(hash_refresh_token(tokens["refresh_token"]))
    stored = await redis.get(key)
    assert stored is not None
    assert new["refresh_token"].encode() not in stored
    assert new["access_token"].encode() not in stored
    assert 0 < await redis.ttl(key) <= settings.refresh_reuse_grace_seconds
    # Nothing else holds it: the database has hashes only.
    assert tokens["refresh_token"].encode() not in stored


async def test_grace_pair_cannot_be_read_without_the_old_token(
    redis: Redis, settings: Settings, client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await login(client, sms, PHONE)
    await post_refresh(client, tokens["refresh_token"])
    old_hash = hash_refresh_token(tokens["refresh_token"])

    wrong = await refresh_grace.recall(redis, settings, old_token="guess", old_hash=old_hash)
    right = await refresh_grace.recall(
        redis, settings, old_token=tokens["refresh_token"], old_hash=old_hash
    )

    assert wrong is None
    assert right is not None


# ---------------------------------------------------------------------------
# Outside the grace window, or replacement used: the family is revoked


async def test_reuse_after_30_seconds_revokes_the_family(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tokens = await login(client, sms, PHONE)
    new = (await post_refresh(client, tokens["refresh_token"])).json()
    travel(monkeypatch, 30)

    response = await post_refresh(client, tokens["refresh_token"])

    assert response.status_code == 401
    assert error_code(response) == "REFRESH_TOKEN_REUSED"
    assert all(
        r.revoked_at is not None for r in await family_rows(db_session, new["refresh_token"])
    )
    assert error_code(await post_refresh(client, new["refresh_token"])) == "REFRESH_TOKEN_REUSED"


async def test_reuse_after_the_replacement_was_used_revokes_the_family(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, PHONE)
    second = (await post_refresh(client, tokens["refresh_token"])).json()
    third = (await post_refresh(client, second["refresh_token"])).json()

    # Still within the grace window, but the replacement has been used.
    response = await post_refresh(client, tokens["refresh_token"])

    assert response.status_code == 401
    assert error_code(response) == "REFRESH_TOKEN_REUSED"
    rows = await family_rows(db_session, third["refresh_token"])
    assert len(rows) == 3
    assert all(r.revoked_at is not None for r in rows)


async def test_reuse_after_logout_of_the_replacement_revokes(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, PHONE)
    new = (await post_refresh(client, tokens["refresh_token"])).json()
    logout = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new["refresh_token"]},
        headers={"Authorization": f"Bearer {new['access_token']}"},
    )
    assert logout.status_code == 204

    response = await post_refresh(client, tokens["refresh_token"])

    assert error_code(response) == "REFRESH_TOKEN_REUSED"


async def test_grace_zero_disables_the_window(
    app: FastAPI, client: AsyncClient, sms: InMemorySmsAdapter, settings: Settings
) -> None:
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(
        update={"refresh_reuse_grace_seconds": 0}
    )
    tokens = await login(client, sms, PHONE)
    await post_refresh(client, tokens["refresh_token"])

    response = await post_refresh(client, tokens["refresh_token"])

    assert error_code(response) == "REFRESH_TOKEN_REUSED"


# ---------------------------------------------------------------------------
# Two refreshes at once, on real committed connections


@pytest.fixture
async def live_app(settings: Settings, storage: InMemoryStorage) -> AsyncIterator[FastAPI]:
    """The app on the real engine: no shared test connection, so row locks really block."""
    application = create_app(settings)
    application.dependency_overrides[get_storage] = lambda: storage
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
async def live_user(
    test_database: None,
) -> AsyncIterator[tuple[User, async_sessionmaker[AsyncSession]]]:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        user = await make_user_factory(session)()
        await session.commit()
    try:
        yield user, sessionmaker
    finally:
        async with sessionmaker() as session:
            await session.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
            await session.execute(delete(User).where(User.id == user.id))
            await session.commit()


async def test_two_concurrent_refreshes_both_succeed_with_identical_pairs(
    live_app: FastAPI,
    live_user: tuple[User, async_sessionmaker[AsyncSession]],
    settings: Settings,
    redis: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user, sessionmaker = live_user
    async with sessionmaker() as session:
        pair, _ = await auth_service._issue_tokens(session, settings, user, device_id=None)
        await session.commit()

    # Both requests start the locking read together; whoever gets the row
    # waits briefly for the other, which is blocked on the lock until the
    # first commits. So the two really overlap.
    start = asyncio.Barrier(2)
    after_read = asyncio.Barrier(2)
    lock_token = repository.get_refresh_token_for_update

    async def lock_then_meet(session: AsyncSession, token_hash: str) -> RefreshToken | None:
        await start.wait()
        row = await lock_token(session, token_hash)
        with contextlib.suppress(TimeoutError, asyncio.BrokenBarrierError):
            await asyncio.wait_for(after_read.wait(), MEET_TIMEOUT_SECONDS)
        return row

    monkeypatch.setattr(repository, "get_refresh_token_for_update", lock_then_meet)
    async with AsyncClient(transport=ASGITransport(app=live_app), base_url="http://test") as client:
        one, two = await asyncio.gather(
            post_refresh(client, pair.refresh_token), post_refresh(client, pair.refresh_token)
        )

    assert one.status_code == 200, one.text
    assert two.status_code == 200, two.text
    assert one.json() == two.json()
    async with sessionmaker() as session:
        rows = list(
            await session.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id))
        )
    assert len(rows) == 2
    assert sum(r.revoked_at is None for r in rows) == 1
