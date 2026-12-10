import re
from typing import Any

from httpx import AsyncClient, Response
from redis.asyncio import Redis

from app.core.sms import InMemorySmsAdapter

OTP_REQUEST_URL = "/api/v1/auth/otp/request"
OTP_VERIFY_URL = "/api/v1/auth/otp/verify"
REFRESH_URL = "/api/v1/auth/refresh"
LOGOUT_URL = "/api/v1/auth/logout"
ADMIN_LOGIN_URL = "/api/v1/auth/admin/login"
GOOGLE_LOGIN_URL = "/api/v1/auth/google"
ME_PHONE_OTP_REQUEST_URL = "/api/v1/me/phone/otp/request"
ME_PHONE_OTP_VERIFY_URL = "/api/v1/me/phone/otp/verify"
ME_GOOGLE_IDENTITY_URL = "/api/v1/me/identities/google"

_CODE_IN_SMS = re.compile(r"\b(\d{6})\b")


def code_from(sms: InMemorySmsAdapter) -> str:
    match = _CODE_IN_SMS.search(sms.outbox[-1].text)
    assert match is not None
    return match.group(1)


async def request_code(client: AsyncClient, sms: InMemorySmsAdapter, phone: str) -> str:
    response = await client.post(OTP_REQUEST_URL, json={"phone": phone, "purpose": "login"})
    assert response.status_code == 200, response.text
    return code_from(sms)


async def allow_resend(redis: Redis, phone: str) -> None:
    """Skip the 60 s resend wait for ``phone`` (E.164)."""
    await redis.delete(f"rl:otp:phone:resend:{phone}")


async def verify(
    client: AsyncClient,
    phone: str,
    code: str,
    *,
    role_hint: str = "customer",
    device_id: str | None = None,
) -> Response:
    return await client.post(
        OTP_VERIFY_URL,
        json={"phone": phone, "code": code, "role_hint": role_hint, "device_id": device_id},
    )


async def login(
    client: AsyncClient,
    sms: InMemorySmsAdapter,
    phone: str,
    *,
    role_hint: str = "customer",
    device_id: str | None = None,
) -> dict[str, Any]:
    code = await request_code(client, sms, phone)
    response = await verify(client, phone, code, role_hint=role_hint, device_id=device_id)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def google_login(
    client: AsyncClient, id_token: str, *, role_hint: str = "customer"
) -> dict[str, Any]:
    response = await client.post(
        GOOGLE_LOGIN_URL, json={"id_token": id_token, "role_hint": role_hint}
    )
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code
