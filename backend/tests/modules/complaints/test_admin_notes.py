"""/admin/complaints/{id}/notes and /order, and the inbox filters."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.orders.models import Order
from app.modules.users.models import User
from tests.factories import UserFactory
from tests.modules.admins.helpers import make_admin
from tests.modules.catalog.helpers import API
from tests.modules.orders.helpers import Parties, error_code, insert_order

Headers = Callable[[User], dict[str, str]]
COMPLAINTS_URL = f"{API}/complaints"
ADMIN_COMPLAINTS_URL = f"{API}/admin/complaints"
LATE = {"category": "late_delivery", "description": "Arrived 50 minutes late, food cold."}
NOTE = {"note": "Called the courier: stuck in traffic at the Adama bus station."}


def admin_url(complaint_id: object, action: str = "") -> str:
    return f"{ADMIN_COMPLAINTS_URL}/{complaint_id}{'/' + action if action else ''}"


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


@pytest.fixture
async def order(db_session: AsyncSession, parties: Parties) -> Order:
    return await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )


@pytest.fixture
async def complaint(client: AsyncClient, parties: Parties, auth_headers: Headers) -> dict[str, Any]:
    response = await client.post(COMPLAINTS_URL, json=LATE, headers=auth_headers(parties.customer))
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_note_is_kept_for_admins_and_hidden_from_the_filer(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    complaint: dict[str, Any],
    admin_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    response = await client.post(
        admin_url(complaint["id"], "notes"), json=NOTE, headers=admin_headers
    )

    assert response.status_code == 200, response.text
    events = response.json()["events"]
    assert [e["event_type"] for e in events] == ["created", "note_added"]
    assert events[1]["note"] == NOTE["note"]
    assert events[1]["actor_user_id"] == str(parties.admin.id)
    assert response.json()["status"] == "open"  # a note changes nothing else

    as_filer = await client.get(
        f"{COMPLAINTS_URL}/{complaint['id']}", headers=auth_headers(parties.customer)
    )
    assert [e["event_type"] for e in as_filer.json()["events"]] == ["created"]
    assert all(e["actor_user_id"] is None for e in as_filer.json()["events"])

    audit = await db_session.scalar(select(AuditLog).where(AuditLog.action == "complaint.note"))
    assert audit is not None and audit.after == NOTE


async def test_notes_are_allowed_on_a_closed_complaint(
    client: AsyncClient, complaint: dict[str, Any], admin_headers: dict[str, str]
) -> None:
    closed = await client.post(
        admin_url(complaint["id"], "status"),
        json={"status": "rejected", "resolution_note": "Not our fault."},
        headers=admin_headers,
    )
    assert closed.status_code == 200, closed.text

    response = await client.post(
        admin_url(complaint["id"], "notes"), json=NOTE, headers=admin_headers
    )

    assert response.status_code == 200


@pytest.mark.parametrize("body", [{}, {"note": ""}, {"note": "x" * 1001}, {**NOTE, "x": 1}])
async def test_note_validation(
    client: AsyncClient,
    complaint: dict[str, Any],
    admin_headers: dict[str, str],
    body: dict[str, Any],
) -> None:
    response = await client.post(
        admin_url(complaint["id"], "notes"), json=body, headers=admin_headers
    )

    assert response.status_code == 422


async def test_link_and_unlink_an_order(
    client: AsyncClient,
    db_session: AsyncSession,
    complaint: dict[str, Any],
    order: Order,
    admin_headers: dict[str, str],
    parties: Parties,
    auth_headers: Headers,
) -> None:
    linked = await client.post(
        admin_url(complaint["id"], "order"), json={"order_id": str(order.id)}, headers=admin_headers
    )
    unlinked = await client.post(
        admin_url(complaint["id"], "order"), json={"order_id": None}, headers=admin_headers
    )

    assert linked.status_code == 200, linked.text
    assert linked.json()["order_id"] == str(order.id)
    assert linked.json()["events"][-1]["event_type"] == "order_linked"
    assert linked.json()["events"][-1]["order_id"] == str(order.id)
    assert unlinked.json()["order_id"] is None
    assert unlinked.json()["events"][-1]["order_id"] is None
    # The filer sees which order the complaint is about.
    as_filer = await client.get(
        f"{COMPLAINTS_URL}/{complaint['id']}", headers=auth_headers(parties.customer)
    )
    assert [e["event_type"] for e in as_filer.json()["events"]][-1] == "order_linked"
    actions = (
        await db_session.scalars(
            select(AuditLog.action).where(AuditLog.entity_id == uuid.UUID(complaint["id"]))
        )
    ).all()
    assert list(actions).count("complaint.link_order") == 2


async def test_linking_a_missing_order_is_404(
    client: AsyncClient, complaint: dict[str, Any], admin_headers: dict[str, str]
) -> None:
    response = await client.post(
        admin_url(complaint["id"], "order"),
        json={"order_id": str(uuid.uuid4())},
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert error_code(response) == "ORDER_NOT_FOUND"


async def test_closed_complaints_cannot_be_relinked(
    client: AsyncClient, complaint: dict[str, Any], order: Order, admin_headers: dict[str, str]
) -> None:
    await client.post(
        admin_url(complaint["id"], "status"),
        json={"status": "resolved", "resolution_note": "Refunded the delivery fee."},
        headers=admin_headers,
    )

    response = await client.post(
        admin_url(complaint["id"], "order"), json={"order_id": str(order.id)}, headers=admin_headers
    )

    assert response.status_code == 409
    assert error_code(response) == "COMPLAINT_CLOSED"


async def test_link_validation_and_missing_complaint(
    client: AsyncClient, complaint: dict[str, Any], admin_headers: dict[str, str]
) -> None:
    no_field = await client.post(
        admin_url(complaint["id"], "order"), json={}, headers=admin_headers
    )
    missing = await client.post(admin_url(uuid.uuid4(), "notes"), json=NOTE, headers=admin_headers)

    assert no_field.status_code == 422
    assert missing.status_code == 404
    assert error_code(missing) == "COMPLAINT_NOT_FOUND"


async def test_notes_and_links_need_complaints_manage(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    complaint: dict[str, Any],
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    finance = await make_admin(user_factory, db_session, "finance")
    url = admin_url(complaint["id"], "notes")

    anonymous = await client.post(url, json=NOTE)
    as_customer = await client.post(url, json=NOTE, headers=auth_headers(parties.customer))
    as_finance = await client.post(url, json=NOTE, headers=auth_headers(finance))
    link_as_finance = await client.post(
        admin_url(complaint["id"], "order"), json={"order_id": None}, headers=auth_headers(finance)
    )

    assert anonymous.status_code == 401
    assert as_customer.status_code == 403
    assert error_code(as_finance) == "PERMISSION_DENIED"
    assert error_code(link_as_finance) == "PERMISSION_DENIED"


async def test_inbox_filters(
    client: AsyncClient,
    parties: Parties,
    complaint: dict[str, Any],
    order: Order,
    admin_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    about_order = await client.post(
        COMPLAINTS_URL,
        json={"category": "quality", "description": "Cold", "order_id": str(order.id)},
        headers=auth_headers(parties.customer),
    )
    await client.post(admin_url(complaint["id"], "assign"), json={}, headers=admin_headers)

    by_category = await client.get(
        ADMIN_COMPLAINTS_URL, params={"category": "quality"}, headers=admin_headers
    )
    by_order = await client.get(
        ADMIN_COMPLAINTS_URL, params={"order_id": str(order.id)}, headers=admin_headers
    )
    unassigned = await client.get(
        ADMIN_COMPLAINTS_URL, params={"unassigned": "true"}, headers=admin_headers
    )

    expected = [about_order.json()["id"]]
    assert [c["id"] for c in by_category.json()["items"]] == expected
    assert [c["id"] for c in by_order.json()["items"]] == expected
    assert [c["id"] for c in unassigned.json()["items"]] == expected
