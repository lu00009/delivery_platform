"""Merchant registration by owners, and review by admins.

Status machine (admin actions are audited)::

    draft ──submit──> submitted ──approve──> approved <──reactivate── suspended
                         │  ^                    └────────suspend────────^
                    reject  └──submit── rejected

- Owners edit their merchant in any status except ``submitted`` (the admin
  reviews exactly what was submitted). The category is fixed once approved,
  because it decides which licences are required.
- Documents can be attached only while ``draft`` or ``rejected``.
- Every status change locks the merchant row (``SELECT ... FOR UPDATE``), so
  an owner and an admin, or two admins, cannot race each other.

An owner only ever sees their own merchants: another owner's merchant id gets
the same 404 ``MERCHANT_NOT_FOUND`` as an id that does not exist.

Staff (owner only): the owner adds people by phone number. A phone without
an account gets a new ``merchant_staff`` user, who signs in with that phone
(OTP) in the merchant app or portal; a phone of an existing staff user adds
them to this merchant as well. A phone of any other kind of account
(customer, courier, owner, admin) cannot be added: a user has one role.

Store switch (``POST /merchant/store/open|close``, owner or staff): turns
``is_open`` on or off. Closing pauses new orders only, because checkout
refuses a closed merchant; orders already placed carry on. Opening needs an
approved merchant.
"""

import re
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.core.phone import normalize_phone
from app.core.storage import Storage
from app.db.ids import uuid7
from app.modules.addresses.errors import OutOfRange
from app.modules.addresses.repository import point
from app.modules.addresses.service import LATITUDE_RANGE, LONGITUDE_RANGE
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.merchants import repository
from app.modules.merchants.errors import (
    CannotRemoveOwner,
    CategoryLocked,
    DocumentAlreadyAttached,
    InvalidMerchantStatus,
    LicenseDocumentRequired,
    MerchantCategoryDisabled,
    MerchantIdRequired,
    MerchantIncomplete,
    MerchantNotFound,
    PhoneNotInvitable,
    StaffAlreadyAdded,
    StaffLimitReached,
    StaffNotFound,
)
from app.modules.merchants.models import (
    SLUG_MAX_LENGTH,
    Merchant,
    MerchantCategory,
    MerchantDocument,
    MerchantDocumentType,
    MerchantHours,
    MerchantStaff,
    MerchantStaffRole,
    MerchantStatus,
)
from app.modules.merchants.repository import MerchantSort
from app.modules.merchants.schemas import (
    AdminDocumentOut,
    CommissionIn,
    DocumentIn,
    DocumentOut,
    HoursIn,
    HoursOut,
    MerchantAdminOut,
    MerchantCategoriesOut,
    MerchantCategoryStateIn,
    MerchantCategoryStateOut,
    MerchantCreateIn,
    MerchantOut,
    MerchantOwnerMeOut,
    MerchantStaffMeOut,
    MerchantSummaryOut,
    MerchantUpdateIn,
    RejectIn,
    StaffInviteIn,
    StaffListOut,
    StaffOut,
    StoreStatusOut,
)
from app.modules.payouts import repository as payouts_repository
from app.modules.payouts.models import PayoutPartyType
from app.modules.uploads import service as uploads_service
from app.modules.uploads.models import UploadPurpose
from app.modules.users import repository as users_repository
from app.modules.users.models import User, UserRole

DOCUMENT_URL_EXPIRES_SECONDS = 5 * 60
# Staff members (the owner not counted) per merchant.
MAX_STAFF = 20
AUDIT_ENTITY_TYPE = "merchant"

EDITABLE_STATUSES = frozenset(
    {
        MerchantStatus.DRAFT,
        MerchantStatus.REJECTED,
        MerchantStatus.APPROVED,
        MerchantStatus.SUSPENDED,
    }
)
REVIEWABLE_STATUSES = frozenset({MerchantStatus.DRAFT, MerchantStatus.REJECTED})
LICENSE_TYPES = frozenset(
    {MerchantDocumentType.BUSINESS_LICENSE, MerchantDocumentType.PHARMACY_LICENSE}
)

