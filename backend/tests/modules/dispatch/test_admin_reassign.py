"""POST /admin/orders/{id}/reassign {courier_id | null, reason}."""

import uuid
from datetime import datetime

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.browse.router import utc_now
from app.modules.dispatch.geo import CourierGeo
from app.modules.dispatch.models import OfferStatus
from app.modules.dispatch.start import ADVANCE_TASK
from app.modules.orders import attention
from app.modules.orders.models import DispatchStatus, Order, OrderStatus
from app.modules.users.models import UserRole
from tests.conftest import SentTask
from tests.factories import UserFactory
from tests.modules.dispatch.conftest import Headers
from tests.modules.dispatch.helpers import (
    accepted_order,
    add_courier,
    admin_order_url,
    assign_through_offer,
    fresh_courier,
    fresh_order,
    job_of,
    offers_of,
    put_on_shift,
    run,
    to_status,
)
from tests.modules.orders.helpers import Parties, error_code

REASON = "Courier's bike broke down"


@pytest.fixture(autouse=True)
def pinned_clock(app: FastAPI, now: datetime) -> None:
    app.dependency_overrides[utc_now] = lambda: now


@pytest.fixture
async def assigned(
    db_session: AsyncSession, parties: Parties, geo: CourierGeo, now: datetime
) -> Order:
    """A ready order whose courier (``parties.courier``) accepted: ``courier_assigned``."""
    order = await accepted_order(db_session, parties)
    await to_status(db_session, parties, order.id, OrderStatus.READY_FOR_PICKUP)
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    order = await assign_through_offer(
        db_session, geo, order.id, parties.courier, parties.courier_user, now
    )
    assert order.status == OrderStatus.COURIER_ASSIGNED
    return order


async def test_reassign_to_another_courier(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    assigned: Order,
    auth_headers: Headers,
    now: datetime,
) -> None:
    _, replacement = await add_courier(db_session, geo, km=3, seen_at=now)
    attention.set_flag(assigned, "CUSTOMER_UNREACHABLE", now)
    await db_session.flush()

    response = await client.post(
        admin_order_url(assigned.id, "reassign"),
        json={"courier_id": str(replacement.id), "reason": REASON},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["courier_id"] == str(replacement.id)
    assert body["status"] == "courier_assigned"
    assert body["needs_attention"] is False
    assert (await fresh_courier(db_session, parties.courier.id)).current_order_count == 0
    assert (await fresh_courier(db_session, replacement.id)).current_order_count == 1
    audit = await db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_id == assigned.id, AuditLog.action == "order.reassign"
        )
    )
    assert audit is not None
    assert audit.before is not None and audit.after is not None
    assert audit.before["courier_id"] == str(parties.courier.id)
    assert audit.after["courier_id"] == str(replacement.id)
    assert audit.after["reason"] == REASON


