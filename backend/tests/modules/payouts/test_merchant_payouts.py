"""GET /merchant/payouts: the payouts of the owner's merchant."""

from collections.abc import Callable

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.merchants.models import MerchantStaff, MerchantStaffRole
from app.modules.payouts.models import PayoutPartyType
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.orders.helpers import Parties, error_code
from tests.modules.payouts.test_courier_payouts import add_payout

Headers = Callable[[User], dict[str, str]]
URL = "/api/v1/merchant/payouts"


async def test_lists_only_the_merchants_payouts(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    mine = await add_payout(
        db_session,
        parties,
        party_type=PayoutPartyType.MERCHANT,
        party_id=parties.merchant.id,
        amount=50_000,
    )
    await add_payout(
        db_session,
        parties,
        party_type=PayoutPartyType.COURIER,
        party_id=parties.courier.id,
        amount=12_000,
    )

    response = await client.get(URL, headers=auth_headers(parties.owner))

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [item["id"] for item in items] == [str(mine.id)]
    assert items[0]["amount_santim"] == 50_000
    assert items[0]["status"] == "requested"
    assert "created_by_admin_id" not in items[0]
    assert "party_id" not in items[0]


async def test_validation_error(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(URL, params={"page": 0}, headers=auth_headers(parties.owner))

    assert response.status_code == 422


async def test_unauthorised(client: AsyncClient) -> None:
    assert (await client.get(URL)).status_code == 401


@pytest.mark.parametrize(
    "role", [UserRole.CUSTOMER, UserRole.MERCHANT_STAFF, UserRole.COURIER, UserRole.ADMIN]
)
async def test_forbidden_for_other_roles(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(URL, headers=auth_headers(user))

    assert response.status_code == 403


async def test_staff_of_the_merchant_are_forbidden(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    db_session.add(
        MerchantStaff(
            merchant_id=parties.merchant.id, user_id=staff.id, role=MerchantStaffRole.STAFF
        )
    )
    await db_session.flush()

    response = await client.get(URL, headers=auth_headers(staff))

    assert response.status_code == 403


async def test_owner_without_a_merchant_is_404(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    user = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.get(URL, headers=auth_headers(user))

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"
