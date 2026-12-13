from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import APIRouter, Depends, FastAPI
from httpx import AsyncClient
from pydantic import BaseModel, SecretStr
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.sms import InMemorySmsAdapter
from app.db.ids import uuid7
from app.modules.auth.dependencies import CurrentUser, require_roles
from app.modules.auth.security import create_access_token
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.auth.helpers import REFRESH_URL, bearer, error_code, login

ME_URL = "/api/v1/_test/auth/me"
COURIERS_URL = "/api/v1/_test/auth/couriers"


class Me(BaseModel):
    id: str
    role: str


router = APIRouter(prefix="/api/v1/_test/auth")


@router.get("/me", response_model=Me)
async def me(user: CurrentUser) -> Me:
    return Me(id=str(user.id), role=user.role.value)


@router.get("/couriers", response_model=Me)
async def couriers_only(
    user: User = Depends(require_roles(UserRole.COURIER, UserRole.ADMIN)),  # noqa: B008
) -> Me:
    return Me(id=str(user.id), role=user.role.value)


@pytest.fixture(autouse=True)
def _routes(app: FastAPI) -> None:
    app.include_router(router)


def token_for(settings: Settings, user: User, *, now: datetime | None = None) -> str:
    return create_access_token(
        settings, user_id=user.id, role=user.role, now=now or datetime.now(UTC)
    )


async def test_current_user_from_valid_token(
    client: AsyncClient, settings: Settings, user_factory: UserFactory
) -> None:
    user = await user_factory()

    response = await client.get(ME_URL, headers=bearer(token_for(settings, user)))

    assert response.status_code == 200
    assert response.json() == {"id": str(user.id), "role": "customer"}


async def test_missing_token_is_unauthorized(client: AsyncClient) -> None:
    response = await client.get(ME_URL)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


async def test_non_bearer_scheme_is_unauthorized(client: AsyncClient) -> None:
    response = await client.get(ME_URL, headers={"Authorization": "Basic dXNlcjpwYXNz"})

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


async def test_expired_token(
    client: AsyncClient, settings: Settings, user_factory: UserFactory
) -> None:
    user = await user_factory()
    token = token_for(settings, user, now=datetime.now(UTC) - timedelta(minutes=16))

    response = await client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401
    assert error_code(response) == "TOKEN_EXPIRED"


async def test_token_is_valid_for_15_minutes(
    client: AsyncClient, settings: Settings, user_factory: UserFactory
) -> None:
    user = await user_factory()
    token = token_for(settings, user, now=datetime.now(UTC) - timedelta(minutes=14))

    assert (await client.get(ME_URL, headers=bearer(token))).status_code == 200


@pytest.mark.parametrize(
    "token",
    [
        "garbage",
        jwt.encode({"sub": str(uuid7()), "type": "access"}, "wrong-key-" * 4, algorithm="HS256"),
    ],
)
async def test_invalid_token(client: AsyncClient, token: str) -> None:
    response = await client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


async def test_token_signed_with_wrong_secret(
    client: AsyncClient, settings: Settings, user_factory: UserFactory
) -> None:
    user = await user_factory()
    other = settings.model_copy(update={"jwt_access_secret": SecretStr("another-secret-" * 3)})

    response = await client.get(ME_URL, headers=bearer(token_for(other, user)))

    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


async def test_token_of_wrong_type(
    client: AsyncClient, settings: Settings, user_factory: UserFactory
) -> None:
    user = await user_factory()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "role": "customer",
            "type": "refresh",
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        settings.jwt_access_secret.get_secret_value(),
        algorithm="HS256",
    )

    response = await client.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


async def test_token_for_unknown_user(client: AsyncClient, settings: Settings) -> None:
    ghost = User(id=uuid7(), phone="+251911999999", role=UserRole.CUSTOMER)

    response = await client.get(ME_URL, headers=bearer(token_for(settings, ghost)))

    assert response.status_code == 401
    assert error_code(response) == "INVALID_TOKEN"


async def test_deleted_user_is_unauthorized(
    client: AsyncClient, settings: Settings, user_factory: UserFactory
) -> None:
    user = await user_factory(status=UserStatus.DELETED)

    response = await client.get(ME_URL, headers=bearer(token_for(settings, user)))

    assert response.status_code == 401


async def test_suspended_user_gets_403_on_every_authenticated_call(
    client: AsyncClient, sms: InMemorySmsAdapter, db_session: AsyncSession
) -> None:
    tokens = await login(client, sms, "0911000555", role_hint="courier")
    headers = bearer(tokens["access_token"])
    assert (await client.get(ME_URL, headers=headers)).status_code == 200

    # Suspended while the access token is still valid.
    await db_session.execute(
        update(User).where(User.id == tokens["user"]["id"]).values(status=UserStatus.SUSPENDED)
    )

    for response in (
        await client.get(ME_URL, headers=headers),
        await client.get(COURIERS_URL, headers=headers),
        await client.post(REFRESH_URL, json={"refresh_token": tokens["refresh_token"]}),
    ):
        assert response.status_code == 403
        assert error_code(response) == "ACCOUNT_SUSPENDED"


@pytest.mark.parametrize("role", [UserRole.COURIER, UserRole.ADMIN])
async def test_require_roles_allows_listed_roles(
    client: AsyncClient, settings: Settings, user_factory: UserFactory, role: UserRole
) -> None:
    email = "ops@example.com" if role is UserRole.ADMIN else None
    user = await user_factory(role=role, email=email)

    response = await client.get(COURIERS_URL, headers=bearer(token_for(settings, user)))

    assert response.status_code == 200


@pytest.mark.parametrize(
    "role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF]
)
async def test_require_roles_forbids_other_roles(
    client: AsyncClient, settings: Settings, user_factory: UserFactory, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(COURIERS_URL, headers=bearer(token_for(settings, user)))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_require_roles_needs_a_token(client: AsyncClient) -> None:
    response = await client.get(COURIERS_URL)

    assert response.status_code == 401


def test_require_roles_needs_at_least_one_role() -> None:
    with pytest.raises(ValueError, match="at least one role"):
        require_roles()
