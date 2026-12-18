import asyncio
from collections.abc import Callable
from datetime import UTC, datetime

import jwt
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ExternalServiceError
from app.core.sms import InMemorySmsAdapter, get_sms_adapter
from app.modules.auth import redis_store
from app.modules.auth.models import RefreshToken
from app.modules.auth.security import hash_refresh_token
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.auth.helpers import (
    OTP_REQUEST_URL,
    allow_resend,
    error_code,
    request_code,
    verify,
)

PHONE = "+251911000111"
LOCAL_PHONE = "0911000111"


async def post_request(client: AsyncClient, phone: str = LOCAL_PHONE) -> Response:
    return await client.post(OTP_REQUEST_URL, json={"phone": phone, "purpose": "login"})


# ---------------------------------------------------------------------------
# POST /auth/otp/request


async def test_request_sends_code_and_stores_only_its_hash(
    client: AsyncClient, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    response = await client.post(OTP_REQUEST_URL, json={"phone": LOCAL_PHONE, "purpose": "login"})

    assert response.status_code == 200
    assert response.json() == {"expires_in": 300, "resend_after": 60, "test_code": None}
    assert [m.phone for m in sms.outbox] == [PHONE]
    code = sms.outbox[0].text.split()[0]  # the code comes first
    assert code.isdigit()

    key = redis_store.otp_key("login", PHONE)
    stored = await redis.hgetall(key)
    assert set(stored) == {b"hash", b"attempts"}
    assert code.encode() not in stored[b"hash"]
    assert len(stored[b"hash"]) == 64
    assert 295 <= await redis.ttl(key) <= 300


@pytest.mark.parametrize("env", ["dev", "staging"])
async def test_request_returns_the_code_when_otp_show_code_is_on(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    use_settings: Callable[..., Settings],
    env: str,
) -> None:
    use_settings(env=env, otp_show_code=True)

    response = await post_request(client)

    assert response.status_code == 200
    sent_code = sms.outbox[0].text.split()[0]
    assert response.json()["test_code"] == sent_code

    signed_in = await verify(client, PHONE, response.json()["test_code"])
    assert signed_in.status_code == 200


async def test_request_response_is_the_same_for_existing_and_new_phones(
    client: AsyncClient, user_factory: UserFactory
) -> None:
    await user_factory(phone=PHONE)

    existing = await post_request(client, LOCAL_PHONE)
    new = await post_request(client, "0911999888")

    assert existing.status_code == new.status_code == 200
    assert existing.json() == new.json()


@pytest.mark.parametrize("phone", ["0911000111", "+251911000111", "251911000111", " 0911000111 "])
async def test_request_accepts_ethiopian_formats(
    client: AsyncClient, sms: InMemorySmsAdapter, phone: str
) -> None:
    response = await post_request(client, phone)

    assert response.status_code == 200
    assert sms.outbox[0].phone == PHONE


@pytest.mark.parametrize(
    "phone", ["0811000111", "091100011", "+12025550123", "0911 000 111", "+251811000111", "abc"]
)
async def test_request_rejects_invalid_phone(
    client: AsyncClient, sms: InMemorySmsAdapter, phone: str
) -> None:
    response = await post_request(client, phone)

    assert response.status_code == 422
    assert error_code(response) == "INVALID_PHONE"
    assert sms.outbox == []


@pytest.mark.parametrize(
    "body", [{"phone": LOCAL_PHONE, "purpose": "signup"}, {"purpose": "login"}, {"phone": ""}]
)
async def test_request_validation_error(client: AsyncClient, body: dict[str, str]) -> None:
    response = await client.post(OTP_REQUEST_URL, json=body)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_request_twice_within_60_seconds_is_rate_limited(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    await post_request(client)

    response = await post_request(client)

    assert response.status_code == 429
    assert error_code(response) == "RATE_LIMITED"
    assert 0 < response.json()["error"]["details"]["retry_after"] <= 60
    assert len(sms.outbox) == 1


async def test_request_limited_to_5_per_hour_per_phone(
    client: AsyncClient, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    for _ in range(5):
        assert (await post_request(client)).status_code == 200
        await allow_resend(redis, PHONE)

    response = await post_request(client)

    assert response.status_code == 429
    assert response.json()["error"]["details"]["retry_after"] > 60
    assert len(sms.outbox) == 5
    # Other phones are not affected.
    assert (await post_request(client, "0911000222")).status_code == 200


async def test_request_limited_to_20_per_hour_per_ip(
    app: FastAPI, client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    for n in range(20):
        response = await post_request(client, f"09110010{n:02d}")
        assert response.status_code == 200

    response = await post_request(client, "0911002000")

    assert response.status_code == 429
    assert error_code(response) == "RATE_LIMITED"
    assert len(sms.outbox) == 20

    # Another IP is not affected, and the refused request did not use up the phone's quota.
    transport = ASGITransport(app=app, client=("10.0.0.2", 4321))
    async with AsyncClient(transport=transport, base_url="http://test") as other_ip:
        response = await post_request(other_ip, "0911002000")
    assert response.status_code == 200


async def test_request_deletes_code_when_sms_fails(
    app: FastAPI, client: AsyncClient, redis: Redis
) -> None:
    class FailingSms:
        async def send_sms(self, phone: str, text: str) -> None:
            raise ExternalServiceError()

    app.dependency_overrides[get_sms_adapter] = FailingSms

    response = await post_request(client)

    assert response.status_code == 502
    assert await redis.exists(redis_store.otp_key("login", PHONE)) == 0


# ---------------------------------------------------------------------------
# POST /auth/otp/verify


async def test_verify_creates_new_user_and_returns_tokens(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    db_session: AsyncSession,
    settings: Settings,
) -> None:
    code = await request_code(client, sms, LOCAL_PHONE)

    response = await verify(client, LOCAL_PHONE, code, role_hint="courier", device_id="pixel-7")

    assert response.status_code == 200
    body = response.json()
    assert body["is_new_user"] is True
    assert body["token_type"] == "bearer"
    assert body["access_token_expires_in"] == 15 * 60
    assert body["refresh_token_expires_in"] == 30 * 24 * 3600
    assert body["user"]["phone"] == PHONE
    assert body["user"]["role"] == "courier"
    assert body["user"]["status"] == "active"

    claims = jwt.decode(
        body["access_token"], settings.jwt_access_secret.get_secret_value(), algorithms=["HS256"]
    )
    assert claims["sub"] == body["user"]["id"]
    assert claims["role"] == "courier"
    assert claims["type"] == "access"
    assert claims["exp"] - claims["iat"] == 15 * 60

    user = await db_session.scalar(select(User).where(User.phone == PHONE))
    assert user is not None
    assert user.role is UserRole.COURIER
    assert user.last_login_at is not None

    token = await db_session.scalar(select(RefreshToken).where(RefreshToken.user_id == user.id))
    assert token is not None
    assert token.token_hash == hash_refresh_token(body["refresh_token"])
    assert token.token_hash != body["refresh_token"]
    assert token.device_id == "pixel-7"
    assert token.revoked_at is None
    remaining = token.expires_at - datetime.now(UTC)
    assert 29 * 24 * 3600 < remaining.total_seconds() <= 30 * 24 * 3600


async def test_verify_existing_user_keeps_role(
    client: AsyncClient, sms: InMemorySmsAdapter, user_factory: UserFactory
) -> None:
    user = await user_factory(phone=PHONE, role=UserRole.MERCHANT_OWNER)
    code = await request_code(client, sms, LOCAL_PHONE)

    response = await verify(client, "+251911000111", code, role_hint="customer")

    assert response.status_code == 200
    body = response.json()
    assert body["is_new_user"] is False
    assert body["user"]["id"] == str(user.id)
    assert body["user"]["role"] == "merchant_owner"


async def test_verify_code_is_single_use(client: AsyncClient, sms: InMemorySmsAdapter) -> None:
    code = await request_code(client, sms, LOCAL_PHONE)
    assert (await verify(client, LOCAL_PHONE, code)).status_code == 200

    response = await verify(client, LOCAL_PHONE, code)

    assert response.status_code == 401
    assert error_code(response) == "OTP_EXPIRED"


async def test_verify_wrong_code_reports_attempts_remaining(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    code = await request_code(client, sms, LOCAL_PHONE)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"

    response = await verify(client, LOCAL_PHONE, wrong)

    assert response.status_code == 401
    assert error_code(response) == "OTP_INVALID"
    assert response.json()["error"]["details"] == {"attempts_remaining": 4}


async def test_verify_correct_code_after_4_wrong_attempts_succeeds(
    client: AsyncClient, sms: InMemorySmsAdapter
) -> None:
    code = await request_code(client, sms, LOCAL_PHONE)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    for _ in range(4):
        assert (await verify(client, LOCAL_PHONE, wrong)).status_code == 401

    assert (await verify(client, LOCAL_PHONE, code)).status_code == 200


async def test_verify_5_wrong_attempts_invalidate_the_code(
    client: AsyncClient, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    code = await request_code(client, sms, LOCAL_PHONE)
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    for remaining in (4, 3, 2, 1):
        response = await verify(client, LOCAL_PHONE, wrong)
        assert response.json()["error"]["details"] == {"attempts_remaining": remaining}

    fifth = await verify(client, LOCAL_PHONE, wrong)

    assert fifth.status_code == 429
    assert error_code(fifth) == "OTP_ATTEMPTS_EXCEEDED"
    assert await redis.exists(redis_store.otp_key("login", PHONE)) == 0
    # Even the right code no longer works.
    response = await verify(client, LOCAL_PHONE, code)
    assert response.status_code == 401
    assert error_code(response) == "OTP_EXPIRED"


async def test_verify_expired_code_is_rejected(
    client: AsyncClient, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    code = await request_code(client, sms, LOCAL_PHONE)
    key = redis_store.otp_key("login", PHONE)
    assert 295 <= await redis.ttl(key) <= 300
    # Fast-forward to the end of the 5-minute lifetime.
    await redis.pexpire(key, 1)
    await asyncio.sleep(0.01)

    response = await verify(client, LOCAL_PHONE, code)

    assert response.status_code == 401
    assert error_code(response) == "OTP_EXPIRED"


async def test_verify_without_request_is_rejected(client: AsyncClient) -> None:
    response = await verify(client, LOCAL_PHONE, "123456")

    assert response.status_code == 401
    assert error_code(response) == "OTP_EXPIRED"


async def test_new_code_replaces_the_previous_one(
    client: AsyncClient, sms: InMemorySmsAdapter, redis: Redis
) -> None:
    first = await request_code(client, sms, LOCAL_PHONE)
    await allow_resend(redis, PHONE)
    second = await request_code(client, sms, LOCAL_PHONE)

    if first != second:
        response = await verify(client, LOCAL_PHONE, first)
        assert error_code(response) == "OTP_INVALID"
    assert (await verify(client, LOCAL_PHONE, second)).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {"phone": LOCAL_PHONE, "code": "12345", "role_hint": "customer"},
        {"phone": LOCAL_PHONE, "code": "12345a", "role_hint": "customer"},
        {"phone": LOCAL_PHONE, "code": "123456", "role_hint": "admin"},
        {"phone": LOCAL_PHONE, "code": "123456", "role_hint": "merchant_staff"},
        {"phone": LOCAL_PHONE, "code": "123456"},
    ],
)
async def test_verify_validation_error(client: AsyncClient, body: dict[str, str]) -> None:
    response = await client.post("/api/v1/auth/otp/verify", json=body)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_verify_invalid_phone(client: AsyncClient) -> None:
    response = await verify(client, "12345", "123456")

    assert response.status_code == 422
    assert error_code(response) == "INVALID_PHONE"


async def test_verify_suspended_user_is_forbidden(
    client: AsyncClient, sms: InMemorySmsAdapter, user_factory: UserFactory
) -> None:
    await user_factory(phone=PHONE, status=UserStatus.SUSPENDED)
    code = await request_code(client, sms, LOCAL_PHONE)

    response = await verify(client, LOCAL_PHONE, code)

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"


async def test_verify_admin_phone_is_forbidden(
    client: AsyncClient, sms: InMemorySmsAdapter, user_factory: UserFactory
) -> None:
    await user_factory(phone=PHONE, role=UserRole.ADMIN, email="ops@example.com")
    code = await request_code(client, sms, LOCAL_PHONE)

    response = await verify(client, LOCAL_PHONE, code)

    assert response.status_code == 403
    assert error_code(response) == "ADMIN_OTP_LOGIN_NOT_ALLOWED"


# ---------------------------------------------------------------------------
# Dev test login: +251900000000 / 000000


async def test_dev_test_phone_accepts_000000_in_dev(client: AsyncClient) -> None:
    response = await verify(client, "0900000000", "000000")

    assert response.status_code == 200
    assert response.json()["user"]["phone"] == "+251900000000"


async def test_dev_test_code_only_works_for_the_test_phone(client: AsyncClient) -> None:
    response = await verify(client, "0900000001", "000000")

    assert response.status_code == 401
    assert error_code(response) == "OTP_EXPIRED"


@pytest.mark.parametrize("env", ["prod", "staging"])
async def test_dev_test_code_is_rejected_outside_dev(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    use_settings: Callable[..., Settings],
    env: str,
) -> None:
    use_settings(env=env, sms_provider="gateway")

    without_request = await verify(client, "+251900000000", "000000")

    assert without_request.status_code == 401
    assert error_code(without_request) == "OTP_EXPIRED"

    # Not even while a real code for that phone is pending.
    real_code = await request_code(client, sms, "0900000000")
    with_request = await verify(client, "+251900000000", "000000")
    if real_code != "000000":
        assert with_request.status_code == 401
        assert error_code(with_request) == "OTP_INVALID"