# Admin action -> (statuses it is allowed from, status it moves to).
ADMIN_TRANSITIONS: dict[str, tuple[frozenset[MerchantStatus], MerchantStatus]] = {
    "approve": (frozenset({MerchantStatus.SUBMITTED}), MerchantStatus.APPROVED),
    "reject": (frozenset({MerchantStatus.SUBMITTED}), MerchantStatus.REJECTED),
    "suspend": (frozenset({MerchantStatus.APPROVED}), MerchantStatus.SUSPENDED),
    "reactivate": (frozenset({MerchantStatus.SUSPENDED}), MerchantStatus.APPROVED),
}


# ---------------------------------------------------------------------------
# Output


def _hours_out(hours: list[MerchantHours]) -> list[HoursOut]:
    return [
        HoursOut(weekday=h.weekday, closed=h.is_closed, opens_at=h.opens_at, closes_at=h.closes_at)
        for h in hours
    ]


def _document_out(document: MerchantDocument) -> DocumentOut:
    return DocumentOut(
        id=document.id, type=document.type, status=document.status, created_at=document.created_at
    )


def _base_fields(
    storage: Storage, merchant: Merchant, hours: list[MerchantHours]
) -> dict[str, Any]:
    return {
        "id": merchant.id,
        "name": merchant.name,
        "slug": merchant.slug,
        "category": merchant.category,
        "description": merchant.description,
        "phone": merchant.phone,
        "latitude": merchant.latitude,
        "longitude": merchant.longitude,
        "address_text": merchant.address_text,
        "logo_key": merchant.logo_key,
        "logo_url": storage.public_url(merchant.logo_key) if merchant.logo_key else None,
        "cover_key": merchant.cover_key,
        "cover_url": storage.public_url(merchant.cover_key) if merchant.cover_key else None,
        "status": merchant.status,
        "rejection_reason": merchant.rejection_reason,
        "is_open": merchant.is_open,
        "prep_time_default_min": merchant.prep_time_default_min,
        "hours": _hours_out(hours),
        "created_at": merchant.created_at,
        "updated_at": merchant.updated_at,
    }


async def _merchant_out(session: AsyncSession, storage: Storage, merchant: Merchant) -> MerchantOut:
    hours = await repository.list_hours(session, merchant.id)
    documents = await repository.list_documents(session, merchant.id)
    return MerchantOut(
        **_base_fields(storage, merchant, hours),
        documents=[_document_out(d) for d in documents],
    )


