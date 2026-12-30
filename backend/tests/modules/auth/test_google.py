import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.sms import InMemorySmsAdapter
from app.modules.auth import service as auth_service
from app.modules.auth.models import IdentityProvider, UserIdentity
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.auth.conftest import CHECKOUT_URL
from tests.modules.auth.google_tokens import (
    ANDROID_CLIENT_ID,
    CLIENT_IDS,
    GOOGLE_EMAIL,
    GOOGLE_NAME,
    GOOGLE_SUB,
    OTHER_KEY,
    SIGNING_KEY,
    StaticCerts,
    google_token,
    public_pem,
)
from tests.modules.auth.helpers import (
    GOOGLE_LOGIN_URL,
    REFRESH_URL,
    bearer,
    error_code,
    google_login,
    login,
)


async def post_google(client: AsyncClient, id_token: str, **body: Any) -> Response:
    payload = {"id_token": id_token, "role_hint": "customer"} | body
    return await client.post(GOOGLE_LOGIN_URL, json=payload)


async def identities(session: AsyncSession) -> list[UserIdentity]:
    return list((await session.scalars(select(UserIdentity))).all())


async def user_count(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(User)) or 0


# ---------------------------------------------------------------------------
# Valid tokens


async def test_first_google_login_creates_user_without_phone(
    client: AsyncClient, settings: Settings, db_session: AsyncSession
) -> None:
    response = await post_google(client, google_token(), role_hint="courier")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["is_new_user"] is True
    assert body["token_type"] == "bearer"
    assert body["user"]["phone"] is None
    assert body["user"]["phone_verified"] is False
    assert body["user"]["role"] == "courier"
    assert body["user"]["full_name"] == GOOGLE_NAME
    claims = jwt.decode(
        body["access_token"],
        settings.jwt_access_secret.get_secret_value(),
        algorithms=["HS256"],
    )
    assert claims["sub"] == body["user"]["id"]

    [identity] = await identities(db_session)
    assert identity.user_id == uuid.UUID(body["user"]["id"])
    assert identity.provider is IdentityProvider.GOOGLE
    assert identity.provider_subject == GOOGLE_SUB
    assert identity.email == GOOGLE_EMAIL
    assert identity.email_verified is True


@pytest.mark.parametrize("audience", CLIENT_IDS)
async def test_accepts_every_configured_client_id(client: AsyncClient, audience: str) -> None:
    response = await post_google(client, google_token(aud=audience))

    assert response.status_code == 200, response.text


async def test_accepts_issuer_without_scheme(client: AsyncClient) -> None:
    response = await post_google(client, google_token(iss="accounts.google.com"))

    assert response.status_code == 200, response.text


