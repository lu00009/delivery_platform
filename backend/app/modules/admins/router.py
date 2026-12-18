import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Query, status

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.admins import service
from app.modules.admins.dependencies import AdminsManage
from app.modules.admins.repository import AdminSort
from app.modules.admins.schemas import (
    AdminCreateIn,
    AdminMeOut,
    AdminRoleAssignIn,
    AdminRoleOut,
    AdminUserOut,
)
from app.modules.audit.dependencies import AdminActorDep
from app.modules.browse.router import NowDep
from app.modules.users.models import UserStatus

router = APIRouter(prefix="/admin", tags=["admin: admins"])


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("/me", response_model=AdminMeOut, responses=_errors(401, 403))
async def get_admin_me(actor: AdminActorDep) -> AdminMeOut:
    """The signed-in admin's role and permissions. Any admin may call it, whatever their role."""
    return service.me_out(actor)


@router.get("/roles", response_model=list[AdminRoleOut], responses=_errors(401, 403))
async def list_roles(_: AdminsManage, session: SessionDep) -> list[AdminRoleOut]:
    """Every admin role with its permissions, by name."""
    return await service.list_roles(session)


@router.get("/admins", response_model=Page[AdminUserOut], responses=_errors(401, 403, 422))
async def list_admins(
    _: AdminsManage,
    session: SessionDep,
    page: PageParamsDep,
    q: Annotated[
        str | None, Query(min_length=1, max_length=100, description="Part of the name or email.")
    ] = None,
    status: UserStatus | None = None,
    role_id: uuid.UUID | None = None,
    sort: AdminSort = AdminSort.CREATED_AT_DESC,
) -> Page[AdminUserOut]:
    """Admin accounts. ``status=suspended`` lists the deactivated ones."""
    return await service.list_admins(
        session, q=q, status=status, role_id=role_id, sort=sort, page=page
    )


@router.post(
    "/admins",
    response_model=AdminUserOut,
    status_code=status.HTTP_201_CREATED,
    responses=_errors(401, 403, 409, 422),
)
async def create_admin(
    body: AdminCreateIn, actor: AdminsManage, session: SessionDep
) -> AdminUserOut:
    """Create an admin with an initial password and a role. Audited.

    409 ``EMAIL_TAKEN`` / ``PHONE_TAKEN``; 422 ``INVALID_PHONE``,
    ``ADMIN_ROLE_NOT_FOUND``.
    """
    return await service.create_admin(session, actor, body)


@router.get(
    "/admins/{admin_id}", response_model=AdminUserOut, responses=_errors(401, 403, 404, 422)
)
async def get_admin(admin_id: uuid.UUID, _: AdminsManage, session: SessionDep) -> AdminUserOut:
    """One admin. 404 ``ADMIN_NOT_FOUND`` (also for a user who is not an admin)."""
    return await service.get_admin(session, admin_id)


@router.put(
    "/admins/{admin_id}/role",
    response_model=AdminUserOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def assign_role(
    admin_id: uuid.UUID, body: AdminRoleAssignIn, actor: AdminsManage, session: SessionDep
) -> AdminUserOut:
    """Give the admin another role. Audited.

    409 ``SELF_CHANGE_NOT_ALLOWED`` for your own account; 409
    ``LAST_SUPER_ADMIN`` when it would leave no active super admin; 422
    ``ADMIN_ROLE_NOT_FOUND``.
    """
    return await service.assign_role(session, actor, admin_id, body.role_id)


@router.post(
    "/admins/{admin_id}/deactivate",
    response_model=AdminUserOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def deactivate_admin(
    admin_id: uuid.UUID, actor: AdminsManage, session: SessionDep, now: NowDep
) -> AdminUserOut:
    """``active`` -> ``suspended``: the admin is signed out everywhere and cannot sign in. Audited.

    409 ``INVALID_ADMIN_STATUS``, ``SELF_CHANGE_NOT_ALLOWED``, ``LAST_SUPER_ADMIN``.
    """
    return await service.set_active(session, actor, admin_id, active=False, now=now)


@router.post(
    "/admins/{admin_id}/reactivate",
    response_model=AdminUserOut,
    responses=_errors(401, 403, 404, 409, 422),
)
async def reactivate_admin(
    admin_id: uuid.UUID, actor: AdminsManage, session: SessionDep, now: NowDep
) -> AdminUserOut:
    """``suspended`` -> ``active``. Audited. 409 ``INVALID_ADMIN_STATUS``."""
    return await service.set_active(session, actor, admin_id, active=True, now=now)
