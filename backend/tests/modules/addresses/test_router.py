"""/me/addresses: CRUD, the single default, the 10-address limit, Ethiopia bounds and ownership."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.models import Address
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory

ADDRESSES_URL = "/api/v1/me/addresses"

AuthHeaders = Callable[[User], dict[str, str]]

# Adama city centre.
ADAMA = {"latitude": 8.5414, "longitude": 39.2689}


def address_url(address_id: object) -> str:
    return f"{ADDRESSES_URL}/{address_id}"


def new_address(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "label": "home",
        **ADAMA,
        "address_text": "Kebele 04, near Adama Stadium",
        "landmark": "Blue gate",
        "instructions": "Call when you arrive",
    }
    body.update(overrides)
    return body


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


async def create(client: AsyncClient, headers: dict[str, str], **overrides: Any) -> dict[str, Any]:
    response = await client.post(ADDRESSES_URL, json=new_address(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def default_ids(session: AsyncSession, user: User) -> list[uuid.UUID]:
    result = await session.scalars(
        select(Address.id).where(Address.user_id == user.id, Address.is_default.is_(True))
    )
    return list(result)


@pytest.fixture
async def customer(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.CUSTOMER)


@pytest.fixture
def headers(customer: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(customer)


# ---------------------------------------------------------------------------
# Create


async def test_create_address(
    client: AsyncClient, headers: dict[str, str], customer: User, db_session: AsyncSession
) -> None:
    response = await client.post(ADDRESSES_URL, json=new_address(), headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["label"] == "home"
    assert body["latitude"] == pytest.approx(8.5414)
    assert body["longitude"] == pytest.approx(39.2689)
    assert body["address_text"] == "Kebele 04, near Adama Stadium"
    assert body["landmark"] == "Blue gate"
    assert body["instructions"] == "Call when you arrive"
    assert body["is_default"] is False
    # Stored as a geography point in WGS 84, longitude first.
    row = (
        await db_session.execute(
            text(
                "SELECT user_id, ST_AsText(location), ST_SRID(location), "
                "pg_typeof(location)::text FROM addresses WHERE id = :id"
            ),
            {"id": body["id"]},
        )
    ).one()
    assert tuple(row) == (customer.id, "POINT(39.2689 8.5414)", 4326, "geography")


async def test_create_address_with_only_required_fields(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    body = {"label": "work", **ADAMA, "address_text": "Office"}

    response = await client.post(ADDRESSES_URL, json=body, headers=headers)

    assert response.status_code == 201
    assert response.json()["landmark"] is None
    assert response.json()["instructions"] is None


async def test_create_default_address_moves_the_default(
    client: AsyncClient, headers: dict[str, str], customer: User, db_session: AsyncSession
) -> None:
    first = await create(client, headers, is_default=True)

    second = await create(client, headers, is_default=True)

    assert await default_ids(db_session, customer) == [uuid.UUID(second["id"])]
    first_now = (await client.get(address_url(first["id"]), headers=headers)).json()
    assert first_now["is_default"] is False


async def test_eleventh_address_is_refused(
    client: AsyncClient, headers: dict[str, str], customer: User, db_session: AsyncSession
) -> None:
    for i in range(10):
        await create(client, headers, address_text=f"Address {i}")

    response = await client.post(ADDRESSES_URL, json=new_address(), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "ADDRESS_LIMIT_REACHED"
    assert response.json()["error"]["details"] == {"max": 10}
    count = await db_session.scalar(
        select(func.count()).select_from(Address).where(Address.user_id == customer.id)
    )
    assert count == 10


async def test_limit_frees_up_after_delete(client: AsyncClient, headers: dict[str, str]) -> None:
    created = [await create(client, headers) for _ in range(10)]
    await client.delete(address_url(created[0]["id"]), headers=headers)

    response = await client.post(ADDRESSES_URL, json=new_address(), headers=headers)

    assert response.status_code == 201


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [(3, 33), (15, 48), (3.0, 48.0), (15.0, 33.0)],
)
async def test_bounds_are_inclusive(
    client: AsyncClient, headers: dict[str, str], latitude: float, longitude: float
) -> None:
    response = await client.post(
        ADDRESSES_URL,
        json=new_address(latitude=latitude, longitude=longitude),
        headers=headers,
    )

    assert response.status_code == 201


@pytest.mark.parametrize(
    ("latitude", "longitude", "field", "low", "high"),
    [
        (2.999, 39.0, "latitude", 3.0, 15.0),
        (15.001, 39.0, "latitude", 3.0, 15.0),
        (-91.0, 39.0, "latitude", 3.0, 15.0),
        (8.5, 32.999, "longitude", 33.0, 48.0),
        (8.5, 48.001, "longitude", 33.0, 48.0),
        (8.5, 200.0, "longitude", 33.0, 48.0),
        # Swapped coordinates: the most likely client bug.
        (39.2689, 8.5414, "latitude", 3.0, 15.0),
    ],
)
async def test_create_out_of_range(
    client: AsyncClient,
    headers: dict[str, str],
    customer: User,
    db_session: AsyncSession,
    latitude: float,
    longitude: float,
    field: str,
    low: float,
    high: float,
) -> None:
    response = await client.post(
        ADDRESSES_URL,
        json=new_address(latitude=latitude, longitude=longitude),
        headers=headers,
    )

    assert response.status_code == 422
    assert error_code(response) == "OUT_OF_RANGE"
    assert response.json()["error"]["details"] == {"field": field, "min": low, "max": high}
    assert (await client.get(ADDRESSES_URL, headers=headers)).json() == {"items": []}


@pytest.mark.parametrize(
    "body",
    [
        {},
        new_address(label="mars"),
        new_address(label=None),
        new_address(latitude="north"),
        new_address(latitude=None),
        {k: v for k, v in new_address().items() if k != "longitude"},
        new_address(address_text=""),
        new_address(address_text="   "),
        new_address(address_text="x" * 501),
        new_address(landmark="x" * 201),
        new_address(is_default="maybe"),
        new_address(user_id=str(uuid.uuid4())),
    ],
)
async def test_create_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.post(ADDRESSES_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Read


async def test_list_addresses_default_first(client: AsyncClient, headers: dict[str, str]) -> None:
    first = await create(client, headers, address_text="First")
    second = await create(client, headers, address_text="Second", is_default=True)
    third = await create(client, headers, address_text="Third")

    response = await client.get(ADDRESSES_URL, headers=headers)

    assert response.status_code == 200
    assert [a["id"] for a in response.json()["items"]] == [second["id"], first["id"], third["id"]]


async def test_list_addresses_empty(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(ADDRESSES_URL, headers=headers)

    assert response.status_code == 200
    assert response.json() == {"items": []}


async def test_get_address(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create(client, headers)

    response = await client.get(address_url(created["id"]), headers=headers)

    assert response.status_code == 200
    assert response.json() == created


# ---------------------------------------------------------------------------
# Update


async def test_update_address(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create(client, headers)

    response = await client.patch(
        address_url(created["id"]),
        json={"label": "other", "latitude": 9.03, "longitude": 38.74, "landmark": None},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["label"] == "other"
    assert body["latitude"] == pytest.approx(9.03)
    assert body["longitude"] == pytest.approx(38.74)
    assert body["landmark"] is None
    # Fields not sent are unchanged.
    assert body["address_text"] == created["address_text"]
    assert body["instructions"] == created["instructions"]


async def test_update_makes_address_default(
    client: AsyncClient, headers: dict[str, str], customer: User, db_session: AsyncSession
) -> None:
    first = await create(client, headers, is_default=True)
    second = await create(client, headers)

    response = await client.patch(
        address_url(second["id"]), json={"is_default": True}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["is_default"] is True
    assert await default_ids(db_session, customer) == [uuid.UUID(second["id"])]
    first_now = (await client.get(address_url(first["id"]), headers=headers)).json()
    assert first_now["is_default"] is False


async def test_update_default_address_to_default_again(
    client: AsyncClient, headers: dict[str, str], customer: User, db_session: AsyncSession
) -> None:
    address = await create(client, headers, is_default=True)

    response = await client.patch(
        address_url(address["id"]), json={"is_default": True}, headers=headers
    )

    assert response.status_code == 200
    assert await default_ids(db_session, customer) == [uuid.UUID(address["id"])]


async def test_update_unset_default(
    client: AsyncClient, headers: dict[str, str], customer: User, db_session: AsyncSession
) -> None:
    address = await create(client, headers, is_default=True)

    response = await client.patch(
        address_url(address["id"]), json={"is_default": False}, headers=headers
    )

    assert response.status_code == 200
    assert await default_ids(db_session, customer) == []


async def test_update_out_of_range(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create(client, headers)

    response = await client.patch(
        address_url(created["id"]), json={"latitude": 20.0, "longitude": 39.0}, headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "OUT_OF_RANGE"
    after = (await client.get(address_url(created["id"]), headers=headers)).json()
    assert after["latitude"] == pytest.approx(created["latitude"])


@pytest.mark.parametrize(
    "body",
    [
        {"latitude": 8.6},
        {"longitude": 39.3},
        {"label": None},
        {"address_text": None},
        {"is_default": None},
        {"latitude": None, "longitude": None},
        {"label": "mars"},
        {"user_id": str(uuid.uuid4())},
    ],
)
async def test_update_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    created = await create(client, headers)

    response = await client.patch(address_url(created["id"]), json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Delete


async def test_delete_address(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create(client, headers, is_default=True)

    response = await client.delete(address_url(created["id"]), headers=headers)

    assert response.status_code == 204
    assert (await client.get(address_url(created["id"]), headers=headers)).status_code == 404
    # The last address is gone: no default left; a new default can be set.
    assert (await create(client, headers, is_default=True))["is_default"] is True


async def test_deleting_the_default_promotes_the_most_recent_address(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    oldest = await create(client, headers, label="home")
    newest = await create(client, headers, label="work")
    default = await create(client, headers, label="other", is_default=True)

    response = await client.delete(address_url(default["id"]), headers=headers)

    assert response.status_code == 204
    listed = (await client.get(ADDRESSES_URL, headers=headers)).json()["items"]
    defaults = {a["id"]: a["is_default"] for a in listed}
    assert defaults == {newest["id"]: True, oldest["id"]: False}


async def test_deleting_another_address_keeps_the_default(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    default = await create(client, headers, label="home", is_default=True)
    other = await create(client, headers, label="work")

    await client.delete(address_url(other["id"]), headers=headers)

    listed = (await client.get(ADDRESSES_URL, headers=headers)).json()["items"]
    assert [(a["id"], a["is_default"]) for a in listed] == [(default["id"], True)]


# ---------------------------------------------------------------------------
# Not found


@pytest.mark.parametrize(
    ("method", "body"),
    [("GET", None), ("PATCH", {"label": "work"}), ("DELETE", None)],
)
async def test_unknown_address_not_found(
    client: AsyncClient, headers: dict[str, str], method: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, address_url(uuid.uuid4()), json=body, headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "ADDRESS_NOT_FOUND"


async def test_malformed_address_id(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(address_url("not-a-uuid"), headers=headers)

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Another user's address


@pytest.fixture
async def other_customer(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.CUSTOMER)


@pytest.mark.parametrize(
    ("method", "body"),
    [
        ("GET", None),
        ("PATCH", {"address_text": "Hijacked", "is_default": True}),
        ("DELETE", None),
    ],
)
async def test_cross_user_access_is_not_found(
    client: AsyncClient,
    headers: dict[str, str],
    other_customer: User,
    auth_headers: AuthHeaders,
    method: str,
    body: dict[str, Any] | None,
) -> None:
    mine = await create(client, headers, is_default=True)
    intruder = auth_headers(other_customer)

    response = await client.request(method, address_url(mine["id"]), json=body, headers=intruder)
    unknown = await client.request(method, address_url(uuid.uuid4()), json=body, headers=intruder)

    # Exactly the answer for an id that does not exist, so existence is not revealed.
    assert response.status_code == 404
    assert unknown.status_code == 404
    assert {**response.json()["error"], "request_id": None} == {
        **unknown.json()["error"],
        "request_id": None,
    }
    # And nothing changed.
    assert (await client.get(address_url(mine["id"]), headers=headers)).json() == mine


async def test_lists_only_own_addresses(
    client: AsyncClient,
    headers: dict[str, str],
    other_customer: User,
    auth_headers: AuthHeaders,
) -> None:
    await create(client, headers)
    theirs = await create(client, auth_headers(other_customer))

    response = await client.get(ADDRESSES_URL, headers=auth_headers(other_customer))

    assert [a["id"] for a in response.json()["items"]] == [theirs["id"]]


async def test_defaults_are_per_user(
    client: AsyncClient,
    headers: dict[str, str],
    customer: User,
    other_customer: User,
    auth_headers: AuthHeaders,
    db_session: AsyncSession,
) -> None:
    mine = await create(client, headers, is_default=True)

    theirs = await create(client, auth_headers(other_customer), is_default=True)

    assert await default_ids(db_session, customer) == [uuid.UUID(mine["id"])]
    assert await default_ids(db_session, other_customer) == [uuid.UUID(theirs["id"])]


async def test_limit_is_per_user(
    client: AsyncClient,
    headers: dict[str, str],
    other_customer: User,
    auth_headers: AuthHeaders,
) -> None:
    for _ in range(10):
        await create(client, headers)

    response = await client.post(
        ADDRESSES_URL, json=new_address(), headers=auth_headers(other_customer)
    )

    assert response.status_code == 201


# ---------------------------------------------------------------------------
# Unauthorised and forbidden

ALL_ENDPOINTS = [
    ("GET", ADDRESSES_URL, None),
    ("POST", ADDRESSES_URL, new_address()),
    ("GET", address_url(uuid.uuid4()), None),
    ("PATCH", address_url(uuid.uuid4()), {"label": "work"}),
    ("DELETE", address_url(uuid.uuid4()), None),
]


@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS)
async def test_unauthorized(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "role",
    [UserRole.COURIER, UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF, UserRole.ADMIN],
)
@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS)
async def test_forbidden_for_other_roles(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
    method: str,
    url: str,
    body: dict[str, Any] | None,
) -> None:
    user = await user_factory(role=role)

    response = await client.request(method, url, json=body, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_forbidden_for_suspended_customer(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(status=UserStatus.SUSPENDED)

    response = await client.get(ADDRESSES_URL, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"
