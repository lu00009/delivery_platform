"""GET /parcels and GET /parcels/{id}: the sender's own parcels only."""

import uuid
from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.parcels.helpers import (
    PARCELS_URL,
    create_body,
    create_parcel,
    error_code,
    quote_id,
    set_parcel_settings,
)

Headers = Callable[[User], dict[str, str]]

pytestmark = pytest.mark.usefixtures("fixed_now", "platform")


async def send(client: AsyncClient, headers: dict[str, str], description: str) -> dict[str, str]:
    body = create_body(await quote_id(client, headers), description=description)
    response = await create_parcel(client, headers, body)
    assert response.status_code == 201, response.text
    parcel: dict[str, str] = response.json()
    return parcel


async def test_list_returns_own_parcels_newest_first(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    first = await send(client, headers, "First")
    second = await send(client, headers, "Second")
    other = await user_factory(role=UserRole.CUSTOMER)
    await send(client, auth_headers(other), "Not mine")

    response = await client.get(PARCELS_URL, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert [p["id"] for p in body["items"]] == [second["id"], first["id"]]
    assert body["has_next"] is False
    assert body["items"][0] == {
        "id": second["id"],
        "short_code": second["short_code"],
        "status": "pending_payment",
        "size": "small",
        "pickup_address_text": "Kebele 04, near Adama stadium",
        "dropoff_address_text": "Bole area, house 7",
        "recipient_name": "Hana Tesfaye",
        "total_santim": second["total_santim"],
        "created_at": second["created_at"],
    }


async def test_list_pages(client: AsyncClient, headers: dict[str, str]) -> None:
    for n in range(3):
        await send(client, headers, f"Parcel {n}")

    response = await client.get(PARCELS_URL, params={"page_size": 2}, headers=headers)

    assert len(response.json()["items"]) == 2
    assert response.json()["has_next"] is True


async def test_list_is_empty_for_a_new_sender(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(PARCELS_URL, headers=headers)

    assert response.json()["items"] == []


async def test_reading_still_works_with_parcels_disabled(
    client: AsyncClient, headers: dict[str, str], db_session: AsyncSession
) -> None:
    parcel = await send(client, headers, "Before the switch-off")
    await set_parcel_settings(db_session, enabled=False)

    listed = await client.get(PARCELS_URL, headers=headers)
    detail = await client.get(f"{PARCELS_URL}/{parcel['id']}", headers=headers)

    assert listed.status_code == detail.status_code == 200


async def test_get_own_parcel(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await send(client, headers, "Keys")

    response = await client.get(f"{PARCELS_URL}/{created['id']}", headers=headers)

    assert response.status_code == 200, response.text
    assert response.json() == created


async def test_another_senders_parcel_is_not_found(
    client: AsyncClient, headers: dict[str, str], user_factory: UserFactory, auth_headers: Headers
) -> None:
    created = await send(client, headers, "Private")
    other = await user_factory(role=UserRole.CUSTOMER)

    response = await client.get(f"{PARCELS_URL}/{created['id']}", headers=auth_headers(other))

    assert response.status_code == 404
    assert error_code(response) == "PARCEL_NOT_FOUND"


async def test_missing_parcel_is_not_found(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(f"{PARCELS_URL}/{uuid.uuid4()}", headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "PARCEL_NOT_FOUND"


async def test_malformed_id(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(f"{PARCELS_URL}/not-a-uuid", headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize("path", ["", f"/{uuid.uuid4()}"])
async def test_requires_authentication(client: AsyncClient, path: str) -> None:
    response = await client.get(f"{PARCELS_URL}{path}")

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize("path", ["", f"/{uuid.uuid4()}"])
@pytest.mark.parametrize("role", [UserRole.COURIER, UserRole.ADMIN])
async def test_customers_only(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: Headers,
    role: UserRole,
    path: str,
) -> None:
    user = await user_factory(role=role)

    response = await client.get(f"{PARCELS_URL}{path}", headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
