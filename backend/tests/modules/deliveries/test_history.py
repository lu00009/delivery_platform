"""GET /courier/deliveries: the courier's delivered orders, for the earnings screen."""

from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.dispatch.geo import CourierGeo
from app.modules.orders.models import Order, OrderStatus, OrderStatusHistory
from app.modules.payments.providers import FakeProvider
from app.modules.users.models import UserRole
from tests.factories import UserFactory
from tests.modules.dispatch.conftest import Headers
from tests.modules.dispatch.helpers import add_courier
from tests.modules.ledger.helpers import Prices, deliver, insert_priced_order, pay
from tests.modules.orders.helpers import Parties, error_code

URL = "/api/v1/courier/deliveries"


async def delivered(
    session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    *,
    at: datetime,
    earning: int = 4_000,
) -> Order:
    """A paid order delivered by ``parties.courier``, its ``delivered`` time set to ``at``."""
    order = await insert_priced_order(
        session,
        parties.customer,
        parties.merchant,
        Prices(courier_earning=earning),
        courier=parties.courier,
    )
    await pay(session, provider, order.checkout_group_id)
    await deliver(session, parties.owner, parties.courier_user, order.id)
    # Everything in one test transaction shares now(): set distinct times.
    await session.execute(
        update(OrderStatusHistory)
        .where(
            OrderStatusHistory.order_id == order.id,
            OrderStatusHistory.to_status == OrderStatus.DELIVERED,
        )
        .values(created_at=at)
    )
    return order


async def test_lists_delivered_orders_newest_first(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    older = await delivered(
        db_session, parties, provider, at=datetime(2026, 12, 14, 9, tzinfo=UTC), earning=3_500
    )
    newer = await delivered(
        db_session, parties, provider, at=datetime(2026, 12, 15, 9, tzinfo=UTC), earning=4_200
    )
    # Assigned but not delivered: not listed.
    await insert_priced_order(
        db_session, parties.customer, parties.merchant, Prices(), courier=parties.courier
    )

    response = await client.get(URL, headers=auth_headers(parties.courier_user))

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["order_id"] for item in body["items"]] == [str(newer.id), str(older.id)]
    assert body["has_next"] is False
    first = body["items"][0]
    assert first == {
        "order_id": str(newer.id),
        "short_code": newer.short_code,
        "merchant_name": "Adama Burger House",
        "drop_off_address_text": "Bole road, house 12",
        "delivery_distance_m": 1_430,
        "courier_earning_santim": 4_200,
        "delivered_at": "2026-12-15T09:00:00Z",
    }


async def test_pages(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    auth_headers: Headers,
) -> None:
    for day in (13, 14, 15):
        await delivered(db_session, parties, provider, at=datetime(2026, 12, day, tzinfo=UTC))
    headers = auth_headers(parties.courier_user)

    first = await client.get(URL, params={"page_size": 2}, headers=headers)
    second = await client.get(URL, params={"page_size": 2, "page": 2}, headers=headers)

    assert len(first.json()["items"]) == 2
    assert first.json()["has_next"] is True
    assert len(second.json()["items"]) == 1
    assert second.json()["has_next"] is False


async def test_another_couriers_deliveries_are_not_listed(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    provider: FakeProvider,
    geo: CourierGeo,
    auth_headers: Headers,
) -> None:
    await delivered(db_session, parties, provider, at=datetime(2026, 12, 15, tzinfo=UTC))
    other_user, _ = await add_courier(db_session, geo, km=2, seen_at=datetime.now(UTC))

    response = await client.get(URL, headers=auth_headers(other_user))

    assert response.status_code == 200
    assert response.json()["items"] == []


async def test_validation_error(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        URL, params={"page_size": 0}, headers=auth_headers(parties.courier_user)
    )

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
