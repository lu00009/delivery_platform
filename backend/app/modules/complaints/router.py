import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.admins.dependencies import ComplaintsManage
from app.modules.auth.dependencies import require_roles
from app.modules.browse.router import NowDep
from app.modules.complaints import service
from app.modules.complaints.models import ComplaintCategory, ComplaintStatus
from app.modules.complaints.schemas import (
    ComplaintAssignIn,
    ComplaintCreateIn,
    ComplaintDetailOut,
    ComplaintLinkOrderIn,
    ComplaintNoteIn,
    ComplaintOut,
    ComplaintStatusIn,
)
from app.modules.users.models import User

router = APIRouter(prefix="/complaints", tags=["complaints"])
admin_router = APIRouter(prefix="/admin/complaints", tags=["admin: complaints"])

# Customers, merchant owners and staff, couriers; admins get 403 FORBIDDEN.
Filer = Annotated[User, Depends(require_roles(*service.FILER_USER_ROLES))]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.post(
    "",
    response_model=ComplaintDetailOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 404, 422),
)
async def create_complaint(
    body: ComplaintCreateIn, user: Filer, session: SessionDep
) -> ComplaintDetailOut:
    """File a complaint, optionally about an order the caller is party to.

    404 ``ORDER_NOT_FOUND`` for a missing order or one the caller has no part in.
    """
    return await service.create_complaint(session, user, body)


@router.get("", response_model=Page[ComplaintOut], responses=_errors(401, 403, 422))
async def list_my_complaints(
    user: Filer, session: SessionDep, page: PageParamsDep
) -> Page[ComplaintOut]:
    """The caller's complaints, newest first."""
    return await service.list_my_complaints(session, user, page)


@router.get(
    "/{complaint_id}", response_model=ComplaintDetailOut, responses=_errors(401, 403, 404, 422)
)
async def get_my_complaint(
    complaint_id: uuid.UUID, user: Filer, session: SessionDep
) -> ComplaintDetailOut:
    """One of the caller's complaints with its history. 404 ``COMPLAINT_NOT_FOUND``."""
    return await service.get_my_complaint(session, user, complaint_id)


# ---------------------------------------------------------------------------
# Admin


@admin_router.get("", response_model=Page[ComplaintOut], responses=_errors(401, 403, 422))
async def list_complaints(
    _: ComplaintsManage,
    session: SessionDep,
    page: PageParamsDep,
    status: ComplaintStatus | None = None,
    assigned_admin_id: uuid.UUID | None = None,
    category: ComplaintCategory | None = None,
    order_id: uuid.UUID | None = None,
    unassigned: Annotated[bool, Query(description="Only complaints nobody has taken.")] = False,
) -> Page[ComplaintOut]:
    """All complaints, newest first."""
    return await service.list_complaints(
        session,
        status=status,
        assigned_admin_id=assigned_admin_id,
        page=page,
        category=category,
        order_id=order_id,
        unassigned=unassigned,
    )


@admin_router.get(
    "/{complaint_id}", response_model=ComplaintDetailOut, responses=_errors(401, 403, 404, 422)
)
async def get_complaint(
    complaint_id: uuid.UUID, _: ComplaintsManage, session: SessionDep
) -> ComplaintDetailOut:
    return await service.get_complaint(session, complaint_id)


@admin_router.post(
    "/{complaint_id}/assign",
    response_model=ComplaintDetailOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def assign_complaint(
    complaint_id: uuid.UUID, body: ComplaintAssignIn, actor: ComplaintsManage, session: SessionDep
) -> ComplaintDetailOut:
    """Assign to ``admin_id`` (default: the caller). Audited.

    422 ``ASSIGNEE_NOT_ADMIN``; 409 ``COMPLAINT_CLOSED``.
    """
    return await service.assign(session, actor, complaint_id, body)


@admin_router.post(
    "/{complaint_id}/status",
    response_model=ComplaintDetailOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def change_complaint_status(
    complaint_id: uuid.UUID,
    body: ComplaintStatusIn,
    actor: ComplaintsManage,
    session: SessionDep,
    now: NowDep,
) -> ComplaintDetailOut:
    """``open`` -> ``in_progress`` | ``resolved`` | ``rejected``; ``in_progress`` -> the last two.

    Closing needs ``resolution_note`` (422 ``RESOLUTION_NOTE_REQUIRED``). 409
    ``INVALID_COMPLAINT_TRANSITION`` with ``details.allowed_next_statuses``.
    An unassigned complaint is assigned to the caller. Audited.
    """
    return await service.change_status(session, actor, complaint_id, body, now)


@admin_router.post(
    "/{complaint_id}/notes",
    response_model=ComplaintDetailOut,
    responses=_errors(401, 403, 404, 422),
)
async def add_complaint_note(
    complaint_id: uuid.UUID, body: ComplaintNoteIn, actor: ComplaintsManage, session: SessionDep
) -> ComplaintDetailOut:
    """Add an internal note (``note_added`` event), also on a closed complaint. Audited.

    Whoever filed the complaint never sees notes.
    """
    return await service.add_note(session, actor, complaint_id, body)


@admin_router.post(
    "/{complaint_id}/order",
    response_model=ComplaintDetailOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def link_complaint_order(
    complaint_id: uuid.UUID,
    body: ComplaintLinkOrderIn,
    actor: ComplaintsManage,
    session: SessionDep,
) -> ComplaintDetailOut:
    """Link the complaint to ``order_id``, or unlink it with null. Audited.

    404 ``ORDER_NOT_FOUND``; 409 ``COMPLAINT_CLOSED`` once it is resolved or rejected.
    """
    return await service.link_order(session, actor, complaint_id, body)
