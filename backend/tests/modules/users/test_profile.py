"""GET /me and PATCH /me."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import Language, User, UserRole, UserStatus
from tests.factories import UserFactory

ME_URL = "/api/v1/me"

AuthHeaders = Callable[[User], dict[str, str]]


def error_code(body: dict[str, Any]) -> str:
    code: str = body["error"]["code"]
    return code


# ---------------------------------------------------------------------------
# GET /me


async def test_get_profile(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(
        full_name="Abebe Kebede", email="abebe@example.com", preferred_language=Language.AM
    )

    response = await client.get(ME_URL, headers=auth_headers(user))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(user.id)
    assert body["phone"] == user.phone
    assert body["phone_verified"] is True
    assert body["role"] == "customer"
    assert body["status"] == "active"
    assert body["full_name"] == "Abebe Kebede"
    assert body["email"] == "abebe@example.com"
    assert body["preferred_language"] == "am"
    assert set(body) == {
        "id",
        "phone",
        "phone_verified",
        "role",
        "status",
        "full_name",
        "email",
        "preferred_language",
        "created_at",
        "updated_at",
    }


async def test_get_profile_without_phone(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(phone=None)

    body = (await client.get(ME_URL, headers=auth_headers(user))).json()

    assert body["phone"] is None
    assert body["phone_verified"] is False


async def test_get_profile_unauthorized(client: AsyncClient) -> None:
    response = await client.get(ME_URL)

    assert response.status_code == 401
    assert error_code(response.json()) == "UNAUTHORIZED"


async def test_get_profile_forbidden_for_suspended_user(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(status=UserStatus.SUSPENDED)

    response = await client.get(ME_URL, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response.json()) == "ACCOUNT_SUSPENDED"


# ---------------------------------------------------------------------------
# PATCH /me


async def test_update_profile(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    db_session: AsyncSession,
) -> None:
    user = await user_factory()

    response = await client.patch(
        ME_URL,
        json={
            "full_name": "  Chaltu Tadesse ",
            "email": "chaltu@example.com",
            "preferred_language": "om",
        },
        headers=auth_headers(user),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["full_name"] == "Chaltu Tadesse"
    assert body["email"] == "chaltu@example.com"
    assert body["preferred_language"] == "om"
    await db_session.refresh(user)
    assert (user.full_name, user.email, user.preferred_language) == (
        "Chaltu Tadesse",
        "chaltu@example.com",
        Language.OM,
    )


async def test_update_profile_changes_only_the_fields_sent(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(full_name="Abebe", email="abebe@example.com")

    response = await client.patch(
        ME_URL, json={"preferred_language": "am"}, headers=auth_headers(user)
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["full_name"], body["email"], body["preferred_language"]) == (
        "Abebe",
        "abebe@example.com",
        "am",
    )


async def test_update_profile_removes_email_with_null(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(email="abebe@example.com")

    response = await client.patch(ME_URL, json={"email": None}, headers=auth_headers(user))

    assert response.status_code == 200
    assert response.json()["email"] is None


async def test_update_profile_email_in_use_ignoring_case(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    await user_factory(email="taken@example.com")
    user = await user_factory()

    response = await client.patch(
        ME_URL, json={"email": "TAKEN@example.com"}, headers=auth_headers(user)
    )

    assert response.status_code == 409
    assert error_code(response.json()) == "EMAIL_IN_USE"


async def test_update_profile_own_email_in_other_case(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(email="abebe@example.com")

    response = await client.patch(
        ME_URL, json={"email": "Abebe@Example.com"}, headers=auth_headers(user)
    )

    assert response.status_code == 200
    assert response.json()["email"] == "Abebe@Example.com"


async def test_update_profile_cannot_change_phone(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    db_session: AsyncSession,
) -> None:
    user = await user_factory()
    phone = user.phone

    response = await client.patch(
        ME_URL, json={"phone": "+251911999999", "full_name": "X"}, headers=auth_headers(user)
    )

    assert response.status_code == 422
    assert error_code(response.json()) == "VALIDATION_FAILED"
    await db_session.refresh(user)
    assert user.phone == phone
    assert user.full_name != "X"


@pytest.mark.parametrize(
    "body",
    [
        {"full_name": None},
        {"full_name": "   "},
        {"full_name": "x" * 201},
        {"preferred_language": None},
        {"preferred_language": "fr"},
        {"email": "not-an-email"},
        {"email": "a@b"},
        {"role": "admin"},
    ],
)
async def test_update_profile_validation_error(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    body: dict[str, Any],
) -> None:
    user = await user_factory()

    response = await client.patch(ME_URL, json=body, headers=auth_headers(user))

    assert response.status_code == 422
    assert error_code(response.json()) == "VALIDATION_FAILED"


async def test_update_profile_unauthorized(client: AsyncClient) -> None:
    response = await client.patch(ME_URL, json={"full_name": "X"})

    assert response.status_code == 401


async def test_update_profile_forbidden_for_suspended_user(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(status=UserStatus.SUSPENDED)

    response = await client.patch(ME_URL, json={"full_name": "X"}, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response.json()) == "ACCOUNT_SUSPENDED"


async def test_admin_cannot_change_email_here(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    admin = await user_factory(role=UserRole.ADMIN, email="ops@example.com")

    response = await client.patch(
        ME_URL, json={"email": "other@example.com"}, headers=auth_headers(admin)
    )

    assert response.status_code == 403
    assert error_code(response.json()) == "ADMIN_EMAIL_CHANGE_NOT_ALLOWED"


async def test_admin_can_change_name_and_language(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    admin = await user_factory(role=UserRole.ADMIN, email="ops@example.com")

    response = await client.patch(
        ME_URL,
        json={"full_name": "Ops", "preferred_language": "am", "email": "ops@example.com"},
        headers=auth_headers(admin),
    )

    assert response.status_code == 200
    assert response.json()["email"] == "ops@example.com"
