"""Staff accounts: the owner lists, invites (by phone) and removes staff."""

from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.merchants.models import Merchant, MerchantStaff, MerchantStaffRole, MerchantStatus
from app.modules.merchants.service import MAX_STAFF
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import add_staff, insert_merchant
from tests.modules.merchants.helpers import error_code, merchant_url

AuthHeaders = Callable[[User], dict[str, str]]
NEW_PHONE = "0912345678"


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
async def merchant(db_session: AsyncSession, owner: User) -> Merchant:
    return await insert_merchant(db_session, owner, status=MerchantStatus.APPROVED)


def staff_url(merchant: Merchant, staff_id: object = None) -> str:
    return merchant_url(merchant.id, "staff" + (f"/{staff_id}" if staff_id else ""))


async def test_owner_invites_a_new_phone(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    auth_headers: AuthHeaders,
) -> None:
    response = await client.post(
        staff_url(merchant), json={"phone": NEW_PHONE}, headers=auth_headers(owner)
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["phone"] == "+251912345678"
    assert body["role"] == "staff"
    assert body["has_signed_in"] is False
    user = await db_session.scalar(select(User).where(User.phone == "+251912345678"))
    assert user is not None
    assert user.role is UserRole.MERCHANT_STAFF


async def test_invited_staff_can_use_the_merchant(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    auth_headers: AuthHeaders,
) -> None:
    await client.post(staff_url(merchant), json={"phone": NEW_PHONE}, headers=auth_headers(owner))
    staff = await db_session.scalar(select(User).where(User.phone == "+251912345678"))
    assert staff is not None

    response = await client.get("/api/v1/merchants/me", headers=auth_headers(staff))

    assert response.status_code == 200, response.text
    assert response.json()["view"] == "staff"


async def test_existing_staff_user_joins_a_second_merchant(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    other_owner = await user_factory(role=UserRole.MERCHANT_OWNER)
    other = await insert_merchant(db_session, other_owner)
    staff = await user_factory(role=UserRole.MERCHANT_STAFF, phone="+251912345678")
    await add_staff(db_session, other, staff)

    response = await client.post(
        staff_url(merchant), json={"phone": NEW_PHONE}, headers=auth_headers(owner)
    )

    assert response.status_code == 201, response.text
    assert response.json()["user_id"] == str(staff.id)


async def test_lists_owner_first(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await add_staff(db_session, merchant, staff)

    response = await client.get(staff_url(merchant), headers=auth_headers(owner))

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [(i["user_id"], i["role"]) for i in items] == [
        (str(owner.id), "owner"),
        (str(staff.id), "staff"),
    ]


async def test_owner_removes_staff(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await add_staff(db_session, merchant, staff)
    row = await db_session.scalar(select(MerchantStaff).where(MerchantStaff.user_id == staff.id))
    assert row is not None

    response = await client.delete(staff_url(merchant, row.id), headers=auth_headers(owner))

    assert response.status_code == 204, response.text
    me = await client.get("/api/v1/merchants/me", headers=auth_headers(staff))
    assert me.status_code == 404


async def test_owner_cannot_be_removed(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    auth_headers: AuthHeaders,
) -> None:
    row = await db_session.scalar(
        select(MerchantStaff).where(
            MerchantStaff.role == MerchantStaffRole.OWNER, MerchantStaff.merchant_id == merchant.id
        )
    )
    assert row is not None

    response = await client.delete(staff_url(merchant, row.id), headers=auth_headers(owner))

    assert response.status_code == 409
    assert error_code(response) == "CANNOT_REMOVE_OWNER"


async def test_remove_unknown_staff_is_404(
    client: AsyncClient, owner: User, merchant: Merchant, auth_headers: AuthHeaders
) -> None:
    response = await client.delete(
        staff_url(merchant, "0190a0a0-0000-7000-8000-000000000000"), headers=auth_headers(owner)
    )

    assert response.status_code == 404
    assert error_code(response) == "STAFF_NOT_FOUND"


@pytest.mark.parametrize("phone", ["12345", "+15551234567", ""])
async def test_invalid_phone_is_422(
    client: AsyncClient, owner: User, merchant: Merchant, auth_headers: AuthHeaders, phone: str
) -> None:
    response = await client.post(
        staff_url(merchant), json={"phone": phone}, headers=auth_headers(owner)
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.MERCHANT_OWNER, UserRole.ADMIN]
)
async def test_phone_of_another_kind_of_account_is_refused(
    client: AsyncClient,
    owner: User,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
) -> None:
    await user_factory(role=role, phone="+251912345678")

    response = await client.post(
        staff_url(merchant), json={"phone": NEW_PHONE}, headers=auth_headers(owner)
    )

    assert response.status_code == 409
    assert error_code(response) == "PHONE_NOT_INVITABLE"


async def test_inviting_twice_is_409(
    client: AsyncClient, owner: User, merchant: Merchant, auth_headers: AuthHeaders
) -> None:
    headers = auth_headers(owner)
    await client.post(staff_url(merchant), json={"phone": NEW_PHONE}, headers=headers)

    response = await client.post(staff_url(merchant), json={"phone": NEW_PHONE}, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "STAFF_ALREADY_ADDED"


async def test_staff_limit(
    client: AsyncClient,
    db_session: AsyncSession,
    owner: User,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    for _ in range(MAX_STAFF):
        await add_staff(db_session, merchant, await user_factory(role=UserRole.MERCHANT_STAFF))

    response = await client.post(
        staff_url(merchant), json={"phone": NEW_PHONE}, headers=auth_headers(owner)
    )

    assert response.status_code == 409
    assert error_code(response) == "STAFF_LIMIT_REACHED"


async def test_unauthorised(client: AsyncClient, merchant: Merchant) -> None:
    assert (await client.get(staff_url(merchant))).status_code == 401
    assert (await client.post(staff_url(merchant), json={"phone": NEW_PHONE})).status_code == 401


@pytest.mark.parametrize("role", [UserRole.MERCHANT_STAFF, UserRole.CUSTOMER, UserRole.COURIER])
async def test_forbidden_for_other_roles(
    client: AsyncClient,
    db_session: AsyncSession,
    merchant: Merchant,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
) -> None:
    user = await user_factory(role=role)
    if role is UserRole.MERCHANT_STAFF:
        await add_staff(db_session, merchant, user)

    listed = await client.get(staff_url(merchant), headers=auth_headers(user))
    invited = await client.post(
        staff_url(merchant), json={"phone": NEW_PHONE}, headers=auth_headers(user)
    )

    assert listed.status_code == 403
    assert invited.status_code == 403


async def test_another_owners_merchant_is_404(
    client: AsyncClient, merchant: Merchant, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    stranger = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.get(staff_url(merchant), headers=auth_headers(stranger))

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"
