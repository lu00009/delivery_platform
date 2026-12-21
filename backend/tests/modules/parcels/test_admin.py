"""GET /admin/parcels: every parcel, with filters; orders.view only."""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.parcels.models import ParcelOrder, ParcelStatus
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.parcels.helpers import (
    ADMIN_PARCELS_URL,
    create_body,
    create_parcel,
    error_code,
    quote_id,
)

Headers = Callable[[User], dict[str, str]]
ADAMA = ZoneInfo("Africa/Addis_Ababa")

pytestmark = pytest.mark.usefixtures("fixed_now", "platform")


@pytest.fixture
async def admin_headers(user_factory: UserFactory, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(await user_factory(role=UserRole.ADMIN))


async def send(client: AsyncClient, headers: dict[str, str], size: str = "small") -> dict[str, Any]:
    body = create_body(await quote_id(client, headers, size=size))
    response = await create_parcel(client, headers, body)
    assert response.status_code == 201, response.text
    parcel: dict[str, Any] = response.json()
    return parcel


async def ids(client: AsyncClient, headers: dict[str, str], **params: Any) -> list[str]:
    response = await client.get(ADMIN_PARCELS_URL, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return [p["id"] for p in response.json()["items"]]


async def test_lists_every_parcel_newest_first(
    client: AsyncClient,
    headers: dict[str, str],
    sender: User,
    admin_headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    mine = await send(client, headers)
    other = await user_factory(role=UserRole.CUSTOMER)
    theirs = await send(client, auth_headers(other), size="large")

    response = await client.get(ADMIN_PARCELS_URL, headers=admin_headers)

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [p["id"] for p in items] == [theirs["id"], mine["id"]]
    row = items[1]
    assert row["sender_user_id"] == str(sender.id)
    assert row["recipient_phone"] == "+251911000002"
    assert row["recipient_user_id"] is None
    assert row["courier_earning_santim"] + row["commission_santim"] == row["total_santim"]
    assert row["settings_version"] == mine["settings_version"]


async def test_filters(
    client: AsyncClient,
    headers: dict[str, str],
    sender: User,
    admin_headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: Headers,
    db_session: AsyncSession,
) -> None:
    small = await send(client, headers, size="small")
    other = await user_factory(role=UserRole.CUSTOMER)
    large = await send(client, auth_headers(other), size="large")
    await db_session.execute(
        update(ParcelOrder)
        .where(ParcelOrder.id == large["id"])
        .values(status=ParcelStatus.CANCELLED, version=ParcelOrder.version + 1)
    )

    assert await ids(client, admin_headers, size="small") == [small["id"]]
    assert await ids(client, admin_headers, status="cancelled") == [large["id"]]
    assert await ids(client, admin_headers, status="pending_payment") == [small["id"]]
    assert await ids(client, admin_headers, sender_user_id=str(sender.id)) == [small["id"]]
    assert await ids(client, admin_headers, short_code=large["short_code"].lower()) == [large["id"]]


async def test_date_filters_use_the_adama_day(
    client: AsyncClient, headers: dict[str, str], admin_headers: dict[str, str]
) -> None:
    parcel = await send(client, headers)
    # created_at is the database's now(): find its day in Adama.
    created = datetime.fromisoformat(parcel["created_at"]).astimezone(ADAMA).date()
    day, next_day = created.isoformat(), (created + timedelta(days=1)).isoformat()
    previous_day = (created - timedelta(days=1)).isoformat()

    assert await ids(client, admin_headers, from_date=day, to_date=day) == [parcel["id"]]
    assert await ids(client, admin_headers, from_date=next_day) == []
    assert await ids(client, admin_headers, to_date=previous_day) == []


async def test_invalid_date_range(client: AsyncClient, admin_headers: dict[str, str]) -> None:
    response = await client.get(
        ADMIN_PARCELS_URL,
        params={"from_date": "2026-12-10", "to_date": "2026-12-09"},
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert error_code(response) == "INVALID_DATE_RANGE"


@pytest.mark.parametrize("params", [{"status": "lost"}, {"size": "huge"}, {"page_size": 500}])
async def test_validation_errors(
    client: AsyncClient, admin_headers: dict[str, str], params: dict[str, Any]
) -> None:
    response = await client.get(ADMIN_PARCELS_URL, params=params, headers=admin_headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_requires_authentication(client: AsyncClient) -> None:
    response = await client.get(ADMIN_PARCELS_URL)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


async def test_customers_are_forbidden(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(ADMIN_PARCELS_URL, headers=headers)

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_admin_without_orders_view_is_forbidden(
    client: AsyncClient,
    user_factory: UserFactory,
    db_session: AsyncSession,
    auth_headers: Headers,
) -> None:
    admin = await make_admin(user_factory, db_session, None)

    response = await client.get(ADMIN_PARCELS_URL, headers=auth_headers(admin))

    assert response.status_code == 403
    assert error_code(response) == "PERMISSION_DENIED"
