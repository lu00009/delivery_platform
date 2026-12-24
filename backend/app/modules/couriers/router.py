import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.core.storage import StorageDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import CouriersApprove, CouriersView
from app.modules.auth.dependencies import require_roles
from app.modules.auth.errors import PhoneRequired
from app.modules.couriers import service
from app.modules.couriers.models import CourierStatus, VehicleType
from app.modules.couriers.repository import CourierSort
from app.modules.couriers.schemas import (
    CourierAdminOut,
    CourierCreateIn,
    CourierOut,
    CourierSummaryOut,
    CourierUpdateIn,
    DocumentIn,
    DocumentOut,
    RejectIn,
)
from app.modules.dispatch.router import GeoDep
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/couriers", tags=["couriers"])
admin_router = APIRouter(prefix="/admin/couriers", tags=["admin: couriers"])

# Only users with the courier role register as couriers; others get 403 FORBIDDEN.
CourierUser = Annotated[User, Depends(require_roles(UserRole.COURIER))]


async def _phone_verified_courier(user: CourierUser) -> User:
    if not user.phone_verified:
        raise PhoneRequired()
    return user


PhoneVerifiedCourier = Annotated[User, Depends(_phone_verified_courier)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


# ---------------------------------------------------------------------------
# Courier


@router.get("/me", response_model=CourierOut, responses=_errors(401, 403, 404))
async def get_my_courier(user: CourierUser, session: SessionDep) -> CourierOut:
    """The caller's courier profile. 404 ``COURIER_NOT_FOUND`` before ``POST /couriers/me``."""
    return await service.get_my_courier(session, user)


@router.post(
    "/me",
    response_model=CourierOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 409, 422),
)
async def create_my_courier(
    body: CourierCreateIn, user: CourierUser, session: SessionDep
) -> CourierOut:
    """Create the caller's courier profile in ``draft``.

    409 ``COURIER_ALREADY_EXISTS`` if there is one already; 422
    ``PLATE_NUMBER_NOT_ALLOWED`` or ``INSURANCE_NOT_ALLOWED`` for a plate or
    insurance on a bicycle or on foot.
    """
    return await service.create_courier(session, user, body)


@router.patch("/me", response_model=CourierOut, responses=_errors(401, 403, 404, 409, 422))
async def update_my_courier(
    body: CourierUpdateIn, user: CourierUser, session: SessionDep
) -> CourierOut:
    """Change the profile; only the fields sent change. Only while ``draft`` or ``rejected``.

    409 ``INVALID_COURIER_STATUS`` otherwise. Changing to a bicycle or on foot
    clears the plate number and the insurance.
    """
    return await service.update_courier(session, user, body)


@router.post(
    "/me/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 409, 422),
)
async def add_my_document(body: DocumentIn, user: CourierUser, session: SessionDep) -> DocumentOut:
    """Attach a confirmed ``courier_doc`` upload. Only while ``draft`` or ``rejected``."""
    return await service.add_document(session, user, body)


@router.post("/me/submit", response_model=CourierOut, responses=_errors(401, 403, 404, 409, 422))
async def submit_my_courier(user: PhoneVerifiedCourier, session: SessionDep) -> CourierOut:
    """Send the profile for review (``draft`` or ``rejected`` -> ``submitted``).

    403 ``PHONE_REQUIRED`` until the courier verifies a phone; 422
    ``COURIER_INCOMPLETE`` (``details.missing``) without a national ID number,
    or, for a motorbike, bajaj or car, a plate number and the insurance policy
    number and expiry date; 422 ``INSURANCE_EXPIRED`` once the expiry date has
    passed (Africa/Addis_Ababa); 422 ``COURIER_DOCUMENTS_REQUIRED``
    (``details.missing``) without ``id_card`` and ``photo``, plus
    ``vehicle_photo`` for a bicycle, motorbike, bajaj or car, plus
    ``driving_license``, ``vehicle_registration`` (the libre) and ``insurance``
    for a motorbike, bajaj or car; 409 ``INVALID_COURIER_STATUS`` if already submitted.
    """
    return await service.submit_courier(session, user)


# ---------------------------------------------------------------------------
# Admin


@admin_router.get("", response_model=Page[CourierSummaryOut], responses=_errors(401, 403, 422))
async def list_couriers(
    _: CouriersView,
    session: SessionDep,
    page: PageParamsDep,
    status: CourierStatus | None = None,
    vehicle_type: VehicleType | None = None,
    is_online: bool | None = None,
    q: Annotated[
        str | None,
        Query(min_length=1, max_length=100, description="Part of the name, plate or phone."),
    ] = None,
    sort: CourierSort = CourierSort.UPDATED_AT,
) -> Page[CourierSummaryOut]:
    """Couriers, least recently updated first by default, so the longest-waiting
    submissions lead (``?status=submitted`` is the review queue)."""
    return await service.list_couriers(
        session,
        status=status,
        vehicle_type=vehicle_type,
        is_online=is_online,
        q=q,
        sort=sort,
        page=page,
    )


@admin_router.get(
    "/{courier_id}", response_model=CourierAdminOut, responses=_errors(401, 403, 404, 422)
)
async def get_courier(
    courier_id: uuid.UUID, _: CouriersView, session: SessionDep, storage: StorageDep
) -> CourierAdminOut:
    """One courier, with presigned document URLs valid for 5 minutes."""
    return await service.get_courier_for_admin(session, storage, courier_id)


@admin_router.post(
    "/{courier_id}/approve",
    response_model=CourierAdminOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def approve_courier(
    courier_id: uuid.UUID, actor: CouriersApprove, session: SessionDep, storage: StorageDep
) -> CourierAdminOut:
    """``submitted`` -> ``approved``; pending documents become ``verified``. Audited."""
    return await service.change_status(session, storage, actor, courier_id, "approve")


@admin_router.post(
    "/{courier_id}/reject",
    response_model=CourierAdminOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def reject_courier(
    courier_id: uuid.UUID,
    body: RejectIn,
    actor: CouriersApprove,
    session: SessionDep,
    storage: StorageDep,
) -> CourierAdminOut:
    """``submitted`` -> ``rejected`` with a reason the courier sees. Audited."""
    return await service.change_status(session, storage, actor, courier_id, "reject", reject=body)


@admin_router.post(
    "/{courier_id}/suspend",
    response_model=CourierAdminOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def suspend_courier(
    courier_id: uuid.UUID,
    actor: CouriersApprove,
    session: SessionDep,
    storage: StorageDep,
    geo: GeoDep,
) -> CourierAdminOut:
    """``approved`` -> ``suspended``; the courier is forced offline and leaves the
    online-couriers GEO set at once. Audited."""
    return await service.change_status(session, storage, actor, courier_id, "suspend", geo=geo)


@admin_router.post(
    "/{courier_id}/reactivate",
    response_model=CourierAdminOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def reactivate_courier(
    courier_id: uuid.UUID, actor: CouriersApprove, session: SessionDep, storage: StorageDep
) -> CourierAdminOut:
    """``suspended`` -> ``approved``. The courier stays offline until they go online. Audited."""
    return await service.change_status(session, storage, actor, courier_id, "reactivate")
