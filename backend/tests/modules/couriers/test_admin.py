"""Admin endpoints: review queue, detail with document URLs, status changes and their audit rows."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.couriers.models import (
    Courier,
    CourierDocument,
    CourierDocumentStatus,
    CourierStatus,
)
from app.modules.users.models import User, UserRole
from tests.factories import UserFactory
from tests.modules.couriers.helpers import (
    ADMIN_COURIERS_URL,
    ME_URL,
    admin_url,
    attach_documents,
    create_courier,
    error_code,
    insert_courier,
)

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


@pytest.fixture
def make_courier_user(user_factory: UserFactory) -> Callable[[], Any]:
    async def make() -> User:
        return await user_factory(role=UserRole.COURIER)

    return make


async def audit_rows(session: AsyncSession, courier_id: uuid.UUID) -> list[AuditLog]:
    result = await session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_type == "courier", AuditLog.entity_id == courier_id)
        .order_by(AuditLog.created_at, AuditLog.id)
    )
    return list(result)


async def reload(session: AsyncSession, courier: Courier) -> Courier:
    await session.refresh(courier)
    return courier


# ---------------------------------------------------------------------------
# List and detail


async def test_list_review_queue(
    client: AsyncClient,
    headers: dict[str, str],
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
) -> None:
    first = await insert_courier(
        db_session, await make_courier_user(), status=CourierStatus.SUBMITTED
    )
    await insert_courier(db_session, await make_courier_user(), status=CourierStatus.DRAFT)
    await insert_courier(db_session, await make_courier_user(), status=CourierStatus.APPROVED)
    second = await insert_courier(
        db_session, await make_courier_user(), status=CourierStatus.SUBMITTED
    )

    response = await client.get(ADMIN_COURIERS_URL, params={"status": "submitted"}, headers=headers)

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [i["id"] for i in items] == [str(first.id), str(second.id)]
    assert items[0]["user_id"] == str(first.user_id)
    assert items[0]["status"] == "submitted"
    assert items[0]["vehicle_type"] == "motorbike"
    assert items[0]["insurance_expires_on"] == "2099-12-31"
    assert "national_id_number" not in items[0]
    assert "insurance_policy_number" not in items[0]


async def test_list_all_with_paging(
    client: AsyncClient,
    headers: dict[str, str],
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
) -> None:
    couriers = [
        await insert_courier(db_session, await make_courier_user(), status=s)
        for s in (CourierStatus.DRAFT, CourierStatus.APPROVED, CourierStatus.REJECTED)
    ]

    response = await client.get(
        ADMIN_COURIERS_URL, params={"page": 2, "page_size": 1}, headers=headers
    )

    body = response.json()
    assert [i["id"] for i in body["items"]] == [str(couriers[1].id)]
    assert (body["page"], body["page_size"], body["has_next"]) == (2, 1, True)


@pytest.mark.parametrize(
    "params",
    [{"status": "pending"}, {"page": 0}, {"page_size": 51}, {"sort": "nope"}, {"q": ""}],
)
async def test_list_validation_error(
    client: AsyncClient, headers: dict[str, str], params: dict[str, Any]
) -> None:
    response = await client.get(ADMIN_COURIERS_URL, params=params, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_detail_includes_presigned_document_urls(
    client: AsyncClient,
    headers: dict[str, str],
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
) -> None:
    courier = await insert_courier(
        db_session, await make_courier_user(), status=CourierStatus.SUBMITTED
    )
    documents = list(
        await db_session.scalars(
            select(CourierDocument)
            .where(CourierDocument.courier_id == courier.id)
            .order_by(CourierDocument.created_at, CourierDocument.id)
        )
    )

    response = await client.get(admin_url(courier.id), headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user_id"] == str(courier.user_id)
    assert body["national_id_number"] == "987654321098"
    assert body["current_order_count"] == 0
    assert body["last_location_at"] is None
    assert [d["type"] for d in body["documents"]] == [
        "id_card",
        "photo",
        "driving_license",
        "vehicle_registration",
        "insurance",
        "vehicle_photo",
    ]
    assert body["insurance_policy_number"] == "NIC/MTP-2026-0001"
    assert body["insurance_expires_on"] == "2099-12-31"
    for out, document in zip(body["documents"], documents, strict=True):
        assert out["id"] == str(document.id)
        assert out["status"] == "pending"
        assert out["url"] == (
            f"https://storage.test/private/{document.object_key}?method=GET&expires_in=300"
        )
        assert out["url_expires_in"] == 300


# ---------------------------------------------------------------------------
# Approve and reject


async def test_approve(
    client: AsyncClient,
    headers: dict[str, str],
    admin: User,
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
) -> None:
    courier = await insert_courier(
        db_session, await make_courier_user(), status=CourierStatus.SUBMITTED
    )

    response = await client.post(admin_url(courier.id, "approve"), headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "approved"
    assert body["is_online"] is False  # approval does not put anyone online
    assert {d["status"] for d in body["documents"]} == {"verified"}
    statuses = await db_session.scalars(
        select(CourierDocument.status).where(CourierDocument.courier_id == courier.id)
    )
    assert set(statuses) == {CourierDocumentStatus.VERIFIED}
    [row] = await audit_rows(db_session, courier.id)
    assert row.action == "courier.approve"
    assert row.actor_user_id == admin.id
    assert row.before == {"status": "submitted", "rejection_reason": None, "is_online": False}
    assert row.after == {"status": "approved", "rejection_reason": None, "is_online": False}


async def test_reject(
    client: AsyncClient,
    headers: dict[str, str],
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
) -> None:
    courier = await insert_courier(
        db_session, await make_courier_user(), status=CourierStatus.SUBMITTED
    )

    response = await client.post(
        admin_url(courier.id, "reject"),
        json={"reason": "  ID card is unreadable  "},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"
    assert response.json()["rejection_reason"] == "ID card is unreadable"
    [row] = await audit_rows(db_session, courier.id)
    assert row.action == "courier.reject"
    assert row.after == {
        "status": "rejected",
        "rejection_reason": "ID card is unreadable",
        "is_online": False,
    }
    # National ID numbers never reach the audit log.
    assert "national_id_number" not in (row.before or {}) | (row.after or {})


@pytest.mark.parametrize(
    "body", [None, {}, {"reason": ""}, {"reason": "   "}, {"reason": "x" * 1001}]
)
async def test_reject_requires_reason(
    client: AsyncClient,
    headers: dict[str, str],
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
    body: dict[str, Any] | None,
) -> None:
    courier = await insert_courier(
        db_session, await make_courier_user(), status=CourierStatus.SUBMITTED
    )

    response = await client.post(admin_url(courier.id, "reject"), json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
    assert (await reload(db_session, courier)).status is CourierStatus.SUBMITTED


# ---------------------------------------------------------------------------
# Suspend and reactivate


async def test_suspend_forces_online_courier_offline(
    client: AsyncClient,
    headers: dict[str, str],
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
) -> None:
    courier = await insert_courier(
        db_session, await make_courier_user(), status=CourierStatus.APPROVED, is_online=True
    )

    response = await client.post(admin_url(courier.id, "suspend"), headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "suspended"
    assert response.json()["is_online"] is False
    courier = await reload(db_session, courier)
    assert courier.status is CourierStatus.SUSPENDED
    assert courier.is_online is False
    [row] = await audit_rows(db_session, courier.id)
    assert row.action == "courier.suspend"
    assert row.before == {"status": "approved", "rejection_reason": None, "is_online": True}
    assert row.after == {"status": "suspended", "rejection_reason": None, "is_online": False}


async def test_reactivate_keeps_courier_offline(
    client: AsyncClient,
    headers: dict[str, str],
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
) -> None:
    courier = await insert_courier(
        db_session, await make_courier_user(), status=CourierStatus.SUSPENDED
    )

    response = await client.post(admin_url(courier.id, "reactivate"), headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    assert response.json()["is_online"] is False
    [row] = await audit_rows(db_session, courier.id)
    assert row.action == "courier.reactivate"


# ---------------------------------------------------------------------------
# State transitions

ACTIONS: list[tuple[str, dict[str, Any] | None]] = [
    ("approve", None),
    ("reject", {"reason": "No"}),
    ("suspend", None),
    ("reactivate", None),
]
ALLOWED: dict[str, tuple[CourierStatus, CourierStatus]] = {
    "approve": (CourierStatus.SUBMITTED, CourierStatus.APPROVED),
    "reject": (CourierStatus.SUBMITTED, CourierStatus.REJECTED),
    "suspend": (CourierStatus.APPROVED, CourierStatus.SUSPENDED),
    "reactivate": (CourierStatus.SUSPENDED, CourierStatus.APPROVED),
}


@pytest.mark.parametrize("status", list(CourierStatus))
@pytest.mark.parametrize(("action", "body"), ACTIONS)
async def test_transition_matrix(
    client: AsyncClient,
    headers: dict[str, str],
    make_courier_user: Callable[[], Any],
    db_session: AsyncSession,
    status: CourierStatus,
    action: str,
    body: dict[str, Any] | None,
) -> None:
    """Every admin action from every status: one allowed source each, 409 otherwise."""
    courier = await insert_courier(db_session, await make_courier_user(), status=status)
    source, target = ALLOWED[action]

    response = await client.post(admin_url(courier.id, action), json=body, headers=headers)

    if status is source:
        assert response.status_code == 200, response.text
        assert response.json()["status"] == target.value
        assert len(await audit_rows(db_session, courier.id)) == 1
    else:
        assert response.status_code == 409
        assert error_code(response) == "INVALID_COURIER_STATUS"
        assert response.json()["error"]["details"] == {
            "status": status.value,
            "allowed": [source.value],
        }
        assert (await reload(db_session, courier)).status is status
        assert await audit_rows(db_session, courier.id) == []


async def test_full_lifecycle(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    db_session: AsyncSession,
) -> None:
    """draft -> submitted -> rejected -> (fix) -> submitted -> approved -> suspended -> approved."""
    user = await user_factory(role=UserRole.COURIER)
    courier_headers = auth_headers(user)
    created = await create_courier(client, courier_headers, vehicle_type="car")
    courier_id = created["id"]
    await attach_documents(client, courier_headers, db_session, user, ["id_card", "photo"])

    # A car needs a photo, a driving licence, its registration and its insurance.
    response = await client.post(f"{ME_URL}/submit", headers=courier_headers)
    assert response.status_code == 422
    await attach_documents(
        client,
        courier_headers,
        db_session,
        user,
        ["vehicle_photo", "driving_license", "vehicle_registration", "insurance"],
    )
    assert (await client.post(f"{ME_URL}/submit", headers=courier_headers)).status_code == 200

    response = await client.post(
        admin_url(courier_id, "reject"), json={"reason": "Plate does not match"}, headers=headers
    )
    assert response.status_code == 200
    me = (await client.get(ME_URL, headers=courier_headers)).json()
    assert me["status"] == "rejected"
    assert me["rejection_reason"] == "Plate does not match"

    response = await client.patch(
        ME_URL, json={"plate_number": "AA 2-B1234"}, headers=courier_headers
    )
    assert response.status_code == 200
    assert (await client.post(f"{ME_URL}/submit", headers=courier_headers)).status_code == 200

    for action, expected in (
        ("approve", "approved"),
        ("suspend", "suspended"),
        ("reactivate", "approved"),
    ):
        response = await client.post(admin_url(courier_id, action), headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["status"] == expected

    actions = [e.action for e in await audit_rows(db_session, uuid.UUID(courier_id))]
    assert actions == [
        "courier.reject",
        "courier.approve",
        "courier.suspend",
        "courier.reactivate",
    ]


# ---------------------------------------------------------------------------
# Not found, unauthorised and forbidden

ALL_ENDPOINTS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("GET", ADMIN_COURIERS_URL, None),
    ("GET", admin_url(uuid.UUID(int=1)), None),
    *[("POST", admin_url(uuid.UUID(int=1), action), body) for action, body in ACTIONS],
]


@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS[1:])
async def test_unknown_courier_not_found(
    client: AsyncClient,
    headers: dict[str, str],
    method: str,
    url: str,
    body: dict[str, Any] | None,
) -> None:
    response = await client.request(method, url, json=body, headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS)
async def test_unauthorized(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "role",
    [UserRole.COURIER, UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF],
)
@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS)
async def test_non_admin_forbidden(
    client: AsyncClient,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    role: UserRole,
    method: str,
    url: str,
    body: dict[str, Any] | None,
) -> None:
    user = await user_factory(role=role)

    response = await client.request(method, url, json=body, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "FORBIDDEN"


async def test_invalid_courier_id(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(admin_url("not-a-uuid"), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
