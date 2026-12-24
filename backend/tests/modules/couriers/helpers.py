import uuid
from collections.abc import Iterable
from datetime import UTC, date, datetime
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.couriers.models import (
    MOTOR_VEHICLES,
    Courier,
    CourierDocument,
    CourierDocumentType,
    CourierStatus,
    VehicleType,
)
from app.modules.payouts.models import PayoutAccount, PayoutMethod, PayoutPartyType
from app.modules.uploads.models import Upload, UploadPurpose, UploadStatus
from app.modules.users.models import User

ME_URL = "/api/v1/couriers/me"
ADMIN_COURIERS_URL = "/api/v1/admin/couriers"
INSURANCE_POLICY_NUMBER = "NIC/MTP-2026-0001"
INSURANCE_EXPIRES_ON = "2099-12-31"
# A payout account, needed to submit.
PAYOUT_ACCOUNT = {
    "method": "telebirr",
    "account_holder_name": "Test Account Holder",
    "telebirr_phone": "0911000111",
}


def admin_url(courier_id: object, action: str = "") -> str:
    return f"{ADMIN_COURIERS_URL}/{courier_id}{'/' + action if action else ''}"


def error_code(response: Response) -> str:
    code: str = response.json()["error"]["code"]
    return code


def courier_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "full_name": "Abebe Kebede",
        "vehicle_type": "motorbike",
        "national_id_number": "1234 5678 9012",
        "plate_number": "or 3-a12345",
    }
    body.update(overrides)
    # A motor vehicle's insurance, unless the test sets it.
    if body["vehicle_type"] in MOTOR_VEHICLES:
        body.setdefault("insurance_policy_number", INSURANCE_POLICY_NUMBER.lower())
        body.setdefault("insurance_expires_on", INSURANCE_EXPIRES_ON)
    return body


def payout_account_row(party_type: PayoutPartyType, party_id: uuid.UUID) -> PayoutAccount:
    return PayoutAccount(
        party_type=party_type,
        party_id=party_id,
        method=PayoutMethod.TELEBIRR,
        account_holder_name="Test Account Holder",
        telebirr_phone="+251911000111",
    )


async def confirmed_upload(
    session: AsyncSession,
    owner: User,
    *,
    purpose: UploadPurpose = UploadPurpose.COURIER_DOC,
    status: UploadStatus = UploadStatus.CONFIRMED,
) -> str:
    """Insert an upload as if presigned, PUT and confirmed; returns its object key."""
    key = f"test/{uuid7()}"
    session.add(
        Upload(
            owner_user_id=owner.id,
            purpose=purpose,
            object_key=key,
            content_type="image/jpeg",
            size_bytes=1000,
            status=status,
            confirmed_at=datetime.now(UTC) if status is UploadStatus.CONFIRMED else None,
        )
    )
    await session.flush()
    return key


async def create_courier(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    with_payout_account: bool = True,
    **overrides: Any,
) -> dict[str, Any]:
    response = await client.post(ME_URL, json=courier_body(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    if with_payout_account:
        account = await client.put(f"{ME_URL}/payout-account", json=PAYOUT_ACCOUNT, headers=headers)
        assert account.status_code == 200, account.text
    return body


async def attach_documents(
    client: AsyncClient,
    headers: dict[str, str],
    session: AsyncSession,
    owner: User,
    doc_types: Iterable[str],
) -> None:
    for doc_type in doc_types:
        key = await confirmed_upload(session, owner)
        response = await client.post(
            f"{ME_URL}/documents", json={"type": doc_type, "object_key": key}, headers=headers
        )
        assert response.status_code == 201, response.text


async def insert_courier(
    session: AsyncSession,
    user: User,
    *,
    status: CourierStatus,
    vehicle_type: VehicleType = VehicleType.MOTORBIKE,
    is_online: bool = False,
    with_documents: bool = True,
    with_payout_account: bool = False,
) -> Courier:
    """A complete courier straight in the database, in any status."""
    motor = vehicle_type in MOTOR_VEHICLES
    courier = Courier(
        user_id=user.id,
        full_name="Chaltu Tadesse",
        national_id_number="987654321098",
        vehicle_type=vehicle_type,
        plate_number="OR 2-B5678" if motor else None,
        insurance_policy_number=INSURANCE_POLICY_NUMBER if motor else None,
        insurance_expires_on=date.fromisoformat(INSURANCE_EXPIRES_ON) if motor else None,
        status=status,
        is_online=is_online,
    )
    session.add(courier)
    await session.flush()
    if with_payout_account:
        session.add(payout_account_row(PayoutPartyType.COURIER, courier.id))
        await session.flush()
    if with_documents:
        for doc_type in (
            CourierDocumentType.ID_CARD,
            CourierDocumentType.PHOTO,
            CourierDocumentType.DRIVING_LICENSE,
            CourierDocumentType.VEHICLE_REGISTRATION,
            CourierDocumentType.INSURANCE,
            CourierDocumentType.VEHICLE_PHOTO,
        ):
            session.add(
                CourierDocument(
                    courier_id=courier.id,
                    type=doc_type,
                    object_key=await confirmed_upload(session, user),
                )
            )
        await session.flush()
    return courier
