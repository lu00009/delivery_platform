"""FX10: ``GET /merchants/me``: the owner sees everything, staff the store info only."""

import uuid
from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.merchants.models import MerchantStaff, MerchantStaffRole
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.merchants.helpers import (
    MERCHANTS_URL,
    attach_document,
    create_merchant,
    error_code,
)

AuthHeaders = Callable[[User], dict[str, str]]
ME_URL = f"{MERCHANTS_URL}/me"
HOURS = [{"weekday": 1, "opens_at": "08:00", "closes_at": "20:00"}]


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
async def staff(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_STAFF)


async def add_staff(session: AsyncSession, merchant_id: object, user: User) -> None:
    session.add(
        MerchantStaff(
            merchant_id=uuid.UUID(str(merchant_id)), user_id=user.id, role=MerchantStaffRole.STAFF
        )
    )
    await session.flush()


async def test_owner_sees_everything(
    client: AsyncClient, db_session: AsyncSession, owner: User, auth_headers: AuthHeaders
) -> None:
    headers = auth_headers(owner)
    merchant = await create_merchant(client, headers, hours=HOURS)
    document = await attach_document(client, headers, db_session, owner, merchant["id"])

    response = await client.get(ME_URL, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["view"] == "owner"
    assert body["id"] == merchant["id"]
    assert body["status"] == "draft"
    assert body["rejection_reason"] is None
    assert [d["id"] for d in body["documents"]] == [document["id"]]
    assert body["hours"][0]["weekday"] == 1


async def test_staff_see_the_store_info_only(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    staff: User,
    auth_headers: AuthHeaders,
) -> None:
    merchant = await create_merchant(client, auth_headers(owner), hours=HOURS)
    await add_staff(db_session, merchant["id"], staff)

    response = await client.get(ME_URL, headers=auth_headers(staff))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["view"] == "staff"
    assert body["id"] == merchant["id"]
    assert body["name"] == merchant["name"]
    assert body["hours"][0]["weekday"] == 1
    for owner_only in ("status", "rejection_reason", "documents", "logo_key"):
        assert owner_only not in body


async def test_several_merchants_need_merchant_id(
    client: AsyncClient, owner: User, auth_headers: AuthHeaders
) -> None:
    headers = auth_headers(owner)
    await create_merchant(client, headers)
    second = await create_merchant(client, headers, name="Second Shop")

    ambiguous = await client.get(ME_URL, headers=headers)
    chosen = await client.get(ME_URL, params={"merchant_id": second["id"]}, headers=headers)

    assert ambiguous.status_code == 422
    assert error_code(ambiguous) == "MERCHANT_ID_REQUIRED"
    assert chosen.status_code == 200
    assert chosen.json()["id"] == second["id"]


async def test_invalid_merchant_id_is_a_validation_error(
    client: AsyncClient, owner: User, auth_headers: AuthHeaders
) -> None:
    response = await client.get(ME_URL, params={"merchant_id": "nope"}, headers=auth_headers(owner))

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_no_merchant_or_someone_elses_is_404(
    client: AsyncClient,
    owner: User,
    staff: User,
    auth_headers: AuthHeaders,
) -> None:
    merchant = await create_merchant(client, auth_headers(owner))

    none = await client.get(ME_URL, headers=auth_headers(staff))
    other = await client.get(
        ME_URL, params={"merchant_id": merchant["id"]}, headers=auth_headers(staff)
    )

    assert (none.status_code, error_code(none)) == (404, "MERCHANT_NOT_FOUND")
    assert (other.status_code, error_code(other)) == (404, "MERCHANT_NOT_FOUND")


async def test_requires_authentication(client: AsyncClient) -> None:
    assert (await client.get(ME_URL)).status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.ADMIN])
async def test_merchant_members_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(ME_URL, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
