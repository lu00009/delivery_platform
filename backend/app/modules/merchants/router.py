import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import MerchantsApprove, MerchantsView, SettingsEdit
from app.modules.auth.dependencies import require_roles
from app.modules.auth.errors import PhoneRequired
from app.modules.merchants import service
from app.modules.merchants.models import MerchantCategory, MerchantStatus
from app.modules.merchants.repository import MerchantSort
from app.modules.merchants.schemas import (
    CommissionIn,
    DocumentIn,
    DocumentOut,
    MerchantAdminOut,
    MerchantCategoriesOut,
    MerchantCategoryStateIn,
    MerchantCategoryStateOut,
    MerchantCreateIn,
    MerchantMeOut,
    MerchantOut,
    MerchantSummaryOut,
    MerchantUpdateIn,
    RejectIn,
    StaffInviteIn,
    StaffListOut,
    StaffOut,
    StoreStatusOut,
)
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/merchants", tags=["merchants"])
admin_router = APIRouter(prefix="/admin/merchants", tags=["admin: merchants"])
admin_category_router = APIRouter(prefix="/admin/merchant-categories", tags=["admin: categories"])
public_category_router = APIRouter(prefix="/merchant-categories", tags=["browse"])
store_router = APIRouter(prefix="/merchant/store", tags=["merchant store"])

# Only merchant owners register merchants; other roles get 403 FORBIDDEN.
Owner = Annotated[User, Depends(require_roles(UserRole.MERCHANT_OWNER))]


async def _phone_verified_owner(user: Owner) -> User:
    if not user.phone_verified:
        raise PhoneRequired()
    return user


PhoneVerifiedOwner = Annotated[User, Depends(_phone_verified_owner)]

# Merchant owners and staff; other roles get 403 FORBIDDEN.
MerchantMember = Annotated[
    User, Depends(require_roles(UserRole.MERCHANT_OWNER, UserRole.MERCHANT_STAFF))
]
MerchantIdQuery = Annotated[
    uuid.UUID | None,
    Query(description="Which merchant; may be omitted by someone who works for only one."),
]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


# ---------------------------------------------------------------------------
# Owner or staff


@router.get("/me", response_model=MerchantMeOut, responses=_errors(401, 403, 404, 422))
async def get_my_merchant(
    user: MerchantMember,
    session: SessionDep,
    storage: StorageDep,
    merchant_id: MerchantIdQuery = None,
) -> MerchantMeOut:
    """The merchant the caller works for.

    The owner (``view: owner``) gets everything: status, rejection reason,
    documents and hours. Staff (``view: staff``) get the store information
    only. 404 ``MERCHANT_NOT_FOUND`` for a merchant the caller does not work
    for (or none); 422 ``MERCHANT_ID_REQUIRED`` when they work for several
    and sent no ``merchant_id``.
    """
    return await service.get_my_merchant(session, storage, user, merchant_id)


# ---------------------------------------------------------------------------
# Owner