async def _merchant_admin_out(
    session: AsyncSession, storage: Storage, merchant: Merchant
) -> MerchantAdminOut:
    hours = await repository.list_hours(session, merchant.id)
    documents = await repository.list_documents(session, merchant.id)
    types = await uploads_service.content_types(session, [d.object_key for d in documents])
    bucket = uploads_service.bucket_for(UploadPurpose.MERCHANT_DOC)
    return MerchantAdminOut(
        **_base_fields(storage, merchant, hours),
        owner_user_id=merchant.owner_user_id,
        commission_rate_bps=merchant.commission_rate_bps,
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


def _summary_out(merchant: Merchant) -> MerchantSummaryOut:
    return MerchantSummaryOut(
        id=merchant.id,
        owner_user_id=merchant.owner_user_id,
        name=merchant.name,
        category=merchant.category,
        status=merchant.status,
        phone=merchant.phone,
        address_text=merchant.address_text,
        created_at=merchant.created_at,
        updated_at=merchant.updated_at,
    )


# ---------------------------------------------------------------------------
# Helpers


def _require_status(merchant: Merchant, allowed: frozenset[MerchantStatus]) -> None:
    if merchant.status not in allowed:
        raise InvalidMerchantStatus(
            details={"status": merchant.status.value, "allowed": sorted(s.value for s in allowed)}
        )


def _check_in_range(latitude: float, longitude: float) -> None:
    for field, value, (low, high) in (
        ("latitude", latitude, LATITUDE_RANGE),
        ("longitude", longitude, LONGITUDE_RANGE),
    ):
        if not low <= value <= high:
            raise OutOfRange(details={"field": field, "min": low, "max": high})


async def _get_owned(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, *, for_update: bool = False
) -> Merchant:
    merchant = await repository.get_for_owner(session, user.id, merchant_id, for_update=for_update)
    if merchant is None:
        raise MerchantNotFound()
    return merchant


async def _get(
    session: AsyncSession, merchant_id: uuid.UUID, *, for_update: bool = False
) -> Merchant:
    merchant = await repository.get(session, merchant_id, for_update=for_update)
    if merchant is None:
        raise MerchantNotFound()
    return merchant


def _hours_rows(merchant_id: uuid.UUID, hours: list[HoursIn]) -> list[MerchantHours]:
    return [
        MerchantHours(
            merchant_id=merchant_id,
            weekday=h.weekday,
            is_closed=h.closed,
            opens_at=h.opens_at,
            closes_at=h.closes_at,
        )
        for h in hours
    ]


async def _apply_fields(
    session: AsyncSession, user: User, merchant: Merchant, fields: dict[str, Any]
) -> None:
    """Validate and set the sent fields on ``merchant``.

    ``fields`` is ``model_dump(exclude_unset=True)`` without ``hours``.
    """
    if "latitude" in fields:
        latitude, longitude = fields.pop("latitude"), fields.pop("longitude")
        if latitude is None:
            merchant.location = None
        else:
            _check_in_range(latitude, longitude)
            merchant.location = point(latitude, longitude)
    if fields.get("phone") is not None:
        fields["phone"] = normalize_phone(fields["phone"])
    for name in ("logo_key", "cover_key"):
        if fields.get(name) is not None:
            await uploads_service.require_confirmed(
                session, user, fields[name], UploadPurpose.MERCHANT_LOGO
            )
    for name, value in fields.items():
        setattr(merchant, name, value)


_NON_SLUG_CHARS = re.compile(r"[^a-z0-9]+")
# Room for "-" and the 6-character suffix added on a collision.
_SLUG_BASE_MAX_LENGTH = SLUG_MAX_LENGTH - 7


def slug_base(name: str) -> str:
    """``"Adama Burger House!"`` -> ``"adama-burger-house"``; ``"merchant"`` if nothing is left.

    Non-ASCII names (Amharic) have no ASCII letters, so they fall back to
    ``merchant`` and get the id suffix.
    """
    base = _NON_SLUG_CHARS.sub("-", name.lower()).strip("-")[:_SLUG_BASE_MAX_LENGTH].strip("-")
    return base or "merchant"


async def _new_slug(session: AsyncSession, merchant: Merchant) -> str:
    base = slug_base(merchant.name)
    if base != "merchant" and not await repository.slug_exists(session, base):
        return base
    # The id's last hex digits are random (UUIDv7), so the suffixed slug is unique
    # in practice; the unique index is the final guard.
    return f"{base}-{merchant.id.hex[-6:]}"


# ---------------------------------------------------------------------------
# Owner


async def _require_category_enabled(session: AsyncSession, category: MerchantCategory) -> None:
    if category in await repository.disabled_categories(session):
        raise MerchantCategoryDisabled(details={"category": category.value})


async def create_merchant(
    session: AsyncSession, storage: Storage, user: User, data: MerchantCreateIn
) -> MerchantOut:
    await _require_category_enabled(session, data.category)
    fields = data.model_dump(exclude_unset=True, exclude={"hours"})
    merchant = Merchant(
        id=uuid7(),
        owner_user_id=user.id,
        name=fields.pop("name"),
        category=fields.pop("category"),
    )
    merchant.slug = await _new_slug(session, merchant)
    await _apply_fields(session, user, merchant, fields)
    merchant = await repository.add(session, merchant)
    await repository.add_staff(
        session,
        MerchantStaff(merchant_id=merchant.id, user_id=user.id, role=MerchantStaffRole.OWNER),
    )
    if data.hours is not None:
        await repository.replace_hours(session, merchant.id, _hours_rows(merchant.id, data.hours))
    return await _merchant_out(session, storage, merchant)


async def update_merchant(
    session: AsyncSession,
    storage: Storage,
    user: User,
    merchant_id: uuid.UUID,
    data: MerchantUpdateIn,
) -> MerchantOut:
    merchant = await _get_owned(session, user, merchant_id, for_update=True)
    _require_status(merchant, EDITABLE_STATUSES)
    fields = data.model_dump(exclude_unset=True, exclude={"hours"})
    category = fields.get("category")
    if (
        category is not None
        and category is not merchant.category
        and merchant.status not in REVIEWABLE_STATUSES
    ):
        raise CategoryLocked()
    if category is not None and category is not merchant.category:
        await _require_category_enabled(session, category)
    await _apply_fields(session, user, merchant, fields)
    merchant = await repository.save(session, merchant)
    if data.hours is not None:
        await repository.replace_hours(session, merchant.id, _hours_rows(merchant.id, data.hours))
    return await _merchant_out(session, storage, merchant)


async def add_document(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, data: DocumentIn
) -> DocumentOut:
    merchant = await _get_owned(session, user, merchant_id, for_update=True)
    _require_status(merchant, REVIEWABLE_STATUSES)
    await uploads_service.require_confirmed(
        session, user, data.object_key, UploadPurpose.MERCHANT_DOC
    )
    if await repository.document_key_exists(session, data.object_key):
        raise DocumentAlreadyAttached()
    document = await repository.add_document(
        session,
        MerchantDocument(merchant_id=merchant.id, type=data.type, object_key=data.object_key),
    )
    return _document_out(document)


def _missing_license_types(
    category: MerchantCategory, attached: set[MerchantDocumentType]
) -> list[str]:
    if category is MerchantCategory.PHARMACY:
        required = {MerchantDocumentType.PHARMACY_LICENSE}
        return [t.value for t in required - attached]
    if attached & LICENSE_TYPES:
        return []
    return sorted(t.value for t in LICENSE_TYPES)


async def submit_merchant(
    session: AsyncSession, storage: Storage, user: User, merchant_id: uuid.UUID
) -> MerchantOut:
    """draft | rejected -> submitted. Needs a phone, a location, an address, a payout
    account (``PUT /merchants/{id}/payout-account``) and a licence.

    A pharmacy needs a ``pharmacy_license``; any other merchant a
    ``business_license`` or ``pharmacy_license``.
    """
    merchant = await _get_owned(session, user, merchant_id, for_update=True)
    _require_status(merchant, REVIEWABLE_STATUSES)
    await _require_category_enabled(session, merchant.category)

    missing = [
        name
        for name, value in (
            ("phone", merchant.phone),
            ("location", merchant.location),
            ("address_text", merchant.address_text),
        )
        if value is None
    ]
    if await payouts_repository.get_account(session, PayoutPartyType.MERCHANT, merchant.id) is None:
        missing.append("payout_account")
    if missing:
        raise MerchantIncomplete(details={"missing": missing})
    documents = await repository.list_documents(session, merchant.id)
    missing_licenses = _missing_license_types(merchant.category, {d.type for d in documents})
    if missing_licenses:
        # For a pharmacy: the one licence it needs; otherwise: any one of them.
        raise LicenseDocumentRequired(details={"one_of": missing_licenses})

    merchant.status = MerchantStatus.SUBMITTED
    merchant.rejection_reason = None
    return await _merchant_out(session, storage, await repository.save(session, merchant))


# ---------------------------------------------------------------------------
# Admin


async def list_merchants(
    session: AsyncSession,
    *,
    status: MerchantStatus | None,
    category: MerchantCategory | None,
    q: str | None,
    sort: MerchantSort,
    page: PageParams,
) -> Page[MerchantSummaryOut]:
    merchants = await repository.list_all(
        session,
        status=status,
        category=category,
        q=q,
        sort=sort,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build([_summary_out(m) for m in merchants])


async def get_merchant_for_admin(
    session: AsyncSession, storage: Storage, merchant_id: uuid.UUID
) -> MerchantAdminOut:
    return await _merchant_admin_out(session, storage, await _get(session, merchant_id))


def _audit_snapshot(merchant: Merchant) -> dict[str, Any]:
    return {"status": merchant.status.value, "rejection_reason": merchant.rejection_reason}


async def change_status(
    session: AsyncSession,
    storage: Storage,
    actor: AdminActor,
    merchant_id: uuid.UUID,
    action: str,
    *,
    reject: RejectIn | None = None,
) -> MerchantAdminOut:
    """Run one of ``ADMIN_TRANSITIONS`` and write its audit row in the same transaction."""
    allowed, target = ADMIN_TRANSITIONS[action]
    merchant = await _get(session, merchant_id, for_update=True)
    _require_status(merchant, allowed)
    before = _audit_snapshot(merchant)

    merchant.status = target
    if action == "approve":
        merchant.rejection_reason = None
        await repository.verify_pending_documents(session, merchant.id)
    elif action == "reject":
        if reject is None:  # the router always passes it
            raise ValueError("reject needs a reason")
        merchant.rejection_reason = reject.reason
    merchant = await repository.save(session, merchant)

    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.{action}",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=merchant.id,
        before=before,
        after=_audit_snapshot(merchant),
    )
    return await _merchant_admin_out(session, storage, merchant)


async def set_commission(
    session: AsyncSession,
    storage: Storage,
    actor: AdminActor,
    merchant_id: uuid.UUID,
    data: CommissionIn,
) -> MerchantAdminOut:
    """Set (or, with null, clear) the merchant's own commission rate. Audited.

    Checkout copies the rate into each order, so orders already placed keep
    the rate they were placed with.
    """
    merchant = await _get(session, merchant_id, for_update=True)
    before = {"commission_rate_bps": merchant.commission_rate_bps}
    merchant.commission_rate_bps = data.commission_rate_bps
    merchant = await repository.save(session, merchant)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.set_commission",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=merchant.id,
        before=before,
        after={"commission_rate_bps": merchant.commission_rate_bps},
    )
    return await _merchant_admin_out(session, storage, merchant)


