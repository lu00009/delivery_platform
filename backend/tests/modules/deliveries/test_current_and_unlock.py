"""FX10: the courier's current delivery and the admin unlock of a locked delivery code."""

import uuid
from datetime import datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.browse.router import utc_now
from app.modules.dispatch.geo import CourierGeo
from app.modules.orders.models import Order, OrderStatus
from app.modules.users.models import UserRole
from tests.factories import UserFactory
from tests.modules.dispatch.conftest import Headers
from tests.modules.dispatch.helpers import (
    accepted_order,
    add_courier,
    assign_through_offer,
    delivery_url,
    fresh_order,
    put_on_shift,
    to_status,
)
from tests.modules.orders.helpers import Parties, error_code, order_url

S = OrderStatus
CURRENT_URL = "/api/v1/courier/deliveries/current"


def unlock_url(order_id: object) -> str:
    return f"/api/v1/admin/orders/{order_id}/unlock-otp"


@pytest.fixture(autouse=True)
def pinned_clock(app: FastAPI, now: datetime) -> None:
    app.dependency_overrides[utc_now] = lambda: now


@pytest.fixture
async def assigned(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, redis: Redis, now: datetime
) -> Order:
    order = await accepted_order(db_session, parties)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    return await assign_through_offer(
        db_session, geo, order.id, parties.courier, parties.courier_user, now
    )


@pytest.fixture
def courier_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.courier_user)


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


async def pick_up(
    client: AsyncClient,
    session: AsyncSession,
    parties: Parties,
    order: Order,
    headers: dict[str, str],
    auth_headers: Headers,
) -> str:
    await to_status(session, parties, order.id, S.READY_FOR_PICKUP)
    response = await client.post(delivery_url(order.id, "picked-up"), headers=headers)
    assert response.status_code == 200, response.text
    detail = await client.get(order_url(order.id), headers=auth_headers(parties.customer))
    code: str = detail.json()["delivery_otp"]
    return code


async def lock_code(client: AsyncClient, order: Order, code: str, headers: dict[str, str]) -> None:
    wrong = "1111" if code != "1111" else "2222"
    for _ in range(5):
        await client.post(delivery_url(order.id, "deliver"), json={"otp": wrong}, headers=headers)


# ---------------------------------------------------------------------------
# GET /courier/deliveries/current


async def test_no_active_delivery_is_204(
    client: AsyncClient, parties: Parties, courier_headers: dict[str, str]
) -> None:
    response = await client.get(CURRENT_URL, headers=courier_headers)

    assert response.status_code == 204
    assert response.content == b""


async def test_current_delivery_follows_the_steps(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    async def step() -> str:
        response = await client.get(CURRENT_URL, headers=courier_headers)
        assert response.status_code == 200, response.text
        assert response.json()["order_id"] == str(assigned.id)
        value: str = response.json()["current_step"]
        return value

    assert await step() == "go_to_merchant"
    await client.post(delivery_url(assigned.id, "arrived-at-merchant"), headers=courier_headers)
    assert await step() == "wait_for_order"
    await to_status(db_session, parties, assigned.id, S.READY_FOR_PICKUP)
    assert await step() == "pick_up"
    await client.post(delivery_url(assigned.id, "picked-up"), headers=courier_headers)
    detail = await client.get(order_url(assigned.id), headers=auth_headers(parties.customer))
    code = detail.json()["delivery_otp"]
    assert await step() == "go_to_customer"
    await client.post(delivery_url(assigned.id, "arrived-at-customer"), headers=courier_headers)
    assert await step() == "hand_over"

    delivered = await client.post(
        delivery_url(assigned.id, "deliver"), json={"otp": code}, headers=courier_headers
    )
    assert delivered.status_code == 200, delivered.text
    assert (await client.get(CURRENT_URL, headers=courier_headers)).status_code == 204


async def test_locked_code_asks_the_courier_to_contact_support(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    code = await pick_up(client, db_session, parties, assigned, courier_headers, auth_headers)
    await lock_code(client, assigned, code, courier_headers)

    response = await client.get(CURRENT_URL, headers=courier_headers)

    assert response.json()["current_step"] == "contact_support"
    assert response.json()["otp_attempts_left"] == 0


async def test_another_couriers_order_is_not_current(
    client: AsyncClient,
    assigned: Order,
    auth_headers: Headers,
    db_session: AsyncSession,
    geo: CourierGeo,
    now: datetime,
) -> None:
    other_user, _ = await add_courier(db_session, geo, km=2, seen_at=now)

    response = await client.get(CURRENT_URL, headers=auth_headers(other_user))

    assert response.status_code == 204


async def test_current_delivery_without_a_courier_profile_is_404(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers
) -> None:
    user = await user_factory(role=UserRole.COURIER)

    response = await client.get(CURRENT_URL, headers=auth_headers(user))

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


async def test_current_delivery_requires_authentication(client: AsyncClient) -> None:
    assert (await client.get(CURRENT_URL)).status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.ADMIN])
