"""GET /parcels/config: what the sender app needs to offer AdamaGo Send."""

from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.parcels.helpers import PARCELS_URL, error_code, set_parcel_settings

Headers = Callable[[User], dict[str, str]]

CONFIG_URL = f"{PARCELS_URL}/config"

pytestmark = pytest.mark.usefixtures("platform")


async def test_enabled_with_fees_and_limits(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await set_parcel_settings(
        db_session,
        cancellation_fee_santim=2_500,
        max_declared_value_santim=400_000,
        free_wait_min=7,
    )

    response = await client.get(CONFIG_URL, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["enabled"] is True
    assert body["cancellation_fee_santim"] == 2_500
    assert body["max_declared_value_santim"] == 400_000
    assert body["free_wait_min"] == 7
    assert set(body["sizes"]) == {"envelope", "small", "medium", "large"}
    assert all(isinstance(s["base_fee_santim"], int) for s in body["sizes"].values())


async def test_answers_when_disabled(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    await set_parcel_settings(db_session, enabled=False)

    response = await client.get(CONFIG_URL, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["enabled"] is False


async def test_is_not_taken_for_a_parcel_id(client: AsyncClient, headers: dict[str, str]) -> None:
    # "/parcels/{parcel_id}" must not catch "config" (it would be a 422).
    response = await client.get(CONFIG_URL, headers=headers)

    assert response.status_code == 200
    assert "enabled" in response.json()


async def test_requires_authentication(client: AsyncClient) -> None:
    response = await client.get(CONFIG_URL)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("role", [UserRole.COURIER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_customers_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(CONFIG_URL, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