# ---------------------------------------------------------------------------
# Staff: which merchant, and the store switch


async def resolve_staff_merchant(
    session: AsyncSession, user: User, merchant_id: uuid.UUID | None, *, for_update: bool = False
) -> Merchant:
    """The merchant ``user`` works for: ``merchant_id``, or their only one when it is omitted.

    404 ``MERCHANT_NOT_FOUND`` for a merchant they are not on the staff of (or
    none at all); 422 ``MERCHANT_ID_REQUIRED`` when they work for several and
    sent no ``merchant_id``.
    """
    if merchant_id is None:
        member_of = await repository.merchant_ids_for_member(session, user.id)
        if not member_of:
            raise MerchantNotFound()
        if len(member_of) > 1:
            raise MerchantIdRequired(details={"merchant_ids": [str(m) for m in member_of]})
        merchant_id = member_of[0]
    merchant = await repository.get_for_member(session, user.id, merchant_id, for_update=for_update)
    if merchant is None:
        raise MerchantNotFound()
    return merchant


async def get_my_merchant(
    session: AsyncSession, storage: Storage, user: User, merchant_id: uuid.UUID | None
) -> MerchantOwnerMeOut | MerchantStaffMeOut:
    """The merchant the caller works for: all of it for its owner, the store info for staff."""
    merchant = await resolve_staff_merchant(session, user, merchant_id)
    if merchant.owner_user_id == user.id:
        out = await _merchant_out(session, storage, merchant)
        return MerchantOwnerMeOut(**out.model_dump())
    fields = _base_fields(storage, merchant, await repository.list_hours(session, merchant.id))
    return MerchantStaffMeOut.model_validate(
        {name: fields[name] for name in MerchantStaffMeOut.model_fields if name in fields}
    )


