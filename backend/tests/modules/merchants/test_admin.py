"""Admin endpoints: review queue, detail with document URLs, status changes and their audit rows."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.merchants.models import (
    Merchant,
    MerchantDocument,
    MerchantDocumentStatus,
    MerchantStatus,
)
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.merchants.helpers import (
    ADMIN_MERCHANTS_URL,
    admin_url,
    attach_document,
    create_merchant,
    error_code,
    insert_merchant,
    merchant_url,
)

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def admin(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.ADMIN)


@pytest.fixture
def headers(admin: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(admin)


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


async def audit_rows(session: AsyncSession, merchant_id: uuid.UUID) -> list[AuditLog]:
    result = await session.scalars(
        select(AuditLog)
        .where(AuditLog.entity_type == "merchant", AuditLog.entity_id == merchant_id)
        .order_by(AuditLog.created_at, AuditLog.id)
    )
    return list(result)


# ---------------------------------------------------------------------------
# List and detail


async def test_list_review_queue(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    first = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)
    await insert_merchant(db_session, owner, status=MerchantStatus.DRAFT)
    await insert_merchant(db_session, owner, status=MerchantStatus.APPROVED)
    second = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)

    response = await client.get(
        ADMIN_MERCHANTS_URL, params={"status": "submitted"}, headers=headers
    )

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert [i["id"] for i in items] == [str(first.id), str(second.id)]
    assert items[0]["owner_user_id"] == str(owner.id)
    assert items[0]["status"] == "submitted"


async def test_list_all_with_paging(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    merchants = [
        await insert_merchant(db_session, owner, status=s)
        for s in (MerchantStatus.DRAFT, MerchantStatus.APPROVED, MerchantStatus.REJECTED)
    ]

    response = await client.get(
        ADMIN_MERCHANTS_URL, params={"page": 2, "page_size": 1}, headers=headers
    )

    body = response.json()
    assert [i["id"] for i in body["items"]] == [str(merchants[1].id)]
    assert (body["page"], body["page_size"], body["has_next"]) == (2, 1, True)


@pytest.mark.parametrize(
    "params",
    [{"status": "pending"}, {"page": 0}, {"page_size": 51}, {"sort": "nope"}, {"q": ""}],
)
async def test_list_validation_error(
    client: AsyncClient, headers: dict[str, str], params: dict[str, Any]
) -> None:
    response = await client.get(ADMIN_MERCHANTS_URL, params=params, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_detail_includes_presigned_document_urls(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)
    document = await db_session.scalar(
        select(MerchantDocument).where(MerchantDocument.merchant_id == merchant.id)
    )
    assert document is not None

    response = await client.get(admin_url(merchant.id), headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["owner_user_id"] == str(owner.id)
    assert body["commission_rate_bps"] is None
    assert body["documents"] == [
        {
            "id": str(document.id),
            "type": "business_license",
            "status": "pending",
            "created_at": body["documents"][0]["created_at"],
            "url": f"https://storage.test/private/{document.object_key}?method=GET&expires_in=300",
            "url_expires_in": 300,
            "content_type": "application/pdf",
        }
    ]


# ---------------------------------------------------------------------------
# Approve


async def test_approve(
    client: AsyncClient,
    headers: dict[str, str],
    admin: User,
    owner: User,
    db_session: AsyncSession,
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)

    response = await client.post(admin_url(merchant.id, "approve"), headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "approved"
    assert [d["status"] for d in body["documents"]] == ["verified"]
    [entry] = await audit_rows(db_session, merchant.id)
    assert entry.actor_user_id == admin.id
    assert entry.action == "merchant.approve"
    assert entry.before == {"status": "submitted", "rejection_reason": None}
    assert entry.after == {"status": "approved", "rejection_reason": None}
    assert str(entry.ip) == "127.0.0.1"


@pytest.mark.parametrize(
    "status",
    [
        MerchantStatus.DRAFT,
        MerchantStatus.APPROVED,
        MerchantStatus.REJECTED,
        MerchantStatus.SUSPENDED,
    ],
)
async def test_cannot_approve_unless_submitted(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    status: MerchantStatus,
) -> None:
    merchant = await insert_merchant(db_session, owner, status=status)

    response = await client.post(admin_url(merchant.id, "approve"), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_MERCHANT_STATUS"
    assert response.json()["error"]["details"] == {
        "status": status.value,
        "allowed": ["submitted"],
    }
    await db_session.refresh(merchant)
    assert merchant.status is status
    assert await audit_rows(db_session, merchant.id) == []


# ---------------------------------------------------------------------------
# Reject


async def test_reject(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)

    response = await client.post(
        admin_url(merchant.id, "reject"), json={"reason": "  Licence is expired  "}, headers=headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "rejected"
    assert response.json()["rejection_reason"] == "Licence is expired"
    [entry] = await audit_rows(db_session, merchant.id)
    assert entry.action == "merchant.reject"
    assert entry.after == {"status": "rejected", "rejection_reason": "Licence is expired"}
    # Documents stay pending; the owner may replace them before resubmitting.
    document = await db_session.scalar(
        select(MerchantDocument).where(MerchantDocument.merchant_id == merchant.id)
    )
    assert document is not None and document.status is MerchantDocumentStatus.PENDING


@pytest.mark.parametrize(
    "body", [None, {}, {"reason": ""}, {"reason": "   "}, {"reason": "x" * 1001}]
)
async def test_reject_requires_reason(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    body: dict[str, Any] | None,
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)

    response = await client.post(admin_url(merchant.id, "reject"), json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"
    await db_session.refresh(merchant)
    assert merchant.status is MerchantStatus.SUBMITTED


async def test_cannot_reject_a_draft(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.DRAFT)

    response = await client.post(
        admin_url(merchant.id, "reject"), json={"reason": "No"}, headers=headers
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_MERCHANT_STATUS"


# ---------------------------------------------------------------------------
# Suspend and reactivate


async def test_suspend_and_reactivate(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.APPROVED)

    suspended = await client.post(admin_url(merchant.id, "suspend"), headers=headers)
    reactivated = await client.post(admin_url(merchant.id, "reactivate"), headers=headers)

    assert suspended.status_code == 200 and suspended.json()["status"] == "suspended"
    assert reactivated.status_code == 200 and reactivated.json()["status"] == "approved"
    entries = await audit_rows(db_session, merchant.id)
    assert [(e.action, e.before, e.after) for e in entries] == [
        (
            "merchant.suspend",
            {"status": "approved", "rejection_reason": None},
            {"status": "suspended", "rejection_reason": None},
        ),
        (
            "merchant.reactivate",
            {"status": "suspended", "rejection_reason": None},
            {"status": "approved", "rejection_reason": None},
        ),
    ]


@pytest.mark.parametrize(
    ("action", "status"),
    [
        ("suspend", MerchantStatus.DRAFT),
        ("suspend", MerchantStatus.SUBMITTED),
        ("suspend", MerchantStatus.SUSPENDED),
        ("reactivate", MerchantStatus.APPROVED),
        ("reactivate", MerchantStatus.REJECTED),
    ],
)
async def test_invalid_suspend_and_reactivate(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    action: str,
    status: MerchantStatus,
) -> None:
    merchant = await insert_merchant(db_session, owner, status=status)

    response = await client.post(admin_url(merchant.id, action), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_MERCHANT_STATUS"


# ---------------------------------------------------------------------------
# The whole flow through the API


async def test_reject_fix_resubmit_approve(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    auth_headers: AuthHeaders,
    db_session: AsyncSession,
) -> None:
    owner_headers = auth_headers(owner)
    created = await create_merchant(client, owner_headers, category="pharmacy")
    merchant_id = created["id"]
    await attach_document(client, owner_headers, db_session, owner, merchant_id, "pharmacy_license")
    submitted = await client.post(merchant_url(merchant_id, "submit"), headers=owner_headers)
    assert submitted.status_code == 200

    rejected = await client.post(
        admin_url(merchant_id, "reject"), json={"reason": "Add your TIN"}, headers=headers
    )
    assert rejected.json()["status"] == "rejected"
    await attach_document(client, owner_headers, db_session, owner, merchant_id, "tin_certificate")
    resubmitted = await client.post(merchant_url(merchant_id, "submit"), headers=owner_headers)
    assert resubmitted.json()["status"] == "submitted"

    approved = await client.post(admin_url(merchant_id, "approve"), headers=headers)

    assert approved.json()["status"] == "approved"
    assert approved.json()["rejection_reason"] is None
    assert [d["status"] for d in approved.json()["documents"]] == ["verified", "verified"]
    stored = await db_session.get(Merchant, uuid.UUID(merchant_id), populate_existing=True)
    assert stored is not None and stored.status is MerchantStatus.APPROVED
    actions = [e.action for e in await audit_rows(db_session, uuid.UUID(merchant_id))]
    assert actions == ["merchant.reject", "merchant.approve"]


# ---------------------------------------------------------------------------
# Not found, unauthorised and forbidden

ACTIONS: list[tuple[str, dict[str, Any] | None]] = [
    ("approve", None),
    ("reject", {"reason": "No"}),
    ("suspend", None),
    ("reactivate", None),
]
ALL_ENDPOINTS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("GET", ADMIN_MERCHANTS_URL, None),
    ("GET", admin_url(uuid.UUID(int=1)), None),
    *[("POST", admin_url(uuid.UUID(int=1), action), body) for action, body in ACTIONS],
]


@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS[1:])
async def test_unknown_merchant_not_found(
    client: AsyncClient,
    headers: dict[str, str],
    method: str,
    url: str,
    body: dict[str, Any] | None,
) -> None:
    response = await client.request(method, url, json=body, headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"


@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS)
async def test_unauthorized(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "role",
    [UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF, UserRole.CUSTOMER, UserRole.COURIER],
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


async def test_owner_cannot_approve_own_merchant(
    client: AsyncClient, owner: User, auth_headers: AuthHeaders, db_session: AsyncSession
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)

    response = await client.post(admin_url(merchant.id, "approve"), headers=auth_headers(owner))

    assert response.status_code == 403
    await db_session.refresh(merchant)
    assert merchant.status is MerchantStatus.SUBMITTED
    assert await audit_rows(db_session, merchant.id) == []


async def test_suspended_admin_forbidden(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    admin = await user_factory(role=UserRole.ADMIN, status=UserStatus.SUSPENDED)

    response = await client.get(ADMIN_MERCHANTS_URL, headers=auth_headers(admin))

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"