async def test_same_google_account_twice_is_the_same_user(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    first = await google_login(client, google_token(), role_hint="courier")
    second = await google_login(
        client, google_token(email="new-address@example.com"), role_hint="merchant_owner"
    )

    assert second["is_new_user"] is False
    assert second["user"]["id"] == first["user"]["id"]
    assert second["user"]["role"] == "courier"  # role_hint applies only to new users
    [identity] = await identities(db_session)
    await db_session.refresh(identity)
    assert identity.email == "new-address@example.com"  # kept current from the token


async def test_links_by_sub_not_by_email(client: AsyncClient) -> None:
    first = await google_login(client, google_token(sub="111", email="shared@example.com"))
    second = await google_login(client, google_token(sub="222", email="shared@example.com"))

    assert second["is_new_user"] is True
    assert second["user"]["id"] != first["user"]["id"]


async def test_google_login_does_not_reuse_a_phone_account_with_the_same_email(
    client: AsyncClient, user_factory: UserFactory
) -> None:
    phone_user = await user_factory(email=GOOGLE_EMAIL)

    body = await google_login(client, google_token())

    assert body["is_new_user"] is True
    assert body["user"]["id"] != str(phone_user.id)


async def test_client_supplied_email_and_name_are_ignored(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await post_google(
        client, google_token(), email="attacker@example.com", name="Mallory"
    )

    assert response.status_code == 200
    assert response.json()["user"]["full_name"] == GOOGLE_NAME
    [identity] = await identities(db_session)
    assert identity.email == GOOGLE_EMAIL


async def test_refresh_rotation_works_for_google_users(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    tokens = await google_login(client, google_token())

    response = await client.post(REFRESH_URL, json={"refresh_token": tokens["refresh_token"]})
    later = datetime.now(UTC) + timedelta(seconds=30)  # past the reuse grace window
    monkeypatch.setattr(auth_service, "_now", lambda: later)
    reused = await client.post(REFRESH_URL, json={"refresh_token": tokens["refresh_token"]})

    assert response.status_code == 200
    assert response.json()["user"]["id"] == tokens["user"]["id"]
    assert response.json()["user"]["phone_verified"] is False
    assert reused.status_code == 401
    assert error_code(reused) == "REFRESH_TOKEN_REUSED"


async def test_unknown_key_id_refetches_google_keys(
    client: AsyncClient, google_certs: StaticCerts
) -> None:
    # Google rotated its keys after the cache was filled.
    google_certs.certs = {"old-key": public_pem(OTHER_KEY), "new-key": public_pem(SIGNING_KEY)}
    response = await post_google(client, google_token(key_id="new-key"))
    assert response.status_code == 200
    assert google_certs.refreshes == 0

    response = await post_google(client, google_token(key_id="unknown-key"))
    assert response.status_code == 401
    assert google_certs.refreshes == 1


# ---------------------------------------------------------------------------
# Invalid tokens


@pytest.mark.parametrize(
    "id_token",
    [
        pytest.param(google_token(iss="https://evil.example.com"), id="wrong-iss"),
        pytest.param(google_token(key=OTHER_KEY), id="bad-signature"),
        pytest.param(google_token(sub=""), id="empty-sub"),
        pytest.param(google_token(email_verified=False), id="email-not-verified"),
        pytest.param("not-a-jwt", id="malformed"),
        pytest.param(
            jwt.encode({"sub": GOOGLE_SUB, "aud": ANDROID_CLIENT_ID}, "s" * 32, algorithm="HS256"),
            id="hs256",
        ),
    ],
)
async def test_rejects_invalid_token(
    client: AsyncClient, db_session: AsyncSession, id_token: str
) -> None:
    before = await user_count(db_session)

    response = await post_google(client, id_token)

    assert response.status_code == 401
    assert error_code(response) == "GOOGLE_TOKEN_INVALID"
    assert await user_count(db_session) == before
    assert await identities(db_session) == []


async def test_rejects_wrong_audience(client: AsyncClient) -> None:
    response = await post_google(client, google_token(aud="other.apps.googleusercontent.com"))

    assert response.status_code == 401
    assert error_code(response) == "GOOGLE_TOKEN_INVALID"


async def test_the_reason_is_logged_but_not_returned(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    id_token = google_token(email_verified=False)

    response = await post_google(client, id_token)

    assert error_code(response) == "GOOGLE_TOKEN_INVALID"
    assert "verified" not in response.text
    (rejected,) = [
        r.getMessage() for r in caplog.records if "google_token_rejected" in r.getMessage()
    ]
    assert "email not verified" in rejected
    assert id_token not in caplog.text


async def test_rejects_expired_token(client: AsyncClient) -> None:
    response = await post_google(client, google_token(expires_in=-60))

    assert response.status_code == 401
    assert error_code(response) == "GOOGLE_TOKEN_INVALID"


@pytest.mark.parametrize(
    "body",
    [
        {"role_hint": "customer"},
        {"id_token": "", "role_hint": "customer"},
        {"id_token": "x", "role_hint": "admin"},
        {"id_token": "x", "role_hint": "merchant_staff"},
        {"id_token": "x"},
    ],
)
async def test_validation_errors(client: AsyncClient, body: dict[str, Any]) -> None:
    response = await client.post(GOOGLE_LOGIN_URL, json=body)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Blocked users


async def test_suspended_user_is_refused(client: AsyncClient, db_session: AsyncSession) -> None:
    tokens = await google_login(client, google_token())
    await db_session.execute(
        update(User).where(User.id == tokens["user"]["id"]).values(status=UserStatus.SUSPENDED)
    )

    response = await post_google(client, google_token())
    refresh = await client.post(REFRESH_URL, json={"refresh_token": tokens["refresh_token"]})
    checkout = await client.post(CHECKOUT_URL, headers=bearer(tokens["access_token"]))

    for blocked in (response, refresh, checkout):
        assert blocked.status_code == 403
        assert error_code(blocked) == "ACCOUNT_SUSPENDED"


async def test_admin_cannot_sign_in_with_google(
    client: AsyncClient, db_session: AsyncSession, user_factory: UserFactory
) -> None:
    admin = await user_factory(role=UserRole.ADMIN, email="ops@example.com")
    db_session.add(
        UserIdentity(
            user_id=admin.id, provider=IdentityProvider.GOOGLE, provider_subject=GOOGLE_SUB
        )
    )
    await db_session.flush()

    response = await post_google(client, google_token())

    assert response.status_code == 403
    assert error_code(response) == "ADMIN_GOOGLE_LOGIN_NOT_ALLOWED"


# ---------------------------------------------------------------------------
# PHONE_REQUIRED


async def test_checkout_requires_a_verified_phone(client: AsyncClient) -> None:
    tokens = await google_login(client, google_token())

    response = await client.post(CHECKOUT_URL, headers=bearer(tokens["access_token"]))

    assert response.status_code == 403
    assert error_code(response) == "PHONE_REQUIRED"


async def test_checkout_allowed_for_phone_user(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await login(client, sms, "0911000222")

    response = await client.post(CHECKOUT_URL, headers=bearer(tokens["access_token"]))

    assert response.status_code == 200
    assert response.json() == {"user_id": tokens["user"]["id"]}


async def test_checkout_without_token_is_unauthorized(client: AsyncClient) -> None:
    response = await client.post(CHECKOUT_URL)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"
