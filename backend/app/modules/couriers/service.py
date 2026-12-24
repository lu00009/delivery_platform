"""Courier registration by couriers, and review by admins.

Status machine (admin actions are audited)::

    draft ──submit──> submitted ──approve──> approved <──reactivate── suspended
                         │  ^                    └────────suspend────────^
                    reject  └──submit── rejected

- A user with the ``courier`` role has at most one courier profile, reached
  through ``/couriers/me``.
- The courier edits the profile and attaches documents only while ``draft``
  or ``rejected``: every field is checked in the review, so an approved
  courier cannot, say, switch from bicycle to car without a driving licence.
- Required to submit: a national ID number; for a motor vehicle (motorbike,
  bajaj or car) a plate number and the insurance policy number and expiry
  date, which must not have passed (today in Africa/Addis_Ababa); ``id_card``
  and ``photo`` documents, a ``vehicle_photo`` for any vehicle (everyone but
  couriers on foot), plus a ``driving_license``, a ``vehicle_registration``
  (the libre) and an ``insurance`` certificate for a motor vehicle
  (``REQUIRED_DOCUMENTS``); and a payout account
  (``PUT /couriers/me/payout-account``), so finance knows where to pay.
- Suspending forces the courier offline in the same locked update, so a
  suspended courier is never online, not even for a moment. The database
  enforces it too (``online_only_when_approved``).
- Every status change locks the courier row (``SELECT ... FOR UPDATE``), so
  a courier and an admin, or two admins, cannot race each other.
"""

import uuid
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.core.storage import Storage
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.couriers import repository
from app.modules.couriers.errors import (
    CourierAlreadyExists,
    CourierDocumentsRequired,
    CourierIncomplete,
    CourierNotFound,
    DocumentAlreadyAttached,
    InsuranceExpired,
    InsuranceNotAllowed,
    InvalidCourierStatus,
    PlateNumberNotAllowed,
)
from app.modules.couriers.models import (
    MOTOR_VEHICLES,
    Courier,
    CourierDocument,
    CourierDocumentType,
    CourierStatus,
    VehicleType,
)
from app.modules.couriers.repository import CourierSort
from app.modules.couriers.schemas import (
    AdminDocumentOut,
    CourierAdminOut,
    CourierCreateIn,
    CourierOut,
    CourierSummaryOut,
    CourierUpdateIn,
    DocumentIn,
    DocumentOut,
    RejectIn,
)
from app.modules.dispatch.geo import CourierGeo
from app.modules.payouts import repository as payouts_repository
from app.modules.payouts.models import PayoutPartyType
from app.modules.uploads import service as uploads_service
from app.modules.uploads.models import UploadPurpose
from app.modules.users import repository as users_repository
from app.modules.users.models import User

LOCAL_TIMEZONE = ZoneInfo("Africa/Addis_Ababa")
DOCUMENT_URL_EXPIRES_SECONDS = 5 * 60
AUDIT_ENTITY_TYPE = "courier"

INSURANCE_FIELDS = ("insurance_policy_number", "insurance_expires_on")

EDITABLE_STATUSES = frozenset({CourierStatus.DRAFT, CourierStatus.REJECTED})

BASE_DOCUMENTS = frozenset({CourierDocumentType.ID_CARD, CourierDocumentType.PHOTO})
MOTOR_DOCUMENTS = frozenset(
    {
        CourierDocumentType.DRIVING_LICENSE,
        CourierDocumentType.VEHICLE_REGISTRATION,
        CourierDocumentType.INSURANCE,
    }
)


def _required_documents(vehicle: VehicleType) -> frozenset[CourierDocumentType]:
    required = BASE_DOCUMENTS
    if vehicle != VehicleType.ON_FOOT:
        required |= {CourierDocumentType.VEHICLE_PHOTO}
    if vehicle in MOTOR_VEHICLES:
        required |= MOTOR_DOCUMENTS
    return required


REQUIRED_DOCUMENTS: dict[VehicleType, frozenset[CourierDocumentType]] = {
    vehicle: _required_documents(vehicle) for vehicle in VehicleType
}

# Admin action -> (statuses it is allowed from, status it moves to).
ADMIN_TRANSITIONS: dict[str, tuple[frozenset[CourierStatus], CourierStatus]] = {
    "approve": (frozenset({CourierStatus.SUBMITTED}), CourierStatus.APPROVED),
    "reject": (frozenset({CourierStatus.SUBMITTED}), CourierStatus.REJECTED),
    "suspend": (frozenset({CourierStatus.APPROVED}), CourierStatus.SUSPENDED),
    "reactivate": (frozenset({CourierStatus.SUSPENDED}), CourierStatus.APPROVED),
}


# ---------------------------------------------------------------------------
# Output


def _document_out(document: CourierDocument) -> DocumentOut:
    return DocumentOut(
        id=document.id, type=document.type, status=document.status, created_at=document.created_at
    )


