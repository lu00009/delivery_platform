"""GET /courier/payouts: the calling courier's own payouts."""

import uuid
from collections.abc import Callable
from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.payouts.models import Payout, PayoutPartyType, PayoutStatus
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.orders.helpers import Parties, error_code

Headers = Callable[[User], dict[str, str]]
URL = "/api/v1/courier/payouts"


async def add_payout(
    session: AsyncSession,
    parties: Parties,
    *,
    party_type: PayoutPartyType,
    party_id: uuid.UUID,
    amount: int,
) -> Payout:
    payout = Payout(
        party_type=party_type,
        party_id=party_id,
        amount_santim=amount,
        period_start=date(2026, 12, 1),
        period_end=date(2026, 12, 7),
        status=PayoutStatus.REQUESTED,
        created_by_admin_id=parties.admin.id,
    )
    session.add(payout)
    await session.flush()
    return payout


async def test_lists_only_the_couriers_payouts(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    mine = await add_payout(
        db_session,
        parties,
        party_type=PayoutPartyType.COURIER,
        party_id=parties.courier.id,
        amount=12_000,
    )
    await add_payout(
        db_session,
        parties,
        party_type=PayoutPartyType.MERCHANT,
        party_id=parties.merchant.id,
        amount=50_000,
    )

    response = await client.get(URL, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["id"] for item in body["items"]] == [str(mine.id)]
    item = body["items"][0]
    assert item["amount_santim"] == 12_000
    assert item["status"] == "requested"
    assert item["period_start"] == "2026-12-01"
    # Admin identities stay internal.
    assert "created_by_admin_id" not in item
    assert "party_id" not in item


async def test_pages(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    for amount in (1_000, 2_000, 3_000):
        await add_payout(
            db_session,
            parties,
            party_type=PayoutPartyType.COURIER,
            party_id=parties.courier.id,
            amount=amount,
        )

    response = await client.get(
        URL, params={"page_size": 2}, headers=auth_headers(parties.courier_user)
    )

    assert len(response.json()["items"]) == 2
    assert response.json()["has_next"] is True


async def test_validation_error(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(URL, params={"page": 0}, headers=auth_headers(parties.courier_user))

    assert response.status_code == 422


async def test_unauthorised(client: AsyncClient) -> None:
    assert (await client.get(URL)).status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_forbidden_for_other_roles(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(URL, headers=auth_headers(user))

    assert response.status_code == 403


async def test_without_a_courier_profile_is_404(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    user = await user_factory(role=UserRole.COURIER)

    response = await client.get(URL, headers=auth_headers(user))

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"
