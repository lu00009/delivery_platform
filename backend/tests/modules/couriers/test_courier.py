"""Courier endpoints: create, read, update, attach documents, submit."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.couriers.models import CourierStatus, VehicleType
from app.modules.couriers.service import local_today
from app.modules.uploads.models import UploadPurpose, UploadStatus
from app.modules.users.models import User, UserRole, UserStatus
from tests.factories import UserFactory
from tests.modules.couriers.helpers import (
    ME_URL,
    attach_documents,
    confirmed_upload,
    courier_body,
    create_courier,
    error_code,
    insert_courier,
)

AuthHeaders = Callable[[User], dict[str, str]]
DOCUMENTS_URL = f"{ME_URL}/documents"
SUBMIT_URL = f"{ME_URL}/submit"


@pytest.fixture
async def courier_user(user_factory: UserFactory) -> User:
    return await user_factory(role=UserRole.COURIER)


@pytest.fixture
def headers(courier_user: User, auth_headers: AuthHeaders) -> dict[str, str]:
    return auth_headers(courier_user)


# ---------------------------------------------------------------------------
# Create


async def test_create_draft(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(ME_URL, json=courier_body(), headers=headers)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "draft"
    assert body["full_name"] == "Abebe Kebede"
    assert body["vehicle_type"] == "motorbike"
    assert body["national_id_number"] == "1234 5678 9012"
    assert body["plate_number"] == "OR 3-A12345"  # stored in upper case
    assert body["insurance_policy_number"] == "NIC/MTP-2026-0001"  # upper case too
    assert body["insurance_expires_on"] == "2099-12-31"
    assert body["is_online"] is False
    assert body["rating_avg"] is None
    assert body["rating_count"] == 0
    assert body["rejection_reason"] is None
    assert body["documents"] == []
    assert body["required_documents"] == [
        "driving_license",
        "id_card",
        "insurance",
        "photo",
        "vehicle_photo",
        "vehicle_registration",
    ]
    # Operational fields are for admins only.
    assert "current_order_count" not in body
    assert "user_id" not in body


async def test_create_with_only_required_fields(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.post(
        ME_URL, json={"full_name": "Lensa", "vehicle_type": "bicycle"}, headers=headers
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["national_id_number"] is None
    assert body["plate_number"] is None
    assert body["required_documents"] == ["id_card", "photo", "vehicle_photo"]


async def test_create_twice_conflicts(client: AsyncClient, headers: dict[str, str]) -> None:
    await create_courier(client, headers)

    response = await client.post(ME_URL, json=courier_body(), headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "COURIER_ALREADY_EXISTS"


async def test_create_plate_not_allowed_without_motor_vehicle(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.post(ME_URL, json=courier_body(vehicle_type="bicycle"), headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "PLATE_NUMBER_NOT_ALLOWED"


@pytest.mark.parametrize(
    "body",
    [
        {"vehicle_type": "car"},
        {"full_name": "Abebe"},
        {"full_name": "", "vehicle_type": "car"},
        courier_body(vehicle_type="truck"),
        courier_body(vehicle_type="on_foot", plate_number=None),
        courier_body(national_id_number="12"),
        courier_body(national_id_number="12<script>"),
        courier_body(plate_number="A" * 21),
        courier_body(status="approved"),
        courier_body(is_online=True),
    ],
)
async def test_create_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    response = await client.post(ME_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


# ---------------------------------------------------------------------------
# Read


async def test_get_me(client: AsyncClient, headers: dict[str, str]) -> None:
    created = await create_courier(client, headers)

    response = await client.get(ME_URL, headers=headers)

    assert response.status_code == 200
    assert response.json() == created


async def test_get_me_before_create(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.get(ME_URL, headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


async def test_couriers_only_see_their_own_profile(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    auth_headers: AuthHeaders,
) -> None:
    await create_courier(client, headers)
    other = await user_factory(role=UserRole.COURIER)

    response = await client.get(ME_URL, headers=auth_headers(other))

    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Update


async def test_update_changes_only_sent_fields(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    await create_courier(client, headers)

    response = await client.patch(ME_URL, json={"full_name": "Abebe K. Bekele"}, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["full_name"] == "Abebe K. Bekele"
    assert body["vehicle_type"] == "motorbike"
    assert body["plate_number"] == "OR 3-A12345"


async def test_changing_to_bicycle_clears_plate(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    await create_courier(client, headers)

    response = await client.patch(ME_URL, json={"vehicle_type": "bicycle"}, headers=headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["plate_number"] is None
    assert body["insurance_policy_number"] is None
    assert body["insurance_expires_on"] is None
    assert body["required_documents"] == ["id_card", "photo", "vehicle_photo"]


async def test_changing_to_car_with_plate(client: AsyncClient, headers: dict[str, str]) -> None:
    await create_courier(client, headers, vehicle_type="bicycle", plate_number=None)

    response = await client.patch(
        ME_URL, json={"vehicle_type": "car", "plate_number": "AA 3-C9999"}, headers=headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["plate_number"] == "AA 3-C9999"


async def test_changing_to_on_foot_is_refused(client: AsyncClient, headers: dict[str, str]) -> None:
    await create_courier(client, headers)

    response = await client.patch(ME_URL, json={"vehicle_type": "on_foot"}, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_update_plate_not_allowed_on_bicycle(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    await create_courier(client, headers, vehicle_type="bicycle", plate_number=None)

    response = await client.patch(ME_URL, json={"plate_number": "OR 1-123"}, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "PLATE_NUMBER_NOT_ALLOWED"


async def test_create_bajaj(client: AsyncClient, headers: dict[str, str]) -> None:
    body = await create_courier(client, headers, vehicle_type="bajaj")

    assert body["vehicle_type"] == "bajaj"
    assert body["plate_number"] == "OR 3-A12345"
    assert body["insurance_policy_number"] == "NIC/MTP-2026-0001"
    assert body["required_documents"] == [
        "driving_license",
        "id_card",
        "insurance",
        "photo",
        "vehicle_photo",
        "vehicle_registration",
    ]


@pytest.mark.parametrize(
    "insurance",
    [
        {"insurance_policy_number": "P-1"},
        {"insurance_expires_on": "2099-01-01"},
    ],
)
async def test_create_insurance_not_allowed_without_motor_vehicle(
    client: AsyncClient, headers: dict[str, str], insurance: dict[str, str]
) -> None:
    body = courier_body(vehicle_type="bicycle", plate_number=None, **insurance)

    response = await client.post(ME_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "INSURANCE_NOT_ALLOWED"


async def test_update_insurance_not_allowed_on_bicycle(
    client: AsyncClient, headers: dict[str, str]
) -> None:
    await create_courier(client, headers, vehicle_type="bicycle", plate_number=None)

    response = await client.patch(
        ME_URL, json={"insurance_expires_on": "2099-01-01"}, headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "INSURANCE_NOT_ALLOWED"


async def test_update_insurance(client: AsyncClient, headers: dict[str, str]) -> None:
    await create_courier(client, headers, vehicle_type="car")

    response = await client.patch(
        ME_URL,
        json={"insurance_policy_number": " awash/2027/77 ", "insurance_expires_on": "2027-06-30"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["insurance_policy_number"] == "AWASH/2027/77"
    assert body["insurance_expires_on"] == "2027-06-30"


@pytest.mark.parametrize(
    "body",
    [
        {"full_name": None},
        {"vehicle_type": None},
        {"vehicle_type": "truck"},
        {"status": "approved"},
        {"insurance_expires_on": "not-a-date"},
        {"insurance_policy_number": "P"},
        {"insurance_policy_number": "P#1!"},
    ],
)
async def test_update_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    await create_courier(client, headers)

    response = await client.patch(ME_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_update_before_create(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.patch(ME_URL, json={"full_name": "X"}, headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


async def test_update_rejected_courier_is_allowed(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await insert_courier(db_session, courier_user, status=CourierStatus.REJECTED)

    response = await client.patch(ME_URL, json={"full_name": "Fixed Name"}, headers=headers)

    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "status", [CourierStatus.SUBMITTED, CourierStatus.APPROVED, CourierStatus.SUSPENDED]
)
async def test_update_locked_outside_draft_and_rejected(
    client: AsyncClient,
    headers: dict[str, str],
    courier_user: User,
    db_session: AsyncSession,
    status: CourierStatus,
) -> None:
    await insert_courier(db_session, courier_user, status=status)

    response = await client.patch(ME_URL, json={"vehicle_type": "car"}, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_COURIER_STATUS"
    assert response.json()["error"]["details"] == {
        "status": status.value,
        "allowed": ["draft", "rejected"],
    }


# ---------------------------------------------------------------------------
# Documents


async def test_add_document(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await create_courier(client, headers)
    key = await confirmed_upload(db_session, courier_user)

    response = await client.post(
        DOCUMENTS_URL, json={"type": "id_card", "object_key": key}, headers=headers
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["type"] == "id_card"
    assert body["status"] == "pending"
    assert "object_key" not in body
    me = (await client.get(ME_URL, headers=headers)).json()
    assert [d["id"] for d in me["documents"]] == [body["id"]]


async def test_add_document_twice_conflicts(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await create_courier(client, headers)
    key = await confirmed_upload(db_session, courier_user)
    body = {"type": "photo", "object_key": key}
    assert (await client.post(DOCUMENTS_URL, json=body, headers=headers)).status_code == 201

    response = await client.post(DOCUMENTS_URL, json=body, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "DOCUMENT_ALREADY_ATTACHED"


async def test_add_document_needs_confirmed_upload(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await create_courier(client, headers)
    key = await confirmed_upload(db_session, courier_user, status=UploadStatus.PENDING)

    response = await client.post(
        DOCUMENTS_URL, json={"type": "photo", "object_key": key}, headers=headers
    )

    assert response.status_code == 409
    assert error_code(response) == "UPLOAD_NOT_CONFIRMED"


async def test_add_document_wrong_purpose(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await create_courier(client, headers)
    key = await confirmed_upload(db_session, courier_user, purpose=UploadPurpose.MERCHANT_DOC)

    response = await client.post(
        DOCUMENTS_URL, json={"type": "photo", "object_key": key}, headers=headers
    )

    assert response.status_code == 422
    assert error_code(response) == "UPLOAD_PURPOSE_MISMATCH"


async def test_add_document_of_another_user(
    client: AsyncClient,
    headers: dict[str, str],
    user_factory: UserFactory,
    db_session: AsyncSession,
) -> None:
    await create_courier(client, headers)
    other = await user_factory(role=UserRole.COURIER)
    key = await confirmed_upload(db_session, other)

    response = await client.post(
        DOCUMENTS_URL, json={"type": "photo", "object_key": key}, headers=headers
    )

    assert response.status_code == 404
    assert error_code(response) == "UPLOAD_NOT_FOUND"


@pytest.mark.parametrize(
    "body", [{"type": "passport", "object_key": "k"}, {"type": "photo"}, {"object_key": "k"}]
)
async def test_add_document_validation_error(
    client: AsyncClient, headers: dict[str, str], body: dict[str, Any]
) -> None:
    await create_courier(client, headers)

    response = await client.post(DOCUMENTS_URL, json=body, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "VALIDATION_FAILED"


async def test_add_document_before_create(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    key = await confirmed_upload(db_session, courier_user)

    response = await client.post(
        DOCUMENTS_URL, json={"type": "photo", "object_key": key}, headers=headers
    )

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


@pytest.mark.parametrize(
    "status", [CourierStatus.SUBMITTED, CourierStatus.APPROVED, CourierStatus.SUSPENDED]
)
async def test_add_document_locked_outside_draft_and_rejected(
    client: AsyncClient,
    headers: dict[str, str],
    courier_user: User,
    db_session: AsyncSession,
    status: CourierStatus,
) -> None:
    await insert_courier(db_session, courier_user, status=status)
    key = await confirmed_upload(db_session, courier_user)

    response = await client.post(
        DOCUMENTS_URL, json={"type": "photo", "object_key": key}, headers=headers
    )

    assert response.status_code == 409
    assert error_code(response) == "INVALID_COURIER_STATUS"


# ---------------------------------------------------------------------------
# Submit: document requirements per vehicle type

MOTOR_DOCS = ["driving_license", "vehicle_registration", "insurance"]
ALL_DOCS = ["id_card", "photo", "vehicle_photo", *MOTOR_DOCS]


@pytest.mark.parametrize(
    ("vehicle_type", "attached", "missing"),
    [
        # A bicycle: ID card, photo and a photo of the vehicle.
        ("bicycle", ["id_card", "photo", "vehicle_photo"], []),
        ("bicycle", ["id_card", "photo"], ["vehicle_photo"]),
        ("bicycle", ["id_card"], ["photo", "vehicle_photo"]),
        # The other documents are not needed when not required, but allowed.
        ("bicycle", ALL_DOCS, []),
        # Motorbike, bajaj and car: the vehicle photo, a driving licence, the
        # vehicle registration (libre) and the insurance certificate.
        ("motorbike", ALL_DOCS, []),
        ("bajaj", ALL_DOCS, []),
        ("car", ALL_DOCS, []),
        (
            "motorbike",
            ["id_card", "photo", "vehicle_photo", "driving_license", "vehicle_registration"],
            ["insurance"],
        ),
        (
            "bajaj",
            ["id_card", "photo", "vehicle_photo", "driving_license", "insurance"],
            ["vehicle_registration"],
        ),
        (
            "car",
            ["id_card", "photo", "vehicle_photo", "vehicle_registration", "insurance"],
            ["driving_license"],
        ),
        ("car", ["id_card", "photo", *MOTOR_DOCS], ["vehicle_photo"]),
        (
            "bajaj",
            ["id_card", "photo"],
            ["driving_license", "insurance", "vehicle_photo", "vehicle_registration"],
        ),
        ("car", MOTOR_DOCS, ["id_card", "photo", "vehicle_photo"]),
        (
            "motorbike",
            [],
            [
                "driving_license",
                "id_card",
                "insurance",
                "photo",
                "vehicle_photo",
                "vehicle_registration",
            ],
        ),
    ],
)
async def test_submit_document_requirements(
    client: AsyncClient,
    headers: dict[str, str],
    courier_user: User,
    db_session: AsyncSession,
    vehicle_type: str,
    attached: list[str],
    missing: list[str],
) -> None:
    plate = "OR 3-A1" if vehicle_type in ("motorbike", "bajaj", "car") else None
    await create_courier(client, headers, vehicle_type=vehicle_type, plate_number=plate)
    await attach_documents(client, headers, db_session, courier_user, attached)

    response = await client.post(SUBMIT_URL, headers=headers)

    if missing:
        assert response.status_code == 422
        assert error_code(response) == "COURIER_DOCUMENTS_REQUIRED"
        assert response.json()["error"]["details"] == {"missing": missing}
    else:
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "submitted"


async def test_switching_to_motorbike_adds_driving_license_requirement(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await create_courier(client, headers, vehicle_type="bicycle", plate_number=None)
    await attach_documents(
        client, headers, db_session, courier_user, ["id_card", "photo", "vehicle_photo"]
    )
    await client.patch(
        ME_URL,
        json={
            "vehicle_type": "motorbike",
            "plate_number": "OR 1-1",
            "insurance_policy_number": "P-1",
            "insurance_expires_on": "2099-01-01",
        },
        headers=headers,
    )

    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 422
    assert response.json()["error"]["details"] == {
        "missing": ["driving_license", "insurance", "vehicle_registration"]
    }


@pytest.mark.parametrize(
    ("overrides", "missing"),
    [
        ({"national_id_number": None}, ["national_id_number"]),
        ({"plate_number": None}, ["plate_number"]),
        (
            {"vehicle_type": "car", "national_id_number": None, "plate_number": None},
            ["national_id_number", "plate_number"],
        ),
        ({"insurance_policy_number": None}, ["insurance_policy_number"]),
        ({"insurance_expires_on": None}, ["insurance_expires_on"]),
        (
            {"vehicle_type": "bajaj", "plate_number": None, "insurance_policy_number": None},
            ["plate_number", "insurance_policy_number"],
        ),
    ],
)
async def test_submit_incomplete(
    client: AsyncClient,
    headers: dict[str, str],
    courier_user: User,
    db_session: AsyncSession,
    overrides: dict[str, Any],
    missing: list[str],
) -> None:
    await create_courier(client, headers, **overrides)
    await attach_documents(client, headers, db_session, courier_user, ALL_DOCS)

    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "COURIER_INCOMPLETE"
    assert response.json()["error"]["details"] == {"missing": missing}


async def test_submit_needs_a_payout_account(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await create_courier(client, headers, with_payout_account=False)
    await attach_documents(client, headers, db_session, courier_user, ALL_DOCS)

    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "COURIER_INCOMPLETE"
    assert response.json()["error"]["details"] == {"missing": ["payout_account"]}


async def test_submit_with_expired_insurance(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await create_courier(client, headers, insurance_expires_on="2020-01-31")
    await attach_documents(client, headers, db_session, courier_user, ALL_DOCS)

    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 422
    assert error_code(response) == "INSURANCE_EXPIRED"
    assert response.json()["error"]["details"] == {"insurance_expires_on": "2020-01-31"}


async def test_submit_with_insurance_expiring_today(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    await create_courier(client, headers, insurance_expires_on=local_today().isoformat())
    await attach_documents(client, headers, db_session, courier_user, ALL_DOCS)

    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "submitted"


async def test_submit_needs_verified_phone(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    google_only = await user_factory(role=UserRole.COURIER, phone=None)
    headers = auth_headers(google_only)
    await create_courier(client, headers)

    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 403
    assert error_code(response) == "PHONE_REQUIRED"


async def test_resubmit_after_rejection_clears_reason(
    client: AsyncClient, headers: dict[str, str], courier_user: User, db_session: AsyncSession
) -> None:
    courier = await insert_courier(
        db_session, courier_user, status=CourierStatus.REJECTED, with_payout_account=True
    )
    courier.rejection_reason = "Photo is blurry"
    await db_session.flush()

    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "submitted"
    assert response.json()["rejection_reason"] is None


@pytest.mark.parametrize(
    "status", [CourierStatus.SUBMITTED, CourierStatus.APPROVED, CourierStatus.SUSPENDED]
)
async def test_submit_only_from_draft_or_rejected(
    client: AsyncClient,
    headers: dict[str, str],
    courier_user: User,
    db_session: AsyncSession,
    status: CourierStatus,
) -> None:
    await insert_courier(db_session, courier_user, status=status)

    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 409
    assert error_code(response) == "INVALID_COURIER_STATUS"


async def test_submit_before_create(client: AsyncClient, headers: dict[str, str]) -> None:
    response = await client.post(SUBMIT_URL, headers=headers)

    assert response.status_code == 404
    assert error_code(response) == "COURIER_NOT_FOUND"


# ---------------------------------------------------------------------------
# Database guarantees


async def test_database_refuses_online_courier_who_is_not_approved(
    courier_user: User, db_session: AsyncSession
) -> None:
    with pytest.raises(IntegrityError, match="online_only_when_approved"):
        async with db_session.begin_nested():
            await insert_courier(
                db_session, courier_user, status=CourierStatus.SUSPENDED, is_online=True
            )


async def test_database_refuses_plate_without_motor_vehicle(
    courier_user: User, db_session: AsyncSession
) -> None:
    courier = await insert_courier(
        db_session, courier_user, status=CourierStatus.DRAFT, vehicle_type=VehicleType.BICYCLE
    )
    with pytest.raises(IntegrityError, match="plate_number_motor_only"):
        async with db_session.begin_nested():
            courier.plate_number = "OR 1-1"
            await db_session.flush()


async def test_database_refuses_insurance_without_motor_vehicle(
    courier_user: User, db_session: AsyncSession
) -> None:
    courier = await insert_courier(
        db_session, courier_user, status=CourierStatus.DRAFT, vehicle_type=VehicleType.BICYCLE
    )
    with pytest.raises(IntegrityError, match="insurance_motor_only"):
        async with db_session.begin_nested():
            courier.insurance_policy_number = "P-1"
            await db_session.flush()


async def test_database_allows_plate_on_bajaj(courier_user: User, db_session: AsyncSession) -> None:
    courier = await insert_courier(
        db_session, courier_user, status=CourierStatus.DRAFT, vehicle_type=VehicleType.BAJAJ
    )

    assert courier.plate_number == "OR 2-B5678"
    assert courier.insurance_policy_number is not None


# ---------------------------------------------------------------------------
# Unauthorised and forbidden

ENDPOINTS: list[tuple[str, str, dict[str, Any] | None]] = [
    ("GET", ME_URL, None),
    ("POST", ME_URL, courier_body()),
    ("PATCH", ME_URL, {"full_name": "X"}),
    ("POST", DOCUMENTS_URL, {"type": "photo", "object_key": "k"}),
    ("POST", SUBMIT_URL, None),
]


@pytest.mark.parametrize(("method", "url", "body"), ENDPOINTS)
async def test_unauthorized(
    client: AsyncClient, method: str, url: str, body: dict[str, Any] | None
) -> None:
    response = await client.request(method, url, json=body)

    assert response.status_code == 401
    assert error_code(response) == "UNAUTHORIZED"


@pytest.mark.parametrize(
    "role",
    [UserRole.CUSTOMER, UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF, UserRole.ADMIN],
)
@pytest.mark.parametrize(("method", "url", "body"), ENDPOINTS)
async def test_wrong_role_forbidden(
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


async def test_suspended_user_forbidden(
    client: AsyncClient, user_factory: UserFactory, auth_headers: AuthHeaders
) -> None:
    user = await user_factory(role=UserRole.COURIER, status=UserStatus.SUSPENDED)

    response = await client.get(ME_URL, headers=auth_headers(user))

    assert response.status_code == 403
    assert error_code(response) == "ACCOUNT_SUSPENDED"