async def set_store_open(
    session: AsyncSession, user: User, merchant_id: uuid.UUID | None, *, is_open: bool
) -> StoreStatusOut:
    """Switch the store on or off. Opening needs ``approved`` (409 ``INVALID_MERCHANT_STATUS``)."""
    merchant = await resolve_staff_merchant(session, user, merchant_id, for_update=True)
    if is_open:
        _require_status(merchant, frozenset({MerchantStatus.APPROVED}))
    merchant.is_open = is_open
    merchant = await repository.save(session, merchant)
    return StoreStatusOut(
        merchant_id=merchant.id, is_open=merchant.is_open, updated_at=merchant.updated_at
    )


# ---------------------------------------------------------------------------
# Staff accounts (owner)


def _staff_out(staff: MerchantStaff, user: User) -> StaffOut:
    return StaffOut(
        id=staff.id,
        user_id=user.id,
        role=staff.role,
        phone=user.phone,
        full_name=user.full_name,
        has_signed_in=user.last_login_at is not None,
        created_at=staff.created_at,
    )


async def list_staff(session: AsyncSession, user: User, merchant_id: uuid.UUID) -> StaffListOut:
    merchant = await _get_owned(session, user, merchant_id)
    rows = await repository.list_staff(session, merchant.id)
    return StaffListOut(items=[_staff_out(staff, member) for staff, member in rows])


