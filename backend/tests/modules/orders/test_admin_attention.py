"""FX10: ``GET /admin/orders?needs_attention=true``, the admin's attention queue."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders import attention
from app.modules.orders.models import Order
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.orders.helpers import Parties, error_code, insert_order, insert_parties

Headers = Callable[[User], dict[str, str]]
ADMIN_ORDERS_URL = "/api/v1/admin/orders"
T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


async def flagged(session: AsyncSession, parties: Parties, reason: str, minutes: int) -> Order:
    order = await insert_order(session, parties.customer, parties.merchant)
    attention.set_flag(order, reason, T0 + timedelta(minutes=minutes))
    await session.flush()
    return order


async def test_attention_queue_oldest_first_with_reasons(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    otp = await flagged(db_session, parties, "DELIVERY_OTP_LOCKED", 30)
    no_courier = await flagged(db_session, parties, "NO_COURIER_FOUND", 10)
    issue = await flagged(db_session, parties, "CUSTOMER_UNREACHABLE", 20)
    payment = await flagged(db_session, parties, "PAYMENT_MISMATCH", 40)
    await insert_order(db_session, parties.customer, parties.merchant)  # not flagged

    response = await client.get(
        ADMIN_ORDERS_URL, params={"needs_attention": "true"}, headers=auth_headers(parties.admin)
    )

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [(i["id"], i["attention"]) for i in items] == [
        (str(no_courier.id), "no_courier"),
        (str(issue.id), "delivery_issue"),
        (str(otp.id), "otp_locked"),
        (str(payment.id), "payment_mismatch"),
    ]
    assert items[1]["needs_attention_reason"] == "CUSTOMER_UNREACHABLE"
    assert items[0]["merchant_id"] == str(parties.merchant.id)
    assert response.json()["has_next"] is False


async def test_without_the_filter_every_order_is_listed(
    client: AsyncClient, db_session: AsyncSession, parties: Parties, auth_headers: Headers
) -> None:
    flagged_order = await flagged(db_session, parties, "NO_COURIER_FOUND", 0)
    plain = await insert_order(db_session, parties.customer, parties.merchant)

    everything = await client.get(ADMIN_ORDERS_URL, headers=auth_headers(parties.admin))
    calm = await client.get(
        ADMIN_ORDERS_URL, params={"needs_attention": "false"}, headers=auth_headers(parties.admin)
    )

    assert {i["id"] for i in everything.json()["items"]} >= {str(flagged_order.id), str(plain.id)}
    calm_ids = [i["id"] for i in calm.json()["items"]]
    assert str(plain.id) in calm_ids
    assert str(flagged_order.id) not in calm_ids
    assert all(i["attention"] is None for i in calm.json()["items"])


async def test_invalid_filter_is_a_validation_error(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.get(
        ADMIN_ORDERS_URL, params={"needs_attention": "maybe"}, headers=auth_headers(parties.admin)
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_requires_authentication(client: AsyncClient) -> None:
    assert (await client.get(ADMIN_ORDERS_URL)).status_code == 401


@pytest.mark.parametrize(
    "role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF]
)
async def test_admins_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(
        ADMIN_ORDERS_URL, params={"needs_attention": "true"}, headers=auth_headers(user)
    )

    assert response.status_code == 403
