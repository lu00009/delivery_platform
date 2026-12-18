"""The signed-in user's login methods: /me/phone/otp/* and /me/identities/google."""

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.sms import InMemorySmsAdapter
from app.modules.auth import redis_store
from app.modules.auth.models import UserIdentity
from app.modules.auth.security import create_access_token
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.auth.conftest import CHECKOUT_URL
from tests.modules.auth.google_tokens import google_token
from tests.modules.auth.helpers import (
    GOOGLE_LOGIN_URL,
    ME_GOOGLE_IDENTITY_URL,
    ME_PHONE_OTP_REQUEST_URL,
    ME_PHONE_OTP_VERIFY_URL,
    allow_resend,
    bearer,
    code_from,
    error_code,
    google_login,
    login,
    request_code,
    verify,
)

PHONE = "+251911000333"
LOCAL_PHONE = "0911000333"


async def google_user(client: AsyncClient, sub: str = "google-sub-1") -> dict[str, Any]:
    return await google_login(client, google_token(sub=sub))


async def request_phone_code(
    client: AsyncClient, sms: InMemorySmsAdapter, token: str, phone: str = LOCAL_PHONE
) -> str:
    response = await client.post(
        ME_PHONE_OTP_REQUEST_URL, json={"phone": phone}, headers=bearer(token)
    )
    assert response.status_code == 200, response.text
    return code_from(sms)


async def verify_phone(
    client: AsyncClient, token: str, code: str, phone: str = LOCAL_PHONE
) -> Response:
    return await client.post(
        ME_PHONE_OTP_VERIFY_URL, json={"phone": phone, "code": code}, headers=bearer(token)
    )


async def link(client: AsyncClient, token: str, id_token: str) -> Response:
    return await client.post(
        ME_GOOGLE_IDENTITY_URL, json={"id_token": id_token}, headers=bearer(token)
    )


async def suspend(session: AsyncSession, user_id: str) -> None:
    await session.execute(
        update(User).where(User.id == user_id).values(status=UserStatus.SUSPENDED)
    )


# ---------------------------------------------------------------------------
# POST /me/phone/otp/request


