from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.sms import InMemorySmsAdapter
from app.modules.auth import service as auth_service
from app.modules.auth.models import RefreshToken
from app.modules.auth.security import hash_refresh_token
from app.modules.users.models import User, UserStatus
from tests.modules.auth.helpers import (
    LOGOUT_URL,
    REFRESH_URL,
    allow_resend,
    bearer,
    error_code,
    login,
)

PHONE = "0911000333"


async def post_refresh(client: AsyncClient, token: str) -> Response:
    return await client.post(REFRESH_URL, json={"refresh_token": token})


async def token_row(session: AsyncSession, token: str) -> RefreshToken:
    row = await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(token))
        .execution_options(populate_existing=True)
    )
    assert row is not None
    return row


async def set_status(session: AsyncSession, user_id: str, status: UserStatus) -> None:
    await session.execute(update(User).where(User.id == user_id).values(status=status))


# ---------------------------------------------------------------------------
# POST /auth/refresh


async def test_refresh_rotates_the_token(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, PHONE, device_id="phone-1")

    response = await post_refresh(client, tokens["refresh_token"])

    assert response.status_code == 200
    new = response.json()
    assert new["refresh_token"] != tokens["refresh_token"]
    assert new["access_token"] != tokens["access_token"]
    assert new["user"] == tokens["user"]

    old_row = await token_row(db_session, tokens["refresh_token"])
    new_row = await token_row(db_session, new["refresh_token"])
    assert old_row.revoked_at is not None
    assert old_row.replaced_by == new_row.id
    assert new_row.revoked_at is None
    assert new_row.family_id == old_row.family_id
    assert new_row.device_id == "phone-1"
    # The new token works in turn.
    assert (await post_refresh(client, new["refresh_token"])).status_code == 200


async def test_reusing_a_rotated_token_revokes_the_whole_family(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    first = await login(client, sms, PHONE)
    second = (await post_refresh(client, first["refresh_token"])).json()
    third = (await post_refresh(client, second["refresh_token"])).json()

    # An attacker replays a stolen, already-rotated token.
    response = await post_refresh(client, first["refresh_token"])

    assert response.status_code == 401
    assert error_code(response) == "REFRESH_TOKEN_REUSED"
    family_id = (await token_row(db_session, first["refresh_token"])).family_id
    rows = (
        await db_session.scalars(
            select(RefreshToken)
            .where(RefreshToken.family_id == family_id)
            .execution_options(populate_existing=True)
        )
    ).all()
    assert len(rows) == 3
    assert all(row.revoked_at is not None for row in rows)
    # The legitimate client's latest token is dead too: everyone signs in again.
    response = await post_refresh(client, third["refresh_token"])
    assert response.status_code == 401
    assert error_code(response) == "REFRESH_TOKEN_REUSED"


async def test_reuse_does_not_revoke_other_sessions(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    redis: Redis,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    phone_session = await login(client, sms, PHONE, device_id="phone")
    await allow_resend(redis, "+251911000333")
    tablet_session = await login(client, sms, PHONE, device_id="tablet")
    await post_refresh(client, phone_session["refresh_token"])
    later = datetime.now(UTC) + timedelta(seconds=30)  # past the reuse grace window
    monkeypatch.setattr(auth_service, "_now", lambda: later)

    reuse = await post_refresh(client, phone_session["refresh_token"])  # in the phone family

    assert error_code(reuse) == "REFRESH_TOKEN_REUSED"

    assert (await post_refresh(client, tablet_session["refresh_token"])).status_code == 200


async def test_refresh_expired_token(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, PHONE)
    await db_session.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_refresh_token(tokens["refresh_token"]))
        .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )

    response = await post_refresh(client, tokens["refresh_token"])

    assert response.status_code == 401
    assert error_code(response) == "REFRESH_TOKEN_EXPIRED"


async def test_refresh_unknown_token(client: AsyncClient) -> None:
    response = await post_refresh(client, "not-a-real-token")

    assert response.status_code == 401
    assert error_code(response) == "INVALID_REFRESH_TOKEN"


async def test_refresh_validation_error(client: AsyncClient) -> None:
    for body in ({}, {"refresh_token": ""}, {"refresh_token": "x" * 257}):
        response = await client.post(REFRESH_URL, json=body)
        assert response.status_code == 422
        assert error_code(response) == "VALIDATION_FAILED"


async def test_refresh_suspended_user_is_forbidden(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, PHONE)
    await set_status(db_session, tokens["user"]["id"], UserStatus.SUSPENDED)

    response = await post_refresh(client, tokens["refresh_token"])

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"


# ---------------------------------------------------------------------------
# POST /auth/logout


async def test_logout_revokes_the_token(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, PHONE)

    response = await client.post(
        LOGOUT_URL,
        json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens["access_token"]),
    )

    assert response.status_code == 204
    assert response.content == b""
    assert (await token_row(db_session, tokens["refresh_token"])).revoked_at is not None
    response = await post_refresh(client, tokens["refresh_token"])
    assert response.status_code == 401
    # Logging out twice is harmless.
    again = await client.post(
        LOGOUT_URL,
        json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens["access_token"]),
    )
    assert again.status_code == 204


async def test_logout_cannot_revoke_another_users_token(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    victim = await login(client, sms, PHONE)
    attacker = await login(client, sms, "0911000444")

    response = await client.post(
        LOGOUT_URL,
        json={"refresh_token": victim["refresh_token"]},
        headers=bearer(attacker["access_token"]),
    )

    assert response.status_code == 204
    assert (await token_row(db_session, victim["refresh_token"])).revoked_at is None


async def test_logout_unauthorized(client: AsyncClient, sms: InMemorySmsAdapter) -> None:
    tokens = await login(client, sms, PHONE)

    response = await client.post(LOGOUT_URL, json={"refresh_token": tokens["refresh_token"]})

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


async def test_logout_suspended_user_is_forbidden(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, PHONE)
    await set_status(db_session, tokens["user"]["id"], UserStatus.SUSPENDED)

    response = await client.post(
        LOGOUT_URL,
        json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens["access_token"]),
    )

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"


async def test_logout_validation_error(client: AsyncClient, sms: InMemorySmsAdapter) -> None:
    tokens = await login(client, sms, PHONE)

    response = await client.post(LOGOUT_URL, json={}, headers=bearer(tokens["access_token"]))

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
