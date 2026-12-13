"""/complaints (filers) and /admin/complaints."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.orders.models import Order
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.catalog.helpers import API, add_staff
from tests.modules.orders.helpers import Parties, error_code, insert_order

Headers = Callable[[User], dict[str, str]]
COMPLAINTS_URL = f"{API}/complaints"
ADMIN_COMPLAINTS_URL = f"{API}/admin/complaints"
LATE = {"category": "late_delivery", "description": "Arrived 50 minutes late, food cold."}
RESOLVE = {"status": "resolved", "resolution_note": "Refunded the delivery fee."}


def admin_url(complaint_id: object, action: str = "") -> str:
    return f"{ADMIN_COMPLAINTS_URL}/{complaint_id}{'/' + action if action else ''}"


@pytest.fixture
async def order(db_session: AsyncSession, parties: Parties) -> Order:
    return await insert_order(
        db_session, parties.customer, parties.merchant, courier=parties.courier
    )


async def file(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any] | None = None
) -> dict[str, Any]:
    response = await client.post(COMPLAINTS_URL, json=body or LATE, headers=headers)
    assert response.status_code == 201, response.text
    complaint: dict[str, Any] = response.json()
    return complaint


# ---------------------------------------------------------------------------
# Filing


async def test_customer_files_about_their_order(
    client: AsyncClient, parties: Parties, order: Order, auth_headers: Headers
) -> None:
    body = await file(client, auth_headers(parties.customer), {**LATE, "order_id": str(order.id)})

    assert body["status"] == "open"
    assert body["created_by_role"] == "customer"
    assert body["order_id"] == str(order.id)
    assert body["assigned_admin_id"] is None
    assert [(e["event_type"], e["to_status"]) for e in body["events"]] == [("created", "open")]


async def test_merchant_staff_and_courier_file_about_the_order(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    order: Order,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    staff = await user_factory(role=UserRole.MERCHANT_STAFF)
    await add_staff(db_session, parties.merchant, staff)
    about = {"category": "behaviour", "description": "Rude at pickup.", "order_id": str(order.id)}

    by_staff = await file(client, auth_headers(staff), about)
    by_owner = await file(client, auth_headers(parties.owner), about)
    by_courier = await file(client, auth_headers(parties.courier_user), about)

    assert [b["created_by_role"] for b in (by_staff, by_owner, by_courier)] == [
        "merchant",
        "merchant",
        "courier",
    ]


async def test_complaint_without_an_order(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    body = await file(
        client,
        auth_headers(parties.courier_user),
        {"category": "payout", "description": "Last week's payout is missing."},
    )

    assert body["order_id"] is None


async def test_order_the_filer_has_no_part_in_not_found(
    client: AsyncClient,
    parties: Parties,
    order: Order,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    stranger_customer = await user_factory(role=UserRole.CUSTOMER)
    other_courier = await user_factory(role=UserRole.COURIER)
    other_owner = await user_factory(role=UserRole.MERCHANT_OWNER)

    for user, order_id in (
        (stranger_customer, order.id),
        (other_courier, order.id),
        (other_owner, order.id),
        (parties.customer, uuid.uuid4()),
    ):
        response = await client.post(
            COMPLAINTS_URL, json={**LATE, "order_id": str(order_id)}, headers=auth_headers(user)
        )
        assert response.status_code == 404, user.role
        assert error_code(response) == "ORDER_NOT_FOUND"


@pytest.mark.parametrize(
    "body",
    [
        {"category": "late_delivery"},
        {"category": "late_delivery", "description": "   "},
        {"category": "late_delivery", "description": "x" * 2001},
        {"category": "weather", "description": "Rain"},
        {**LATE, "order_id": "not-a-uuid"},
        {**LATE, "status": "resolved"},
    ],
    ids=["no-description", "blank", "too-long", "bad-category", "bad-order-id", "extra-field"],
)
async def test_filing_validation(
    client: AsyncClient, parties: Parties, auth_headers: Headers, body: dict[str, Any]
) -> None:
    response = await client.post(COMPLAINTS_URL, json=body, headers=auth_headers(parties.customer))

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_filer_endpoints_unauthorised(client: AsyncClient) -> None:
    for response in (
        await client.post(COMPLAINTS_URL, json=LATE),
        await client.get(COMPLAINTS_URL),
        await client.get(f"{COMPLAINTS_URL}/{uuid.uuid4()}"),
    ):
        assert response.status_code == 401


async def test_admins_cannot_file(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    response = await client.post(COMPLAINTS_URL, json=LATE, headers=auth_headers(parties.admin))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_filers_see_only_their_own(
    client: AsyncClient,
    parties: Parties,
    user_factory: UserFactory,
    auth_headers: Headers,
) -> None:
    mine = await file(client, auth_headers(parties.customer))
    stranger = await user_factory(role=UserRole.CUSTOMER)
    theirs = await file(client, auth_headers(stranger))

    listed = await client.get(COMPLAINTS_URL, headers=auth_headers(parties.customer))
    own = await client.get(f"{COMPLAINTS_URL}/{mine['id']}", headers=auth_headers(parties.customer))
    other = await client.get(
        f"{COMPLAINTS_URL}/{theirs['id']}", headers=auth_headers(parties.customer)
    )

    assert [c["id"] for c in listed.json()["items"]] == [mine["id"]]
    assert own.status_code == 200 and own.json()["events"][0]["event_type"] == "created"
    assert other.status_code == 404
    assert error_code(other) == "COMPLAINT_NOT_FOUND"


# ---------------------------------------------------------------------------
# Admin


@pytest.fixture
def admin_headers(parties: Parties, auth_headers: Headers) -> dict[str, str]:
    return auth_headers(parties.admin)


async def test_admin_works_a_complaint_to_resolution(
    client: AsyncClient,
    db_session: AsyncSession,
    parties: Parties,
    admin_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    complaint = await file(client, auth_headers(parties.customer))
    cid = complaint["id"]

    assigned = await client.post(admin_url(cid, "assign"), json={}, headers=admin_headers)
    started = await client.post(
        admin_url(cid, "status"), json={"status": "in_progress"}, headers=admin_headers
    )
    resolved = await client.post(admin_url(cid, "status"), json=RESOLVE, headers=admin_headers)

    assert assigned.status_code == 200
    assert assigned.json()["assigned_admin_id"] == str(parties.admin.id)
    assert started.json()["status"] == "in_progress"
    assert resolved.status_code == 200
    body = resolved.json()
    assert body["status"] == "resolved"
    assert body["resolution_note"] == RESOLVE["resolution_note"]
    assert body["closed_at"] is not None
    assert [(e["event_type"], e["from_status"], e["to_status"]) for e in body["events"]] == [
        ("created", None, "open"),
        ("assigned", None, None),
        ("status_changed", "open", "in_progress"),
        ("status_changed", "in_progress", "resolved"),
    ]
    # The filer sees the outcome too.
    seen = await client.get(f"{COMPLAINTS_URL}/{cid}", headers=auth_headers(parties.customer))
    assert seen.json()["resolution_note"] == RESOLVE["resolution_note"]
    actions = await db_session.scalars(
        select(AuditLog.action).where(AuditLog.entity_id == uuid.UUID(cid))
    )
    assert sorted(actions) == ["complaint.assign", "complaint.status", "complaint.status"]


async def test_reject_assigns_the_acting_admin(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str], auth_headers: Headers
) -> None:
    complaint = await file(client, auth_headers(parties.customer))

    response = await client.post(
        admin_url(complaint["id"], "status"),
        json={"status": "rejected", "resolution_note": "Delivered on time per GPS."},
        headers=admin_headers,
    )

    assert response.json()["status"] == "rejected"
    assert response.json()["assigned_admin_id"] == str(parties.admin.id)


async def test_closing_needs_a_resolution_note(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str], auth_headers: Headers
) -> None:
    complaint = await file(client, auth_headers(parties.customer))

    for status in ("resolved", "rejected"):
        response = await client.post(
            admin_url(complaint["id"], "status"), json={"status": status}, headers=admin_headers
        )
        assert response.status_code == 422
        assert error_code(response) == "RESOLUTION_NOTE_REQUIRED"


async def test_closed_complaints_stay_closed(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str], auth_headers: Headers
) -> None:
    complaint = await file(client, auth_headers(parties.customer))
    await client.post(admin_url(complaint["id"], "status"), json=RESOLVE, headers=admin_headers)

    reopen = await client.post(
        admin_url(complaint["id"], "status"), json={"status": "open"}, headers=admin_headers
    )
    assign = await client.post(admin_url(complaint["id"], "assign"), json={}, headers=admin_headers)

    assert reopen.status_code == 409
    assert error_code(reopen) == "INVALID_COMPLAINT_TRANSITION"
    assert reopen.json()["error"]["details"]["allowed_next_statuses"] == []
    assert assign.status_code == 409
    assert error_code(assign) == "COMPLAINT_CLOSED"


async def test_assign_to_another_admin(
    client: AsyncClient,
    parties: Parties,
    user_factory: UserFactory,
    admin_headers: dict[str, str],
    auth_headers: Headers,
) -> None:
    colleague = await user_factory(role=UserRole.ADMIN)
    complaint = await file(client, auth_headers(parties.customer))

    to_colleague = await client.post(
        admin_url(complaint["id"], "assign"),
        json={"admin_id": str(colleague.id)},
        headers=admin_headers,
    )
    to_customer = await client.post(
        admin_url(complaint["id"], "assign"),
        json={"admin_id": str(parties.customer.id)},
        headers=admin_headers,
    )
    by_colleague = await client.get(
        ADMIN_COMPLAINTS_URL,
        params={"assigned_admin_id": str(colleague.id)},
        headers=admin_headers,
    )

    assert to_colleague.json()["assigned_admin_id"] == str(colleague.id)
    assert to_customer.status_code == 422
    assert error_code(to_customer) == "ASSIGNEE_NOT_ADMIN"
    assert [c["id"] for c in by_colleague.json()["items"]] == [complaint["id"]]


@pytest.mark.parametrize(
    "body",
    [{"status": "closed"}, {"status": "resolved", "resolution_note": "x" * 1001}, {}],
    ids=["bad-status", "note-too-long", "empty"],
)
async def test_status_validation(
    client: AsyncClient,
    parties: Parties,
    admin_headers: dict[str, str],
    auth_headers: Headers,
    body: dict[str, Any],
) -> None:
    complaint = await file(client, auth_headers(parties.customer))

    response = await client.post(
        admin_url(complaint["id"], "status"), json=body, headers=admin_headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_admin_list_get_and_not_found(
    client: AsyncClient, parties: Parties, admin_headers: dict[str, str], auth_headers: Headers
) -> None:
    first = await file(client, auth_headers(parties.customer))
    second = await file(client, auth_headers(parties.courier_user))
    await client.post(admin_url(first["id"], "status"), json=RESOLVE, headers=admin_headers)

    everything = await client.get(ADMIN_COMPLAINTS_URL, headers=admin_headers)
    still_open = await client.get(
        ADMIN_COMPLAINTS_URL, params={"status": "open"}, headers=admin_headers
    )
    one = await client.get(admin_url(second["id"]), headers=admin_headers)

    assert [c["id"] for c in everything.json()["items"]] == [second["id"], first["id"]]
    assert [c["id"] for c in still_open.json()["items"]] == [second["id"]]
    assert one.json()["created_by_role"] == "courier"
    missing: list[Response] = [
        await client.get(admin_url(uuid.uuid4()), headers=admin_headers),
        await client.post(admin_url(uuid.uuid4(), "assign"), json={}, headers=admin_headers),
        await client.post(admin_url(uuid.uuid4(), "status"), json=RESOLVE, headers=admin_headers),
    ]
    assert [(r.status_code, error_code(r)) for r in missing] == [(404, "COMPLAINT_NOT_FOUND")] * 3


async def test_admin_endpoints_unauthorised_and_forbidden(
    client: AsyncClient, parties: Parties, auth_headers: Headers
) -> None:
    complaint = await file(client, auth_headers(parties.customer))
    calls = [
        ("GET", ADMIN_COMPLAINTS_URL, None),
        ("GET", admin_url(complaint["id"]), None),
        ("POST", admin_url(complaint["id"], "assign"), {}),
        ("POST", admin_url(complaint["id"], "status"), RESOLVE),
    ]
    for method, url, body in calls:
        anonymous = await client.request(method, url, json=body)
        assert anonymous.status_code == 401, url
        for user in (parties.customer, parties.owner, parties.courier_user):
            response = await client.request(method, url, json=body, headers=auth_headers(user))
            assert response.status_code == 403, (url, user.role)