async def test_phone_request_sends_a_phone_link_code(
    client: AsyncClient, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    tokens = await google_user(client)

    response = await client.post(
        ME_PHONE_OTP_REQUEST_URL,
        json={"phone": LOCAL_PHONE},
        headers=bearer(tokens["access_token"]),
    )

    assert response.status_code == 200
    assert response.json() == {"expires_in": 300, "resend_after": 60, "test_code": None}
    assert [m.phone for m in sms.outbox] == [PHONE]
    assert await redis.exists(redis_store.otp_key("phone_link", PHONE))
    assert not await redis.exists(redis_store.otp_key("login", PHONE))


async def test_phone_request_shares_the_login_rate_limits(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await google_user(client)
    await request_code(client, sms, LOCAL_PHONE)  # a login code, just sent

    response = await client.post(
        ME_PHONE_OTP_REQUEST_URL,
        json={"phone": LOCAL_PHONE},
        headers=bearer(tokens["access_token"]),
    )

    assert response.status_code == 429
    assert error_code(response) == "RATE_LIMITED"


async def test_phone_request_refused_when_phone_already_verified(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await login(client, sms, LOCAL_PHONE)
    sent = len(sms.outbox)

    response = await client.post(
        ME_PHONE_OTP_REQUEST_URL,
        json={"phone": "0911000444"},
        headers=bearer(tokens["access_token"]),
    )

    assert response.status_code == 409
    assert error_code(response) == "PHONE_ALREADY_VERIFIED"
    assert len(sms.outbox) == sent


@pytest.mark.parametrize("body", [{}, {"phone": ""}, {"phone": "12345"}])
async def test_phone_request_validation_error(client: AsyncClient, body: dict[str, Any]) -> None:
    tokens = await google_user(client)

    response = await client.post(
        ME_PHONE_OTP_REQUEST_URL, json=body, headers=bearer(tokens["access_token"])
    )

    assert response.status_code == 422


async def test_phone_request_unauthorized(client: AsyncClient) -> None:
    response = await client.post(ME_PHONE_OTP_REQUEST_URL, json={"phone": LOCAL_PHONE})

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


async def test_phone_request_forbidden_for_suspended_user(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tokens = await google_user(client)
    await suspend(db_session, tokens["user"]["id"])

    response = await client.post(
        ME_PHONE_OTP_REQUEST_URL,
        json={"phone": LOCAL_PHONE},
        headers=bearer(tokens["access_token"]),
    )

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"


# ---------------------------------------------------------------------------
# POST /me/phone/otp/verify


async def test_verified_phone_unblocks_checkout_and_phone_login(
    client: AsyncClient, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    tokens = await google_user(client)
    headers = bearer(tokens["access_token"])
    assert (await client.post(CHECKOUT_URL, headers=headers)).status_code == 403

    response = await verify_phone(
        client,
        tokens["access_token"],
        await request_phone_code(client, sms, tokens["access_token"]),
    )

    assert response.status_code == 200, response.text
    assert response.json()["id"] == tokens["user"]["id"]
    assert response.json()["phone"] == PHONE
    assert response.json()["phone_verified"] is True
    # The same access token now passes the guard (it is checked against the DB).
    assert (await client.post(CHECKOUT_URL, headers=headers)).status_code == 200
    # And the phone now signs in to the same account.
    await allow_resend(redis, PHONE)
    by_phone = await login(client, sms, LOCAL_PHONE)
    assert by_phone["user"]["id"] == tokens["user"]["id"]
    assert by_phone["is_new_user"] is False


async def test_phone_in_use_is_refused_without_merging(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    owner = await user_factory(phone=PHONE)
    tokens = await google_user(client)
    code = await request_phone_code(client, sms, tokens["access_token"])

    response = await verify_phone(client, tokens["access_token"], code)

    assert response.status_code == 409
    assert error_code(response) == "PHONE_IN_USE"
    google_account = await db_session.get(User, tokens["user"]["id"])
    assert google_account is not None
    await db_session.refresh(google_account)
    assert google_account.phone is None
    [identity] = (await db_session.scalars(select(UserIdentity))).all()
    assert identity.user_id != owner.id


async def test_login_code_is_not_accepted_for_phone_link(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await google_user(client)
    login_code = await request_code(client, sms, LOCAL_PHONE)

    response = await verify_phone(client, tokens["access_token"], login_code)

    assert response.status_code == 401
    assert error_code(response) == "OTP_EXPIRED"


async def test_phone_link_code_is_not_accepted_for_login(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await google_user(client)
    code = await request_phone_code(client, sms, tokens["access_token"])

    response = await verify(client, LOCAL_PHONE, code)

    assert response.status_code == 401
    assert error_code(response) == "OTP_EXPIRED"


async def test_phone_verify_wrong_code(client: AsyncClient, sms: InMemorySmsAdapter) -> None:
    tokens = await google_user(client)
    code = await request_phone_code(client, sms, tokens["access_token"])
    wrong = "000001" if code != "000001" else "000002"

    response = await verify_phone(client, tokens["access_token"], wrong)

    assert response.status_code == 401
    assert error_code(response) == "OTP_INVALID"
    assert response.json()["error"]["details"] == {"attempts_remaining": 4}


@pytest.mark.parametrize(
    "body", [{"phone": LOCAL_PHONE}, {"phone": LOCAL_PHONE, "code": "12345"}, {"code": "123456"}]
)
async def test_phone_verify_validation_error(client: AsyncClient, body: dict[str, Any]) -> None:
    tokens = await google_user(client)

    response = await client.post(
        ME_PHONE_OTP_VERIFY_URL, json=body, headers=bearer(tokens["access_token"])
    )

    assert response.status_code == 422


async def test_phone_verify_unauthorized(client: AsyncClient) -> None:
    response = await client.post(
        ME_PHONE_OTP_VERIFY_URL, json={"phone": LOCAL_PHONE, "code": "123456"}
    )

    assert response.status_code == 401


async def test_phone_verify_forbidden_for_suspended_user(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await google_user(client)
    code = await request_phone_code(client, sms, tokens["access_token"])
    await suspend(db_session, tokens["user"]["id"])

    response = await verify_phone(client, tokens["access_token"], code)

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"


# ---------------------------------------------------------------------------
# POST /me/identities/google


async def test_link_google_to_phone_account(client: AsyncClient, sms: InMemorySmsAdapter) -> None:
    tokens = await login(client, sms, LOCAL_PHONE, role_hint="merchant_owner")

    response = await link(client, tokens["access_token"], google_token(sub="link-me"))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider"] == "google"
    assert body["email"] == "abebe@example.com"
    assert body["email_verified"] is True
    # Google now signs in to the phone account.
    by_google = await google_login(client, google_token(sub="link-me"), role_hint="courier")
    assert by_google["is_new_user"] is False
    assert by_google["user"]["id"] == tokens["user"]["id"]
    assert by_google["user"]["phone_verified"] is True
    assert by_google["user"]["role"] == "merchant_owner"


async def test_link_same_google_account_again_is_a_no_op(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await login(client, sms, LOCAL_PHONE)
    first = await link(client, tokens["access_token"], google_token(sub="link-me"))

    second = await link(client, tokens["access_token"], google_token(sub="link-me"))

    assert second.status_code == 200
    assert second.json() == first.json()


async def test_link_google_account_of_another_user(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    await google_user(client, sub="taken")
    tokens = await login(client, sms, LOCAL_PHONE)

    response = await link(client, tokens["access_token"], google_token(sub="taken"))

    assert response.status_code == 409
    assert error_code(response) == "GOOGLE_ACCOUNT_IN_USE"


async def test_link_second_google_account(client: AsyncClient, sms: InMemorySmsAdapter) -> None:
    tokens = await login(client, sms, LOCAL_PHONE)
    await link(client, tokens["access_token"], google_token(sub="first"))

    response = await link(client, tokens["access_token"], google_token(sub="second"))

    assert response.status_code == 409
    assert error_code(response) == "GOOGLE_ALREADY_LINKED"


async def test_link_rejects_invalid_google_token(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await login(client, sms, LOCAL_PHONE)

    response = await link(client, tokens["access_token"], google_token(expires_in=-60))

    assert response.status_code == 401
    assert error_code(response) == "GOOGLE_TOKEN_INVALID"


@pytest.mark.parametrize("body", [{}, {"id_token": ""}])
async def test_link_validation_error(
    client: AsyncClient, sms: InMemorySmsAdapter, body: dict[str, Any]
) -> None:
    tokens = await login(client, sms, LOCAL_PHONE)

    response = await client.post(
        ME_GOOGLE_IDENTITY_URL, json=body, headers=bearer(tokens["access_token"])
    )

    assert response.status_code == 422


async def test_link_unauthorized(client: AsyncClient) -> None:
    response = await client.post(ME_GOOGLE_IDENTITY_URL, json={"id_token": google_token()})

    assert response.status_code == 401


async def test_admin_cannot_link_google(
    client: AsyncClient, user_factory: UserFactory, settings: Settings
) -> None:
    admin = await user_factory(role=UserRole.ADMIN, email="ops@example.com")
    token = create_access_token(settings, user_id=admin.id, role=admin.role, now=datetime.now(UTC))

    response = await link(client, token, google_token())

    assert response.status_code == 403
    assert error_code(response) == "ADMIN_GOOGLE_LOGIN_NOT_ALLOWED"


# ---------------------------------------------------------------------------
# DELETE /me/identities/google


async def test_unlink_google_from_phone_account(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, LOCAL_PHONE)
    await link(client, tokens["access_token"], google_token(sub="link-me"))

    response = await client.delete(ME_GOOGLE_IDENTITY_URL, headers=bearer(tokens["access_token"]))

    assert response.status_code == 204
    assert (await db_session.scalars(select(UserIdentity))).all() == []
    # The Google account no longer reaches the phone account.
    again = await client.post(
        GOOGLE_LOGIN_URL, json={"id_token": google_token(sub="link-me"), "role_hint": "customer"}
    )
    assert again.json()["user"]["id"] != tokens["user"]["id"]


async def test_unlink_refused_when_google_is_the_only_login(client: AsyncClient) -> None:
    tokens = await google_user(client)

    response = await client.delete(ME_GOOGLE_IDENTITY_URL, headers=bearer(tokens["access_token"]))

    assert response.status_code == 409
    assert error_code(response) == "LAST_LOGIN_METHOD"


async def test_unlink_allowed_after_phone_verified(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    tokens = await google_user(client)
    code = await request_phone_code(client, sms, tokens["access_token"])
    assert (await verify_phone(client, tokens["access_token"], code)).status_code == 200

    response = await client.delete(ME_GOOGLE_IDENTITY_URL, headers=bearer(tokens["access_token"]))

    assert response.status_code == 204


async def test_unlink_without_linked_google(client: AsyncClient, sms: InMemorySmsAdapter) -> None:
    tokens = await login(client, sms, LOCAL_PHONE)

    response = await client.delete(ME_GOOGLE_IDENTITY_URL, headers=bearer(tokens["access_token"]))

    assert response.status_code == 404
    assert error_code(response) == "IDENTITY_NOT_FOUND"


async def test_unlink_unauthorized(client: AsyncClient) -> None:
    response = await client.delete(ME_GOOGLE_IDENTITY_URL)

    assert response.status_code == 401