@router.post(
    "",
    response_model=MerchantOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def create_merchant(
    body: MerchantCreateIn, user: Owner, session: SessionDep, storage: StorageDep
) -> MerchantOut:
    """Create a merchant in ``draft``; the caller becomes its owner.

    422 ``MERCHANT_CATEGORY_DISABLED`` for a category an admin switched off.
    """
    return await service.create_merchant(session, storage, user, body)


@router.patch(
    "/{merchant_id}", response_model=MerchantOut, responses=_errors(401, 403, 404, 409, 422)
)
async def update_merchant(
    merchant_id: uuid.UUID,
    body: MerchantUpdateIn,
    user: Owner,
    session: SessionDep,
    storage: StorageDep,
) -> MerchantOut:
    """Change the merchant; only the fields sent change. ``hours`` replaces the whole week.

    409 ``INVALID_MERCHANT_STATUS`` while ``submitted``; 409 ``CATEGORY_LOCKED``
    for a category change after approval; 422 ``MERCHANT_CATEGORY_DISABLED``
    for a change to a category an admin switched off.
    """
    return await service.update_merchant(session, storage, user, merchant_id, body)


@router.post(
    "/{merchant_id}/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def add_document(
    merchant_id: uuid.UUID, body: DocumentIn, user: Owner, session: SessionDep
) -> DocumentOut:
    """Attach a confirmed ``merchant_doc`` upload. Only while ``draft`` or ``rejected``."""
    return await service.add_document(session, user, merchant_id, body)


@router.post(
    "/{merchant_id}/submit", response_model=MerchantOut, responses=_errors(401, 403, 404, 409, 422)
)
async def submit_merchant(
    merchant_id: uuid.UUID, user: PhoneVerifiedOwner, session: SessionDep, storage: StorageDep
) -> MerchantOut:
    """Send the merchant for review (``draft`` or ``rejected`` -> ``submitted``).

    403 ``PHONE_REQUIRED`` until the owner verifies a phone; 422
    ``MERCHANT_INCOMPLETE`` without phone, location, address or payout account
    (``details.missing``); 422 ``LICENSE_DOCUMENT_REQUIRED`` without a licence
    (a pharmacy needs a ``pharmacy_license``); 422 ``MERCHANT_CATEGORY_DISABLED``
    while its category is switched off; 409 ``INVALID_MERCHANT_STATUS`` if
    already submitted.
    """
    return await service.submit_merchant(session, storage, user, merchant_id)


@router.get(
    "/{merchant_id}/staff", response_model=StaffListOut, responses=_errors(401, 403, 404, 422)
)
async def list_staff(merchant_id: uuid.UUID, user: Owner, session: SessionDep) -> StaffListOut:
    """Everyone who works for the merchant: the owner first, then staff."""
    return await service.list_staff(session, user, merchant_id)


@router.post(
    "/{merchant_id}/staff",
    response_model=StaffOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def invite_staff(
    merchant_id: uuid.UUID, body: StaffInviteIn, user: Owner, session: SessionDep
) -> StaffOut:
    """Add a staff member by phone; they then sign in with it (phone code).

    Staff handle orders, the menu and the open/closed switch, not the
    merchant's settings, staff or earnings. 422 ``INVALID_PHONE``; 409
    ``PHONE_NOT_INVITABLE`` for a phone of a customer, courier, owner or admin
    account; 409 ``STAFF_ALREADY_ADDED``; 409 ``STAFF_LIMIT_REACHED`` at 20 staff.
    """
    return await service.invite_staff(session, user, merchant_id, body)


@router.delete(
    "/{merchant_id}/staff/{staff_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_errors(401, 403, 404, 409, 422),
)
async def remove_staff(
    merchant_id: uuid.UUID, staff_id: uuid.UUID, user: Owner, session: SessionDep
) -> None:
    """Take a staff member off the merchant.

    409 ``CANNOT_REMOVE_OWNER``; 404 ``STAFF_NOT_FOUND``.
    """
    await service.remove_staff(session, user, merchant_id, staff_id)


# ---------------------------------------------------------------------------
# Admin


@admin_router.get("", response_model=Page[MerchantSummaryOut], responses=_errors(401, 403, 422))
async def list_merchants(
    _: MerchantsView,
    session: SessionDep,
    page: PageParamsDep,
    status: MerchantStatus | None = None,
    category: MerchantCategory | None = None,
    q: Annotated[
        str | None, Query(min_length=1, max_length=100, description="Part of the name or phone.")
    ] = None,
    sort: MerchantSort = MerchantSort.UPDATED_AT,
) -> Page[MerchantSummaryOut]:
    """Merchants, least recently updated first by default, so the longest-waiting
    submissions lead (``?status=submitted`` is the review queue)."""
    return await service.list_merchants(
        session, status=status, category=category, q=q, sort=sort, page=page
    )


@admin_router.get(
    "/{merchant_id}", response_model=MerchantAdminOut, responses=_errors(401, 403, 404, 422)
)
async def get_merchant(
    merchant_id: uuid.UUID, _: MerchantsView, session: SessionDep, storage: StorageDep
) -> MerchantAdminOut:
    """One merchant, with presigned document URLs valid for 5 minutes."""
    return await service.get_merchant_for_admin(session, storage, merchant_id)


@admin_router.post(
    "/{merchant_id}/approve",
    response_model=MerchantAdminOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def approve_merchant(
    merchant_id: uuid.UUID, actor: MerchantsApprove, session: SessionDep, storage: StorageDep
) -> MerchantAdminOut:
    """``submitted`` -> ``approved``; pending documents become ``verified``. Audited."""
    return await service.change_status(session, storage, actor, merchant_id, "approve")


@admin_router.post(
    "/{merchant_id}/reject",
    response_model=MerchantAdminOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def reject_merchant(
    merchant_id: uuid.UUID,
    body: RejectIn,
    actor: MerchantsApprove,
    session: SessionDep,
    storage: StorageDep,
) -> MerchantAdminOut:
    """``submitted`` -> ``rejected`` with a reason the owner sees. Audited."""
    return await service.change_status(session, storage, actor, merchant_id, "reject", reject=body)


@admin_router.post(
    "/{merchant_id}/suspend",
    response_model=MerchantAdminOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def suspend_merchant(
    merchant_id: uuid.UUID, actor: MerchantsApprove, session: SessionDep, storage: StorageDep
) -> MerchantAdminOut:
    """``approved`` -> ``suspended``. Audited."""
    return await service.change_status(session, storage, actor, merchant_id, "suspend")


@admin_router.post(
    "/{merchant_id}/reactivate",
    response_model=MerchantAdminOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def reactivate_merchant(
    merchant_id: uuid.UUID, actor: MerchantsApprove, session: SessionDep, storage: StorageDep
) -> MerchantAdminOut:
    """``suspended`` -> ``approved``. Audited."""
    return await service.change_status(session, storage, actor, merchant_id, "reactivate")


@admin_router.put(
    "/{merchant_id}/commission",
    response_model=MerchantAdminOut,
    responses=_errors(401, 403, 404, 422),
)
async def set_merchant_commission(
    merchant_id: uuid.UUID,
    body: CommissionIn,
    actor: SettingsEdit,
    session: SessionDep,
    storage: StorageDep,
) -> MerchantAdminOut:
    """This merchant's own commission rate, or null for the platform default. Audited.

    Needs ``settings.edit``, like the platform rate. Orders already placed keep
    the rate they were placed with.
    """
    return await service.set_commission(session, storage, actor, merchant_id, body)


# ---------------------------------------------------------------------------
# Store switch (owner or staff)


@store_router.post(
    "/open", response_model=StoreStatusOut, responses=_errors(401, 403, 404, 409, 422)
)
async def open_store(
    user: MerchantMember, session: SessionDep, merchant_id: MerchantIdQuery = None
) -> StoreStatusOut:
    """Take new orders again. 409 ``INVALID_MERCHANT_STATUS`` unless approved.

    Customers can order only within the opening hours as well. 404
    ``MERCHANT_NOT_FOUND`` for a merchant the caller does not work for; 422
    ``MERCHANT_ID_REQUIRED`` when they work for several and sent none.
    """
    return await service.set_store_open(session, user, merchant_id, is_open=True)


@store_router.post("/close", response_model=StoreStatusOut, responses=_errors(401, 403, 404, 422))
async def close_store(
    user: MerchantMember, session: SessionDep, merchant_id: MerchantIdQuery = None
) -> StoreStatusOut:
    """Pause new orders: checkout refuses the merchant. Orders already placed carry on."""
    return await service.set_store_open(session, user, merchant_id, is_open=False)


# ---------------------------------------------------------------------------
# Merchant categories switched on or off


@public_category_router.get("", response_model=MerchantCategoriesOut)
async def list_active_merchant_categories(session: SessionDep) -> MerchantCategoriesOut:
    """The merchant categories AdamaGo offers now. No authentication.

    Customer apps show only these; store registration offers only these.
    """
    return await service.active_categories(session)


@admin_category_router.get(
    "", response_model=list[MerchantCategoryStateOut], responses=_errors(401, 403)
)
async def admin_list_merchant_categories(
    _: SettingsEdit, session: SessionDep
) -> list[MerchantCategoryStateOut]:
    """Every merchant category, on or off, with its number of merchants."""
    return await service.category_states(session)


@admin_category_router.patch(
    "/{category}", response_model=MerchantCategoryStateOut, responses=_errors(401, 403, 422)
)
async def admin_set_merchant_category(
    category: MerchantCategory,
    body: MerchantCategoryStateIn,
    actor: SettingsEdit,
    session: SessionDep,
) -> MerchantCategoryStateOut:
    """Switch a category on or off. Audited.

    Off hides its merchants from customers (browse, search, cart and checkout
    refuse them) and refuses new stores in it (422
    ``MERCHANT_CATEGORY_DISABLED`` on create, category change and submit).
    Nothing is deleted: switching it back on restores everything.
    """
    return await service.set_category_active(session, actor, category, body)