def _base_fields(courier: Courier) -> dict[str, Any]:
    return {
        "id": courier.id,
        "full_name": courier.full_name,
        "national_id_number": courier.national_id_number,
        "vehicle_type": courier.vehicle_type,
        "plate_number": courier.plate_number,
        "insurance_policy_number": courier.insurance_policy_number,
        "insurance_expires_on": courier.insurance_expires_on,
        "status": courier.status,
        "rejection_reason": courier.rejection_reason,
        "is_online": courier.is_online,
        "rating_avg": float(courier.rating_avg) if courier.rating_avg is not None else None,
        "rating_count": courier.rating_count,
        "required_documents": sorted(REQUIRED_DOCUMENTS[courier.vehicle_type]),
        "created_at": courier.created_at,
        "updated_at": courier.updated_at,
    }


async def _courier_out(session: AsyncSession, courier: Courier) -> CourierOut:
    documents = await repository.list_documents(session, courier.id)
    return CourierOut(**_base_fields(courier), documents=[_document_out(d) for d in documents])


async def _courier_admin_out(
    session: AsyncSession, storage: Storage, courier: Courier
) -> CourierAdminOut:
    documents = await repository.list_documents(session, courier.id)
    types = await uploads_service.content_types(session, [d.object_key for d in documents])
    bucket = uploads_service.bucket_for(UploadPurpose.COURIER_DOC)
    return CourierAdminOut(
        **_base_fields(courier),
        user_id=courier.user_id,
        phone=await repository.get_user_phone(session, courier.user_id),
        current_order_count=courier.current_order_count,
        last_location_at=courier.last_location_at,
        documents=[
            AdminDocumentOut(
                **_document_out(d).model_dump(),
                url=storage.presign_get(
                    bucket, d.object_key, expires_in=DOCUMENT_URL_EXPIRES_SECONDS
                ),
                url_expires_in=DOCUMENT_URL_EXPIRES_SECONDS,
                content_type=types[d.object_key],
            )
            for d in documents
        ],
    )


def _summary_out(courier: Courier, phone: str | None) -> CourierSummaryOut:
    return CourierSummaryOut(
        id=courier.id,
        user_id=courier.user_id,
        full_name=courier.full_name,
        phone=phone,
        vehicle_type=courier.vehicle_type,
        plate_number=courier.plate_number,
        insurance_expires_on=courier.insurance_expires_on,
        status=courier.status,
        is_online=courier.is_online,
        created_at=courier.created_at,
        updated_at=courier.updated_at,
    )


# ---------------------------------------------------------------------------
# Helpers


def _require_status(courier: Courier, allowed: frozenset[CourierStatus]) -> None:
    if courier.status not in allowed:
        raise InvalidCourierStatus(
            details={"status": courier.status.value, "allowed": sorted(s.value for s in allowed)}
        )


async def _get_mine(session: AsyncSession, user: User, *, for_update: bool = False) -> Courier:
    courier = await repository.get_by_user(session, user.id, for_update=for_update)
    if courier is None:
        raise CourierNotFound()
    return courier


async def _get(
    session: AsyncSession, courier_id: uuid.UUID, *, for_update: bool = False
) -> Courier:
    courier = await repository.get(session, courier_id, for_update=for_update)
    if courier is None:
        raise CourierNotFound()
    return courier


def _apply_fields(courier: Courier, fields: dict[str, Any]) -> None:
    """Set the sent fields (``model_dump(exclude_unset=True)``) and keep the vehicle consistent.

    A plate or insurance sent for a vehicle without them (a bicycle, on foot)
    is a 422; changing to such a vehicle clears the stored ones.
    """
    vehicle_type: VehicleType = fields.get("vehicle_type") or courier.vehicle_type
    if vehicle_type not in MOTOR_VEHICLES:
        details = {"vehicle_type": vehicle_type.value}
        if fields.get("plate_number") is not None:
            raise PlateNumberNotAllowed(details=details)
        if any(fields.get(name) is not None for name in INSURANCE_FIELDS):
            raise InsuranceNotAllowed(details=details)
        fields["plate_number"] = None
        for name in INSURANCE_FIELDS:
            fields[name] = None
    for name, value in fields.items():
        setattr(courier, name, value)


def local_today(now: datetime | None = None) -> date:
    """Today's date in Africa/Addis_Ababa."""
    return (now or datetime.now(LOCAL_TIMEZONE)).astimezone(LOCAL_TIMEZONE).date()


def missing_documents(
    vehicle_type: VehicleType, attached: set[CourierDocumentType]
) -> list[CourierDocumentType]:
    return sorted(REQUIRED_DOCUMENTS[vehicle_type] - attached)


# ---------------------------------------------------------------------------
# Courier


async def get_my_courier(session: AsyncSession, user: User) -> CourierOut:
    return await _courier_out(session, await _get_mine(session, user))