async def test_current_delivery_is_for_couriers_only(
    client: AsyncClient, user_factory: UserFactory, auth_headers: Headers, role: UserRole
) -> None:
    user = await user_factory(role=role)

    response = await client.get(CURRENT_URL, headers=auth_headers(user))

    assert response.status_code == 403


# ---------------------------------------------------------------------------
# POST /admin/orders/{id}/unlock-otp


async def test_admin_unlocks_a_locked_code(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    admin_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    code = await pick_up(client, db_session, parties, assigned, courier_headers, auth_headers)
    await lock_code(client, assigned, code, courier_headers)

    response = await client.post(
        unlock_url(assigned.id),
        json={"reason": "Customer confirmed by phone"},
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["needs_attention"] is False
    order = await fresh_order(db_session, assigned.id)
    assert order.delivery_otp_attempts == 0
    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == assigned.id, AuditLog.action == "order.unlock_otp"
        )
    )
    assert audit is not None
    assert audit.actor_user_id == parties.admin.id
    assert audit.after is not None
    assert audit.after["reason"] == "Customer confirmed by phone"
    assert code not in str(audit.before) + str(audit.after)
    # The courier can deliver with the right code now.
    delivered = await client.post(
        delivery_url(assigned.id, "deliver"), json={"otp": code}, headers=courier_headers
    )
    assert delivered.status_code == 200, delivered.text


async def test_unlock_refused_when_the_code_is_not_locked(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    courier_headers: dict[str, str],
    admin_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    await pick_up(client, db_session, parties, assigned, courier_headers, auth_headers)

    response = await client.post(
        unlock_url(assigned.id), json={"reason": "Just in case"}, headers=admin_headers
    )

    assert response.status_code == 409
    assert error_code(response) == "DELIVERY_OTP_NOT_LOCKED"


async def test_unlock_validation_and_not_found(
    client: AsyncClient, assigned: Order, admin_headers: dict[str, str]
) -> None:
    missing_reason = await client.post(unlock_url(assigned.id), json={}, headers=admin_headers)
    unknown = await client.post(
        unlock_url(uuid.uuid4()), json={"reason": "Lost"}, headers=admin_headers
    )

    assert missing_reason.status_code == 422
    assert error_code(missing_reason) == "VALIDATION_FAILED"
    assert unknown.status_code == 404
    assert error_code(unknown) == "ORDER_NOT_FOUND"


async def test_unlock_is_for_admins_only(
    client: AsyncClient,
    assigned: Order,
    courier_headers: dict[str, str],
) -> None:
    body = {"reason": "Please"}
    assert (await client.post(unlock_url(assigned.id), json=body)).status_code == 401
    forbidden = await client.post(unlock_url(assigned.id), json=body, headers=courier_headers)
    assert forbidden.status_code == 403
