"""POST /admin/orders/{id}/fail and /admin/orders/{id}/cancel."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import OfferStatus
from app.modules.orders.models import Order, OrderStatus
from app.modules.payments.models import Refund
from app.modules.payments.providers import FakeProvider
from app.modules.payments.router import get_payment_provider
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.dispatch.helpers import (
    accepted_order,
    admin_order_url,
    assign_through_offer,
    delivery_url,
    fresh_courier,
    fresh_order,
    offers_of,
    put_on_shift,
    run,
    to_status,
)
from tests.modules.orders.helpers import Parties, error_code, insert_parties

S = OrderStatus
Headers = Callable[[User], dict[str, str]]
CANCEL_FULL = {"reason": "Customer asked by phone", "refund": "full"}
FAIL = {"reason": "Customer unreachable for 20 minutes"}


@pytest.fixture(autouse=True)
def wire_provider(app: FastAPI, redis: Redis) -> None:
    fake = FakeProvider(redis, "http://api.test")
    app.dependency_overrides[get_payment_provider] = lambda: fake


@pytest.fixture
async def parties(db_session: AsyncSession) -> Parties:
    return await insert_parties(db_session)


@pytest.fixture
def geo(redis: Redis) -> CourierGeo:
    return CourierGeo(redis)


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


@pytest.fixture
async def assigned(db_session: AsyncSession, parties: Parties, geo: CourierGeo) -> Order:
    """An accepted, paid order taken by ``parties.courier``."""
    now = datetime.now(UTC)
    order = await accepted_order(db_session, parties)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    return await assign_through_offer(
        db_session, geo, order.id, parties.courier, parties.courier_user, now
    )


async def _refunds(session: AsyncSession, order_id: uuid.UUID) -> list[Refund]:
    result = await session.scalars(
        select(Refund).where(Refund.order_id == order_id).order_by(Refund.id)
    )
    return list(result)


async def _audit(session: AsyncSession, order_id: uuid.UUID, action: str) -> AuditLog | None:
    audit: AuditLog | None = await session.scalar(
        select(AuditLog).where(AuditLog.entity_id == order_id, AuditLog.action == action)
    )
    return audit


# ---------------------------------------------------------------------------
# Fail


async def test_fail_releases_the_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "fail"), json=FAIL, headers=admin_headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["cancel_reason"]) == ("failed", FAIL["reason"])
    assert (await fresh_courier(db_session, parties.courier.id)).current_order_count == 0
    assert await _refunds(db_session, assigned.id) == []
    assert await _audit(db_session, assigned.id, "order.fail") is not None


async def test_fail_while_searching_withdraws_the_offer(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    admin_headers: dict[str, str],
) -> None:
    now = datetime.now(UTC)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)

    response = await client.post(
        admin_order_url(order.id, "fail"), json=FAIL, headers=admin_headers
    )

    assert response.status_code == 200, response.text
    [offer] = await offers_of(db_session, order.id)
    assert offer.status == OfferStatus.EXPIRED


async def test_fail_a_finished_order_is_refused(
    client: AsyncClient, assigned: Order, admin_headers: dict[str, str]
) -> None:
    url = admin_order_url(assigned.id, "fail")
    assert (await client.post(url, json=FAIL, headers=admin_headers)).status_code == 200

    response = await client.post(url, json=FAIL, headers=admin_headers)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_TRANSITION"


# ---------------------------------------------------------------------------
# Cancel


async def test_cancel_with_a_full_refund(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "cancel"), json=CANCEL_FULL, headers=admin_headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["refund_santim"] == assigned.total_santim
    assert [r.amount_santim for r in await _refunds(db_session, assigned.id)] == [
        assigned.total_santim
    ]
    assert (await fresh_courier(db_session, parties.courier.id)).current_order_count == 0
    audit = await _audit(db_session, assigned.id, "order.cancel")
    assert audit is not None and audit.after is not None
    assert audit.after["refund_santim"] == assigned.total_santim


async def test_cancel_with_a_partial_refund(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Order,
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "cancel"),
        json={"reason": "Late", "refund": "partial", "amount_santim": 10_000},
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["refund_santim"] == 10_000
    assert [r.amount_santim for r in await _refunds(db_session, assigned.id)] == [10_000]


async def test_cancel_without_a_refund(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Order,
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "cancel"),
        json={"reason": "Fraud", "refund": "none"},
        headers=admin_headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["refund_santim"] is None
    assert await _refunds(db_session, assigned.id) == []


async def test_partial_refund_must_be_below_the_total(
    client: AsyncClient,
    db_session: AsyncSession,
    assigned: Order,
    admin_headers: dict[str, str],
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "cancel"),
        json={"reason": "Late", "refund": "partial", "amount_santim": assigned.total_santim},
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert error_code(response) == "REFUND_AMOUNT_INVALID"
    assert (await fresh_order(db_session, assigned.id)).status == S.ACCEPTED


async def test_cancel_after_pickup_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    admin_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    await to_status(db_session, parties, assigned.id, S.READY_FOR_PICKUP)
    picked = await client.post(
        delivery_url(assigned.id, "picked-up"), headers=auth_headers(parties.courier_user)
    )
    assert picked.status_code == 200, picked.text

    response = await client.post(
        admin_order_url(assigned.id, "cancel"), json=CANCEL_FULL, headers=admin_headers
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_TRANSITION"
    assert await _refunds(db_session, assigned.id) == []


@pytest.mark.parametrize(
    "body",
    [
        {"refund": "full"},
        {"reason": "x", "refund": "some"},
        {"reason": "x", "refund": "partial"},
        {"reason": "x", "refund": "full", "amount_santim": 100},
        {"reason": "x", "refund": "partial", "amount_santim": 0},
        {"reason": "x", "refund": "none", "extra": 1},
    ],
)
async def test_cancel_validation(
    client: AsyncClient,
    assigned: Order,
    admin_headers: dict[str, str],
    body: dict[str, object],
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "cancel"), json=body, headers=admin_headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "x", "extra": 1}])
async def test_fail_validation(
    client: AsyncClient,
    assigned: Order,
    admin_headers: dict[str, str],
    body: dict[str, object],
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "fail"), json=body, headers=admin_headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Who may act


@pytest.mark.parametrize(("action", "body"), [("fail", FAIL), ("cancel", CANCEL_FULL)])
async def test_missing_order_is_404(
    client: AsyncClient,
    parties: Parties,
    admin_headers: dict[str, str],
    action: str,
    body: dict[str, object],
) -> None:
    response = await client.post(
        admin_order_url(uuid.uuid4(), action), json=body, headers=admin_headers
    )

    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


@pytest.mark.parametrize(("action", "body"), [("fail", FAIL), ("cancel", CANCEL_FULL)])
async def test_admin_order_actions_need_authentication(
    client: AsyncClient, action: str, body: dict[str, object]
) -> None:
    response = await client.post(admin_order_url(uuid.uuid4(), action), json=body)

    assert response.status_code == 401


@pytest.mark.parametrize(("action", "body"), [("fail", FAIL), ("cancel", CANCEL_FULL)])
@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.MERCHANT_OWNER])
async def test_admin_order_actions_are_for_admins_only(
    client: AsyncClient,
    user_factory: UserFactory,
    assigned: Order,
    auth_headers: Headers,
    action: str,
    body: dict[str, object],
    role: UserRole,
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, action),
        json=body,
        headers=auth_headers(await user_factory(role=role)),
    )

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"
