"""Merchant slugs: set once at creation from the name."""

from collections.abc import Callable

import pytest
from httpx import AsyncClient

from app.modules.merchants.service import slug_base
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.merchants.helpers import create_merchant, merchant_url

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Adama Burger House", "adama-burger-house"),
        ("  Café & Juice -- Bar!! ", "caf-juice-bar"),
        ("ሀበሻ ምግብ ቤት", "merchant"),
        ("x" * 200, "x" * 73),
    ],
)
def test_slug_base(name: str, expected: str) -> None:
    assert slug_base(name) == expected


@pytest.fixture
async def headers(user_factory: UserFactory, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(await user_factory(role=UserRole.MERCHANT_OWNER))


async def test_slug_from_name_and_suffixed_when_taken(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    first = await create_merchant(client, headers)
    second = await create_merchant(client, headers)

    assert first["slug"] == "adama-burger-house"
    assert second["slug"] == f"adama-burger-house-{second['id'].replace('-', '')[-6:]}"


async def test_non_latin_name_gets_an_id_slug(client: AsyncClient, headers: dict[str, str]) -> None:
    body = await create_merchant(client, headers, name="ሀበሻ ምግብ ቤት")

    assert body["slug"] == f"merchant-{body['id'].replace('-', '')[-6:]}"


async def test_slug_does_not_change_with_the_name(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    created = await create_merchant(client, headers)

    response = await client.patch(
        merchant_url(created["id"]), json={"name": "New Name"}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["slug"] == "adama-burger-house"
