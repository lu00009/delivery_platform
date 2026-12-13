"""POST /devices (upsert by FCM token) and DELETE /devices (on logout)."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.devices.models import Device, DeviceApp, DevicePlatform
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory

DEVICES_URL = "/api/v1/devices"
TOKEN = "fcm-token-" + "a" * 140

AuthHeaders = Callable[[User], dict[str, str]]


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


async def register(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    token: str = TOKEN,
    platform: str = "android",
    app: str = "customer",
) -> Response:
    return await client.post(
        DEVICES_URL, json={"fcm_token": token, "platform": platform, "app": app}, headers=headers
    )


async def unregister(client: AsyncClient, headers: dict[str, str], token: str = TOKEN) -> Response:
    return await client.request("DELETE", DEVICES_URL, json={"fcm_token": token}, headers=headers)


async def devices(session: AsyncSession) -> list[Device]:
    return list(
        await session.scalars(
            select(Device).execution_options(populate_existing=True).order_by(Device.created_at)
        )
    )


@pytest.fixture
async def customer(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.CUSTOMER)


@pytest.fixture
def headers(customer: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(customer)


# ---------------------------------------------------------------------------
# POST /devices


async def test_register_device(
    client: AsyncClient, headers: dict[str, str], customer: User, db_session: AsyncSession
) -> None:
    response = await register(client, headers, platform="ios")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["platform"] == "ios"
    assert body["app"] == "customer"
    assert "fcm_token" not in body
    [device] = await devices(db_session)
    assert str(device.id) == body["id"]
    assert (device.user_id, device.fcm_token, device.platform, device.app) == (
        customer.id,
        TOKEN,
        DevicePlatform.IOS,
        DeviceApp.CUSTOMER,
    )


async def test_register_same_token_again_updates_the_row(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    first = (await register(client, headers, platform="android")).json()

    second = await register(client, headers, platform="web")

    assert second.status_code == 200
    assert second.json()["id"] == first["id"]
    [device] = await devices(db_session)
    assert device.platform is DevicePlatform.WEB


async def test_register_token_of_another_user_moves_it(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    db_session: AsyncSession,
) -> None:
    await register(client, headers)
    courier = await user_factory(role=UserRole.COURIER)

    response = await register(client, auth_headers(courier), app="courier")

    assert response.status_code == 200
    [device] = await devices(db_session)
    assert (device.user_id, device.app) == (courier.id, DeviceApp.COURIER)


async def test_a_user_can_have_several_devices(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await register(client, headers, token="phone-token")
    await register(client, headers, token="tablet-token", platform="ios")

    assert [d.fcm_token for d in await devices(db_session)] == ["phone-token", "tablet-token"]


@pytest.mark.parametrize(
    ("role", "app_name"),
    [
        (UserRole.COURIER, "courier"),
        (UserRole.MERCHANT_OWNER, "merchant"),
        (UserRole.MERCHANT_STAFF, "merchant"),
    ],
)
async def test_register_in_each_app(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
    app_name: str,
) -> None:
    user = await user_factory(role=role)

    response = await register(client, auth_headers(user), app=app_name)

    assert response.status_code == 200


@pytest.mark.parametrize(
    ("role", "app_name"),
    [
        (UserRole.CUSTOMER, "courier"),
        (UserRole.CUSTOMER, "merchant"),
        (UserRole.COURIER, "customer"),
        (UserRole.MERCHANT_OWNER, "courier"),
        (UserRole.ADMIN, "customer"),
    ],
)
async def test_register_for_another_roles_app_is_forbidden(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    db_session: AsyncSession,
    role: UserRole,
    app_name: str,
) -> None:
    user = await user_factory(
        role=role, email="ops@example.com" if role is UserRole.ADMIN else None
    )

    response = await register(client, auth_headers(user), app=app_name)

    assert response.status_code == 403
    assert error_code(response) == "APP_ROLE_MISMATCH"
    assert await devices(db_session) == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"platform": "android", "app": "customer"},
        {"fcm_token": "", "platform": "android", "app": "customer"},
        {"fcm_token": "x" * 1025, "platform": "android", "app": "customer"},
        {"fcm_token": TOKEN, "platform": "symbian", "app": "customer"},
        {"fcm_token": TOKEN, "platform": "android", "app": "admin"},
        {"fcm_token": TOKEN, "platform": "android"},
        {"fcm_token": TOKEN, "platform": "android", "app": "customer", "user_id": "x"},
    ],
)
async def test_register_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.post(DEVICES_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_register_unauthorized(client: AsyncClient) -> None:
    response = await register(client, {})

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


async def test_register_forbidden_for_suspended_user(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(status=UserStatus.SUSPENDED)

    response = await register(client, auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"


# ---------------------------------------------------------------------------
# DELETE /devices


async def test_unregister_device(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await register(client, headers, token="keep-me")
    await register(client, headers)

    response = await unregister(client, headers)

    assert response.status_code == 204
    assert [d.fcm_token for d in await devices(db_session)] == ["keep-me"]


async def test_unregister_unknown_token(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await unregister(client, headers, token="never-registered")

    assert response.status_code == 204


async def test_unregister_leaves_another_users_token(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    db_session: AsyncSession,
) -> None:
    await register(client, headers)
    other = await user_factory()

    response = await unregister(client, auth_headers(other))

    assert response.status_code == 204
    assert len(await devices(db_session)) == 1


@pytest.mark.parametrize("body", [{}, {"fcm_token": ""}, {"token": TOKEN}])
async def test_unregister_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.request("DELETE", DEVICES_URL, json=body, headers=headers)

    assert response.status_code == 422


async def test_unregister_unauthorized(client: AsyncClient) -> None:
    response = await unregister(client, {})

    assert response.status_code == 401