async def invite_staff(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, data: StaffInviteIn
) -> StaffOut:
    """Add the person with this phone, creating a ``merchant_staff`` user if the phone is new.

    The merchant row is locked, so two invitations at once cannot pass the limit.
    """
    phone = normalize_phone(data.phone)
    merchant = await _get_owned(session, user, merchant_id, for_update=True)
    if await repository.count_staff(session, merchant.id) >= MAX_STAFF:
        raise StaffLimitReached(details={"limit": MAX_STAFF})
    member, _ = await users_repository.get_or_create_by_phone(
        session, phone, UserRole.MERCHANT_STAFF
    )
    if member.role is not UserRole.MERCHANT_STAFF:
        raise PhoneNotInvitable()
    if await repository.get_for_member(session, member.id, merchant.id) is not None:
        raise StaffAlreadyAdded()
    staff = MerchantStaff(merchant_id=merchant.id, user_id=member.id, role=MerchantStaffRole.STAFF)
    await repository.add_staff(session, staff)
    return _staff_out(staff, member)


async def remove_staff(
    session: AsyncSession, user: User, merchant_id: uuid.UUID, staff_id: uuid.UUID
) -> None:
    """Take a staff member off this merchant. Their account stays (they may work elsewhere)."""
    merchant = await _get_owned(session, user, merchant_id, for_update=True)
    staff = await repository.get_staff(session, merchant.id, staff_id)
    if staff is None:
        raise StaffNotFound()
    if staff.role is MerchantStaffRole.OWNER:
        raise CannotRemoveOwner()
    await repository.remove_staff(session, staff)


# ---------------------------------------------------------------------------
# Merchant categories switched on or off

CATEGORY_AUDIT_ENTITY_TYPE = "merchant_category"
# Audit rows need a UUID: a fixed one per category, so its history is one entity.
CATEGORY_AUDIT_IDS = {
    category: uuid.uuid5(uuid.NAMESPACE_URL, f"adamago:merchant_category:{category.value}")
    for category in MerchantCategory
}


async def active_categories(session: AsyncSession) -> MerchantCategoriesOut:
    disabled = await repository.disabled_categories(session)
    return MerchantCategoriesOut(categories=[c for c in MerchantCategory if c not in disabled])


async def category_states(session: AsyncSession) -> list[MerchantCategoryStateOut]:
    settings = await repository.category_settings(session)
    counts = await repository.merchant_counts_by_category(session)
    return [
        MerchantCategoryStateOut(
            category=category,
            is_active=settings[category].is_active if category in settings else True,
            merchant_count=counts.get(category, 0),
            updated_at=settings[category].updated_at if category in settings else None,
        )
        for category in MerchantCategory
    ]


async def set_category_active(
    session: AsyncSession,
    actor: AdminActor,
    category: MerchantCategory,
    data: MerchantCategoryStateIn,
) -> MerchantCategoryStateOut:
    """Switch a category on or off. Audited when it changes."""
    before = category not in await repository.disabled_categories(session)
    row = await repository.put_category_setting(session, category, is_active=data.is_active)
    if before != row.is_active:
        await record_admin_action(
            session,
            actor,
            action="merchant_category.activate"
            if row.is_active
            else "merchant_category.deactivate",
            entity_type=CATEGORY_AUDIT_ENTITY_TYPE,
            entity_id=CATEGORY_AUDIT_IDS[category],
            before={"category": category.value, "is_active": before},
            after={"category": category.value, "is_active": row.is_active},
        )
    counts = await repository.merchant_counts_by_category(session)
    return MerchantCategoryStateOut(
        category=category,
        is_active=row.is_active,
        merchant_count=counts.get(category, 0),
        updated_at=row.updated_at,
    )