async def test_reassign_to_a_courier_while_searching_withdraws_the_offer(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    auth_headers: Headers,
    now: datetime,
) -> None:
    await put_on_shift(db_session, geo, parties.courier, km=1, seen_at=now)
    order = await accepted_order(db_session, parties)
    await run(db_session, geo, order.id, now)
    _, chosen = await add_courier(db_session, geo, km=7, seen_at=now)

    response = await client.post(
        admin_order_url(order.id, "reassign"),
        json={"courier_id": str(chosen.id), "reason": REASON},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "accepted"
    assert response.json()["dispatch_status"] == "assigned"
    [offer] = await offers_of(db_session, order.id)
    assert offer.status == OfferStatus.EXPIRED


async def test_reassign_to_null_searches_again(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    assigned: Order,
    auth_headers: Headers,
    now: datetime,
    sent_tasks: list[SentTask],
) -> None:
    sent_tasks.clear()

    response = await client.post(
        admin_order_url(assigned.id, "reassign"),
        json={"courier_id": None, "reason": REASON},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["courier_id"] is None
    assert body["status"] == "ready_for_pickup"
    assert body["dispatch_status"] == "searching"
    job = await job_of(db_session, assigned.id)
    assert (job.started_at, job.rounds, job.current_offer_id) == (now, 0, None)
    assert SentTask(ADVANCE_TASK, (str(assigned.id),), None) in sent_tasks
    assert (await fresh_courier(db_session, parties.courier.id)).current_order_count == 0
    order = await fresh_order(db_session, assigned.id)
    assert order.dispatch_status == DispatchStatus.SEARCHING


async def test_reassign_to_a_busy_courier_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    assigned: Order,
    auth_headers: Headers,
    now: datetime,
) -> None:
    busy_user, busy = await add_courier(db_session, geo, km=2, seen_at=now)
    other = await accepted_order(db_session, parties)
    await assign_through_offer(db_session, geo, other.id, busy, busy_user, now)

    response = await client.post(
        admin_order_url(assigned.id, "reassign"),
        json={"courier_id": str(busy.id), "reason": REASON},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 409
    assert error_code(response) == "COURIER_BUSY"


async def test_reassign_to_an_offline_courier_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    geo: CourierGeo,
    assigned: Order,
    auth_headers: Headers,
    now: datetime,
) -> None:
    _, offline = await add_courier(db_session, geo, km=2, seen_at=now, online=False)

    response = await client.post(
        admin_order_url(assigned.id, "reassign"),
        json={"courier_id": str(offline.id), "reason": REASON},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 409
    assert error_code(response) == "COURIER_NOT_AVAILABLE"


async def test_reassign_after_pickup_is_refused(
    client: AsyncClient,
    parties: Parties,
    assigned: Order,
    auth_headers: Headers,
) -> None:
    picked = await client.post(
        f"/api/v1/courier/orders/{assigned.id}/picked-up",
        headers=auth_headers(parties.courier_user),
    )
    assert picked.status_code == 200, picked.text

    response = await client.post(
        admin_order_url(assigned.id, "reassign"),
        json={"courier_id": None, "reason": REASON},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 409
    assert error_code(response) == "REASSIGN_NOT_ALLOWED"


async def test_reassign_unknown_courier_is_404(
    client: AsyncClient, parties: Parties, assigned: Order, auth_headers: Headers
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "reassign"),
        json={"courier_id": str(uuid.uuid4()), "reason": REASON},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


async def test_reassign_unknown_order_is_404(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.post(
        admin_order_url(uuid.uuid4(), "reassign"),
        json={"courier_id": None, "reason": REASON},
        headers=auth_headers(parties.admin),
    )

    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"courier_id": "nope", "reason": REASON},
        {"courier_id": None, "reason": REASON, "x": 1},
        {"courier_id": None},
        {"courier_id": None, "reason": "   "},
        {"courier_id": None, "reason": "x" * 501},
    ],
    ids=["empty", "bad-id", "extra", "no-reason", "blank-reason", "long-reason"],
)
async def test_reassign_validation(
    client: AsyncClient,
    parties: Parties,
    assigned: Order,
    auth_headers: Headers,
    body: dict[str, object],
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "reassign"), json=body, headers=auth_headers(parties.admin)
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_reassign_needs_authentication(client: AsyncClient) -> None:
    response = await client.post(
        admin_order_url(uuid.uuid4(), "reassign"), json={"courier_id": None, "reason": REASON}
    )

    assert response.status_code == 401


@pytest.mark.parametrize("role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.MERCHANT_OWNER])
async def test_reassign_is_for_admins_only(
    client: AsyncClient,
    user_factory: UserFactory,
    assigned: Order,
    auth_headers: Headers,
    role: UserRole,
) -> None:
    response = await client.post(
        admin_order_url(assigned.id, "reassign"),
        json={"courier_id": None, "reason": REASON},
        headers=auth_headers(await user_factory(role=role)),
    )

    assert response.status_code == 403