async def create_courier(session: AsyncSession, user: User, data: CourierCreateIn) -> CourierOut:
    # Lock the user row so two concurrent creates cannot both pass the check.
    if await users_repository.get_by_id_for_update(session, user.id) is None:
        raise CourierNotFound()  # the user vanished mid-request
    if await repository.get_by_user(session, user.id) is not None:
        raise CourierAlreadyExists()
    fields = data.model_dump(exclude_unset=True)
    courier = Courier(
        user_id=user.id,
        full_name=fields.pop("full_name"),
        vehicle_type=fields.pop("vehicle_type"),
    )
    _apply_fields(courier, fields)
    return await _courier_out(session, await repository.add(session, courier))


async def update_courier(session: AsyncSession, user: User, data: CourierUpdateIn) -> CourierOut:
    courier = await _get_mine(session, user, for_update=True)
    _require_status(courier, EDITABLE_STATUSES)
    _apply_fields(courier, data.model_dump(exclude_unset=True))
    return await _courier_out(session, await repository.save(session, courier))


async def add_document(session: AsyncSession, user: User, data: DocumentIn) -> DocumentOut:
    courier = await _get_mine(session, user, for_update=True)
    _require_status(courier, EDITABLE_STATUSES)
    await uploads_service.require_confirmed(
        session, user, data.object_key, UploadPurpose.COURIER_DOC
    )
    if await repository.document_key_exists(session, data.object_key):
        raise DocumentAlreadyAttached()
    document = await repository.add_document(
        session,
        CourierDocument(courier_id=courier.id, type=data.type, object_key=data.object_key),
    )
    return _document_out(document)


async def submit_courier(session: AsyncSession, user: User) -> CourierOut:
    """draft | rejected -> submitted, once the details and documents are complete."""
    courier = await _get_mine(session, user, for_update=True)
    _require_status(courier, EDITABLE_STATUSES)

    missing = []
    if courier.national_id_number is None:
        missing.append("national_id_number")
    if courier.vehicle_type in MOTOR_VEHICLES:
        missing.extend(
            name for name in ("plate_number", *INSURANCE_FIELDS) if getattr(courier, name) is None
        )
    if await payouts_repository.get_account(session, PayoutPartyType.COURIER, courier.id) is None:
        missing.append("payout_account")
    if missing:
        raise CourierIncomplete(details={"missing": missing})
    expires_on = courier.insurance_expires_on
    if expires_on is not None and expires_on < local_today():
        raise InsuranceExpired(details={"insurance_expires_on": expires_on.isoformat()})
    documents = await repository.list_documents(session, courier.id)
    missing_docs = missing_documents(courier.vehicle_type, {d.type for d in documents})
    if missing_docs:
        raise CourierDocumentsRequired(details={"missing": [t.value for t in missing_docs]})

    courier.status = CourierStatus.SUBMITTED
    courier.rejection_reason = None
    return await _courier_out(session, await repository.save(session, courier))


# ---------------------------------------------------------------------------
# Admin


async def list_couriers(
    session: AsyncSession,
    *,
    status: CourierStatus | None,
    vehicle_type: VehicleType | None,
    is_online: bool | None,
    q: str | None,
    sort: CourierSort,
    page: PageParams,
) -> Page[CourierSummaryOut]:
    rows = await repository.list_all(
        session,
        status=status,
        vehicle_type=vehicle_type,
        is_online=is_online,
        q=q,
        sort=sort,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build([_summary_out(c, phone) for c, phone in rows])


async def get_courier_for_admin(
    session: AsyncSession, storage: Storage, courier_id: uuid.UUID
) -> CourierAdminOut:
    return await _courier_admin_out(session, storage, await _get(session, courier_id))


def _audit_snapshot(courier: Courier) -> dict[str, Any]:
    # No national ID number or other personal data in the audit log.
    return {
        "status": courier.status.value,
        "rejection_reason": courier.rejection_reason,
        "is_online": courier.is_online,
    }


async def change_status(
    session: AsyncSession,
    storage: Storage,
    actor: AdminActor,
    courier_id: uuid.UUID,
    action: str,
    *,
    reject: RejectIn | None = None,
    geo: CourierGeo | None = None,
) -> CourierAdminOut:
    """Run one of ``ADMIN_TRANSITIONS`` and write its audit row in the same transaction.

    Suspending also takes the courier out of the online-couriers GEO set at
    once, so dispatch never offers it an order again.
    """
    allowed, target = ADMIN_TRANSITIONS[action]
    courier = await _get(session, courier_id, for_update=True)
    _require_status(courier, allowed)
    before = _audit_snapshot(courier)

    courier.status = target
    if action == "approve":
        courier.rejection_reason = None
        await repository.verify_pending_documents(session, courier.id)
    elif action == "reject":
        if reject is None:  # the router always passes it
            raise ValueError("reject needs a reason")
        courier.rejection_reason = reject.reason
    elif action == "suspend":
        courier.is_online = False
    courier = await repository.save(session, courier)
    if action == "suspend" and geo is not None:
        await geo.remove(courier.id)

    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.{action}",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=courier.id,
        before=before,
        after=_audit_snapshot(courier),
    )
    return await _courier_admin_out(session, storage, courier)
