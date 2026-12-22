"""Owner endpoints: create, update, attach documents, submit."""

import uuid
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.merchants.models import (
    MerchantStaff,
    MerchantStaffRole,
    MerchantStatus,
)
from app.modules.uploads.models import UploadPurpose, UploadStatus
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.merchants.helpers import (
    MERCHANTS_URL,
    attach_document,
    confirmed_upload,
    create_merchant,
    error_code,
    insert_merchant,
    merchant_body,
    merchant_url,
)

AuthHeaders = Callable[[User], dict[str, str]]


@pytest.fixture
async def owner(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.MERCHANT_OWNER)


@pytest.fixture
def headers(owner: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(owner)


# ---------------------------------------------------------------------------
# Create


async def test_create_draft(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    response = await client.post(MERCHANTS_URL, json=merchant_body(), headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "draft"
    assert body["name"] == "Adama Burger House"
    assert body["category"] == "food"
    assert body["phone"] == "+251911223344"
    assert body["latitude"] == pytest.approx(8.5414)
    assert body["longitude"] == pytest.approx(39.2689)
    assert body["is_open"] is False
    assert body["prep_time_default_min"] == 20
    assert body["rejection_reason"] is None
    assert body["hours"] == []
    assert body["documents"] == []
    assert "commission_rate_bps" not in body
    # The creator is linked as the owner, ready for staff logins later.
    staff = (
        await db_session.scalars(
            select(MerchantStaff).where(MerchantStaff.merchant_id == uuid.UUID(body["id"]))
        )
    ).all()
    assert [(s.user_id, s.role) for s in staff] == [(owner.id, MerchantStaffRole.OWNER)]


async def test_create_with_only_required_fields(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.post(
        MERCHANTS_URL, json={"name": "Pharma One", "category": "pharmacy"}, headers=headers
    )

    assert response.status_code == 201
    body = response.json()
    assert body["latitude"] is None and body["phone"] is None and body["address_text"] is None


async def test_create_with_hours_and_closed_day(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    hours = [
        {"weekday": 6, "closed": True},
        {"weekday": 0, "opens_at": "08:00", "closes_at": "22:00"},
        {"weekday": 4, "opens_at": "18:00", "closes_at": "02:00"},  # closes after midnight
    ]

    body = await create_merchant(client, headers, hours=hours)

    assert body["hours"] == [
        {"weekday": 0, "closed": False, "opens_at": "08:00:00", "closes_at": "22:00:00"},
        {"weekday": 4, "closed": False, "opens_at": "18:00:00", "closes_at": "02:00:00"},
        {"weekday": 6, "closed": True, "opens_at": None, "closes_at": None},
    ]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": "No category"},
        merchant_body(category="restaurant"),
        merchant_body(name=""),
        merchant_body(name="x" * 121),
        merchant_body(latitude=None),
        {k: v for k, v in merchant_body().items() if k != "longitude"},
        merchant_body(prep_time_default_min=0),
        merchant_body(prep_time_default_min=None),
        merchant_body(hours=[{"weekday": 7, "closed": True}]),
        merchant_body(hours=[{"weekday": 1, "closed": True}, {"weekday": 1, "closed": True}]),
        merchant_body(hours=[{"weekday": 1, "closed": True, "opens_at": "08:00"}]),
        merchant_body(hours=[{"weekday": 1, "opens_at": "08:00"}]),
        merchant_body(hours=[{"weekday": 1, "opens_at": "08:00", "closes_at": "08:00"}]),
        merchant_body(hours=[{"weekday": 1, "opens_at": "25:00", "closes_at": "08:00"}]),
        # Fields the owner never sets.
        merchant_body(status="approved"),
        merchant_body(is_open=True),
        merchant_body(commission_rate_bps=0),
        merchant_body(owner_user_id=str(uuid.uuid4())),
    ],
)
async def test_create_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.post(MERCHANTS_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_create_invalid_phone(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(MERCHANTS_URL, json=merchant_body(phone="12345"), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "INVALID_PHONE"


async def test_create_out_of_range(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(
        MERCHANTS_URL, json=merchant_body(latitude=39.27, longitude=8.54), headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "OUT_OF_RANGE"


# ---------------------------------------------------------------------------
# Update


async def test_update(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create_merchant(client, headers, hours=[{"weekday": 0, "closed": True}])

    response = await client.patch(
        merchant_url(created["id"]),
        json={
            "name": "Adama Burger",
            "description": None,
            "prep_time_default_min": 35,
            "hours": [{"weekday": 2, "opens_at": "09:30", "closes_at": "21:00"}],
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Adama Burger"
    assert body["description"] is None
    assert body["prep_time_default_min"] == 35
    # hours replaces the whole week.
    assert body["hours"] == [
        {"weekday": 2, "closed": False, "opens_at": "09:30:00", "closes_at": "21:00:00"}
    ]
    # Fields not sent are unchanged.
    assert body["phone"] == created["phone"]
    assert body["latitude"] == pytest.approx(created["latitude"])


async def test_update_removes_location(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create_merchant(client, headers)

    response = await client.patch(
        merchant_url(created["id"]), json={"latitude": None, "longitude": None}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["latitude"] is None


async def test_update_logo_and_cover(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
) -> None:
    created = await create_merchant(client, headers)
    logo = await confirmed_upload(db_session, owner, purpose=UploadPurpose.MERCHANT_LOGO)
    cover = await confirmed_upload(db_session, owner, purpose=UploadPurpose.MERCHANT_LOGO)

    response = await client.patch(
        merchant_url(created["id"]), json={"logo_key": logo, "cover_key": cover}, headers=headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["logo_key"] == logo
    assert body["logo_url"] == f"https://storage.test/public/{logo}"
    assert body["cover_url"] == f"https://storage.test/public/{cover}"


@pytest.mark.parametrize(
    ("purpose", "status", "foreign", "code"),
    [
        (UploadPurpose.MERCHANT_DOC, UploadStatus.CONFIRMED, False, "UPLOAD_PURPOSE_MISMATCH"),
        (UploadPurpose.MERCHANT_LOGO, UploadStatus.PENDING, False, "UPLOAD_NOT_CONFIRMED"),
        (UploadPurpose.MERCHANT_LOGO, UploadStatus.CONFIRMED, True, "UPLOAD_NOT_FOUND"),
    ],
)
async def test_update_logo_rejects_bad_upload(
    client: AsyncClient,
    headers: dict[str, str],
    db_session: AsyncSession,
    owner: User,
    user_factory: UserFactory,
    purpose: UploadPurpose,
    status: UploadStatus,
    foreign: bool,
    code: str,
) -> None:
    created = await create_merchant(client, headers)
    uploader = await user_factory(role=UserRole.MERCHANT_OWNER) if foreign else owner
    key = await confirmed_upload(db_session, uploader, purpose=purpose, status=status)

    response = await client.patch(
        merchant_url(created["id"]), json={"logo_key": key}, headers=headers
    )

    assert error_code(response) == code
    assert (await client.patch(merchant_url(created["id"]), json={}, headers=headers)).json()[
        "logo_key"
    ] is None


@pytest.mark.parametrize(
    "body",
    [
        {"name": None},
        {"category": None},
        {"is_open": None},
        {"hours": None},
        {"latitude": 8.5},
        {"status": "approved"},
        {"rejection_reason": None},
    ],
)
async def test_update_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    created = await create_merchant(client, headers)

    response = await client.patch(merchant_url(created["id"]), json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_cannot_update_while_submitted(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.SUBMITTED)

    response = await client.patch(merchant_url(merchant.id), json={"name": "X"}, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_MERCHANT_STATUS"
    assert response.json()["error"]["details"]["status"] == "submitted"


async def test_category_is_locked_after_approval(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.APPROVED)

    changed = await client.patch(
        merchant_url(merchant.id), json={"category": "pharmacy"}, headers=headers
    )
    same = await client.patch(
        merchant_url(merchant.id), json={"category": "food", "is_open": True}, headers=headers
    )

    assert changed.status_code == 409
    assert error_code(changed) == "CATEGORY_LOCKED"
    assert same.status_code == 200
    assert same.json()["is_open"] is True


async def test_category_can_change_in_draft(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create_merchant(client, headers)

    response = await client.patch(
        merchant_url(created["id"]), json={"category": "grocery_shop"}, headers=headers
    )

    assert response.json()["category"] == "grocery_shop"


# ---------------------------------------------------------------------------
# Documents


async def test_attach_document(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    created = await create_merchant(client, headers)

    document = await attach_document(client, headers, db_session, owner, created["id"])

    assert document["type"] == "business_license"
    assert document["status"] == "pending"
    after = await client.patch(merchant_url(created["id"]), json={}, headers=headers)
    assert [d["id"] for d in after.json()["documents"]] == [document["id"]]


@pytest.mark.parametrize(
    ("purpose", "status", "http_status", "code"),
    [
        (UploadPurpose.MERCHANT_DOC, UploadStatus.PENDING, 409, "UPLOAD_NOT_CONFIRMED"),
        (UploadPurpose.MERCHANT_LOGO, UploadStatus.CONFIRMED, 422, "UPLOAD_PURPOSE_MISMATCH"),
    ],
)
async def test_attach_document_rejects_bad_upload(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    purpose: UploadPurpose,
    status: UploadStatus,
    http_status: int,
    code: str,
) -> None:
    created = await create_merchant(client, headers)
    key = await confirmed_upload(db_session, owner, purpose=purpose, status=status)

    response = await client.post(
        merchant_url(created["id"], "documents"),
        json={"type": "business_license", "object_key": key},
        headers=headers,
    )

    assert response.status_code == http_status
    assert error_code(response) == code


async def test_attach_same_file_twice(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    created = await create_merchant(client, headers)
    key = await confirmed_upload(db_session, owner)
    body = {"type": "business_license", "object_key": key}
    await client.post(merchant_url(created["id"], "documents"), json=body, headers=headers)

    response = await client.post(
        merchant_url(created["id"], "documents"), json=body, headers=headers
    )

    assert response.status_code == 409
    assert error_code(response) == "DOCUMENT_ALREADY_ATTACHED"


@pytest.mark.parametrize("status", [MerchantStatus.SUBMITTED, MerchantStatus.APPROVED])
async def test_attach_document_only_before_review(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    status: MerchantStatus,
) -> None:
    merchant = await insert_merchant(db_session, owner, status=status)
    key = await confirmed_upload(db_session, owner)

    response = await client.post(
        merchant_url(merchant.id, "documents"),
        json={"type": "tin_certificate", "object_key": key},
        headers=headers,
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_MERCHANT_STATUS"


@pytest.mark.parametrize(
    "body", [{}, {"type": "passport", "object_key": "k"}, {"type": "id_card", "object_key": ""}]
)
async def test_attach_document_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    created = await create_merchant(client, headers)

    response = await client.post(
        merchant_url(created["id"], "documents"), json=body, headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Submit


async def test_submit(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    created = await create_merchant(client, headers)
    await attach_document(client, headers, db_session, owner, created["id"])

    response = await client.post(merchant_url(created["id"], "submit"), headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "submitted"


async def test_cannot_submit_twice(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    created = await create_merchant(client, headers)
    await attach_document(client, headers, db_session, owner, created["id"])
    await client.post(merchant_url(created["id"], "submit"), headers=headers)

    response = await client.post(merchant_url(created["id"], "submit"), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_MERCHANT_STATUS"
    assert response.json()["error"]["details"] == {
        "status": "submitted",
        "allowed": ["draft", "rejected"],
    }


@pytest.mark.parametrize("status", [MerchantStatus.APPROVED, MerchantStatus.SUSPENDED])
async def test_cannot_submit_after_review(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    status: MerchantStatus,
) -> None:
    merchant = await insert_merchant(db_session, owner, status=status)

    response = await client.post(merchant_url(merchant.id, "submit"), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_MERCHANT_STATUS"


async def test_submit_without_documents(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create_merchant(client, headers)

    response = await client.post(merchant_url(created["id"], "submit"), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "LICENSE_DOCUMENT_REQUIRED"
    assert response.json()["error"]["details"] == {
        "one_of": ["business_license", "pharmacy_license"]
    }


@pytest.mark.parametrize(
    ("category", "documents", "missing"),
    [
        ("food", ["tin_certificate", "id_card"], ["business_license", "pharmacy_license"]),
        ("pharmacy", ["business_license", "tin_certificate"], ["pharmacy_license"]),
        ("pharmacy", [], ["pharmacy_license"]),
    ],
)
async def test_submit_without_required_license(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    category: str,
    documents: list[str],
    missing: list[str],
) -> None:
    created = await create_merchant(client, headers, category=category)
    for doc_type in documents:
        await attach_document(client, headers, db_session, owner, created["id"], doc_type)

    response = await client.post(merchant_url(created["id"], "submit"), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "LICENSE_DOCUMENT_REQUIRED"
    assert response.json()["error"]["details"] == {"one_of": missing}


@pytest.mark.parametrize(
    ("category", "doc_type"),
    [
        ("pharmacy", "pharmacy_license"),
        ("grocery_shop", "business_license"),
        ("grocery_shop", "pharmacy_license"),
    ],
)
async def test_submit_with_accepted_license(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    category: str,
    doc_type: str,
) -> None:
    created = await create_merchant(client, headers, category=category)
    await attach_document(client, headers, db_session, owner, created["id"], doc_type)

    response = await client.post(merchant_url(created["id"], "submit"), headers=headers)

    assert response.status_code == 200, response.text


async def test_submit_incomplete(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    response = await client.post(
        MERCHANTS_URL, json={"name": "Half done", "category": "food"}, headers=headers
    )
    merchant_id = response.json()["id"]
    await attach_document(client, headers, db_session, owner, merchant_id)

    response = await client.post(merchant_url(merchant_id, "submit"), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "MERCHANT_INCOMPLETE"
    assert response.json()["error"]["details"] == {
        "missing": ["phone", "location", "address_text", "payout_account"]
    }


async def test_submit_needs_a_payout_account(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    created = await create_merchant(client, headers, with_payout_account=False)
    await attach_document(client, headers, db_session, owner, created["id"])

    response = await client.post(merchant_url(created["id"], "submit"), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "MERCHANT_INCOMPLETE"
    assert response.json()["error"]["details"] == {"missing": ["payout_account"]}


async def test_submit_needs_verified_phone(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    google_only_owner = await user_factory(role=UserRole.MERCHANT_OWNER, phone=None)
    headers = auth_headers(google_only_owner)
    created = await create_merchant(client, headers)

    response = await client.post(merchant_url(created["id"], "submit"), headers=headers)

    assert response.status_code == 403
    assert error_code(response) == "PHONE_REQUIRED"


async def test_resubmit_after_rejection_clears_reason(
    client: AsyncClient, headers: dict[str, str], owner: User, db_session: AsyncSession
) -> None:
    merchant = await insert_merchant(
        db_session, owner, status=MerchantStatus.REJECTED, with_payout_account=True
    )
    merchant.rejection_reason = "Licence is blurry"
    await db_session.flush()
    fixed = await client.patch(merchant_url(merchant.id), json={"name": "Fixed"}, headers=headers)
    assert fixed.json()["rejection_reason"] == "Licence is blurry"

    response = await client.post(merchant_url(merchant.id, "submit"), headers=headers)

    assert response.status_code == 200
    assert response.json()["status"] == "submitted"
    assert response.json()["rejection_reason"] is None


# ---------------------------------------------------------------------------
# Not found, unauthorised and forbidden

OWNER_ENDPOINTS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("PATCH", merchant_url(uuid.UUID(int=1)), {"name": "X"}),
    ("POST", merchant_url(uuid.UUID(int=1), "documents"), {"type": "id_card", "object_key": "k"}),
    ("POST", merchant_url(uuid.UUID(int=1), "submit"), None),
]


@pytest.mark.parametrize(("method", "url", "body"), OWNER_ENDPOINTS)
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


@pytest.mark.parametrize(
    ("method", "action", "body"),
    [("PATCH", "", {"name": "Hijacked"}), ("POST", "submit", None)],
)
async def test_another_owners_merchant_is_not_found(
    client: AsyncClient,
    headers: dict[str, str],
    owner: User,
    db_session: AsyncSession,
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
    method: str,
    action: str,
    body: dict[str, Any] | None,
) -> None:
    merchant = await insert_merchant(db_session, owner, status=MerchantStatus.DRAFT)
    intruder = await user_factory(role=UserRole.MERCHANT_OWNER)

    response = await client.request(
        method, merchant_url(merchant.id, action), json=body, headers=auth_headers(intruder)
    )

    assert response.status_code == 404
    assert error_code(response) == "MERCHANT_NOT_FOUND"
    await db_session.refresh(merchant)
    assert merchant.status is MerchantStatus.DRAFT and merchant.name == "Nafyad Grocery"


ALL_ENDPOINTS = [("POST", MERCHANTS_URL, merchant_body()), *OWNER_ENDPOINTS]


@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS)
async def test_unauthorized(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "role", [UserRole.CUSTOMER, UserRole.COURIER, UserRole.MERCHANT_STAFF, UserRole.ADMIN]
)
@pytest.mark.parametrize(("method", "url", "body"), ALL_ENDPOINTS)
async def test_forbidden_for_other_roles(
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


async def test_forbidden_for_suspended_owner(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(role=UserRole.MERCHANT_OWNER, status=UserStatus.SUSPENDED)

    response = await client.post(MERCHANTS_URL, json=merchant_body(), headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"
