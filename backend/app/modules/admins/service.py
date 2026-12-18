"""Admin accounts: roles, creation, role changes, deactivation.

Every change is audited (entity ``admin``) and locks the target row. Two
rules keep the platform manageable:

- an admin cannot change their own role or deactivate themselves
  (409 ``SELF_CHANGE_NOT_ALLOWED``);
- at least one active ``super_admin`` remains (409 ``LAST_SUPER_ADMIN``):
  the active super admins are locked before one is demoted or deactivated,
  so two such changes at once cannot both pass.

Deactivating sets the user ``suspended`` and revokes every refresh token;
access tokens already issued stop working on the next call, because every
authenticated call reloads the user.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.modules.admins import repository
from app.modules.admins.errors import (
    AdminNotFound,
    AdminRoleNotFound,
    InvalidAdminStatus,
    LastSuperAdmin,
    SelfChangeNotAllowed,
)
from app.modules.admins.models import AdminRole
from app.modules.admins.permissions import SUPER_ADMIN, parse_permissions
from app.modules.admins.repository import AdminSort
from app.modules.admins.schemas import (
    AdminCreateIn,
    AdminMeOut,
    AdminRoleOut,
    AdminRoleRef,
    AdminUserOut,
)
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.auth import repository as auth_repository
from app.modules.auth import service as auth_service
from app.modules.users.models import User, UserStatus

AUDIT_ENTITY_TYPE = "admin"


def me_out(actor: AdminActor) -> AdminMeOut:
    user = actor.user
    return AdminMeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=(
            AdminRoleRef(id=user.admin_role_id, name=actor.role_name)
            if user.admin_role_id is not None and actor.role_name is not None
            else None
        ),
        permissions=sorted(actor.permissions),
    )


async def list_roles(session: AsyncSession) -> list[AdminRoleOut]:
    counts = await repository.count_admins_by_role(session)
    return [
        AdminRoleOut(
            id=role.id,
            name=role.name,
            description=role.description,
            permissions=sorted(parse_permissions(role.permissions)),
            is_system=role.is_system,
            admin_count=counts.get(role.id, 0),
        )
        for role in await repository.list_roles(session)
    ]


async def _roles_by_id(session: AsyncSession) -> dict[uuid.UUID, AdminRole]:
    return {role.id: role for role in await repository.list_roles(session)}


def _admin_out(user: User, roles: dict[uuid.UUID, AdminRole]) -> AdminUserOut:
    role = roles.get(user.admin_role_id) if user.admin_role_id is not None else None
    return AdminUserOut(
        id=user.id,
        email=user.email,
        phone=user.phone,
        full_name=user.full_name,
        status=user.status,
        role=AdminRoleRef(id=role.id, name=role.name) if role is not None else None,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


async def list_admins(
    session: AsyncSession,
    *,
    q: str | None,
    status: UserStatus | None,
    role_id: uuid.UUID | None,
    sort: AdminSort,
    page: PageParams,
) -> Page[AdminUserOut]:
    admins = await repository.list_admins(
        session,
        q=q,
        status=status,
        role_id=role_id,
        sort=sort,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    roles = await _roles_by_id(session)
    return page.build([_admin_out(a, roles) for a in admins])


async def get_admin(session: AsyncSession, admin_id: uuid.UUID) -> AdminUserOut:
    admin = await repository.get_admin(session, admin_id)
    if admin is None:
        raise AdminNotFound()
    return _admin_out(admin, await _roles_by_id(session))


async def _role(session: AsyncSession, role_id: uuid.UUID) -> AdminRole:
    role = await repository.get_role(session, role_id)
    if role is None:
        raise AdminRoleNotFound()
    return role


def _snapshot(user: User, roles: dict[uuid.UUID, AdminRole]) -> dict[str, Any]:
    role = roles.get(user.admin_role_id) if user.admin_role_id is not None else None
    return {"status": user.status.value, "role": role.name if role is not None else None}


async def create_admin(
    session: AsyncSession, actor: AdminActor, data: AdminCreateIn
) -> AdminUserOut:
    """409 ``EMAIL_TAKEN`` / ``PHONE_TAKEN``; 422 ``INVALID_PHONE``, ``ADMIN_ROLE_NOT_FOUND``."""
    role = await _role(session, data.role_id)
    user = await auth_service.create_admin(
        session,
        email=data.email,
        phone=data.phone,
        full_name=data.full_name,
        password=data.password,
        admin_role_id=role.id,
    )
    roles = await _roles_by_id(session)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.create",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=user.id,
        before=None,
        after={**_snapshot(user, roles), "email": user.email},
    )
    return _admin_out(user, roles)


async def _lock_target(session: AsyncSession, actor: AdminActor, admin_id: uuid.UUID) -> User:
    if admin_id == actor.user.id:
        raise SelfChangeNotAllowed()
    admin = await repository.get_admin(session, admin_id, for_update=True)
    if admin is None:
        raise AdminNotFound()
    return admin


async def _keep_a_super_admin(
    session: AsyncSession, admin: User, roles: dict[uuid.UUID, AdminRole]
) -> None:
    """Raise if ``admin`` is the only active super admin (they are about to stop being one)."""
    role = roles.get(admin.admin_role_id) if admin.admin_role_id is not None else None
    if role is None or role.name != SUPER_ADMIN or admin.status is not UserStatus.ACTIVE:
        return
    holders = await repository.lock_active_role_holders(session, role.id)
    if not any(holder != admin.id for holder in holders):
        raise LastSuperAdmin()


async def assign_role(
    session: AsyncSession, actor: AdminActor, admin_id: uuid.UUID, role_id: uuid.UUID
) -> AdminUserOut:
    role = await _role(session, role_id)
    admin = await _lock_target(session, actor, admin_id)
    roles = await _roles_by_id(session)
    if admin.admin_role_id == role.id:
        return _admin_out(admin, roles)
    if role.name != SUPER_ADMIN:
        await _keep_a_super_admin(session, admin, roles)
    before = _snapshot(admin, roles)
    admin.admin_role_id = role.id
    await session.flush()
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.assign_role",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=admin.id,
        before=before,
        after=_snapshot(admin, roles),
    )
    return _admin_out(admin, roles)


async def set_active(
    session: AsyncSession, actor: AdminActor, admin_id: uuid.UUID, *, active: bool, now: datetime
) -> AdminUserOut:
    """Deactivate (``active`` -> ``suspended``, sessions revoked) or reactivate. Audited."""
    admin = await _lock_target(session, actor, admin_id)
    roles = await _roles_by_id(session)
    expected = UserStatus.SUSPENDED if active else UserStatus.ACTIVE
    if admin.status is not expected:
        raise InvalidAdminStatus()
    if not active:
        await _keep_a_super_admin(session, admin, roles)
    before = _snapshot(admin, roles)
    admin.status = UserStatus.ACTIVE if active else UserStatus.SUSPENDED
    await session.flush()
    if not active:
        await auth_repository.revoke_all_for_user(session, admin.id, now)
    await record_admin_action(
        session,
        actor,
        action=f"{AUDIT_ENTITY_TYPE}.{'reactivate' if active else 'deactivate'}",
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=admin.id,
        before=before,
        after=_snapshot(admin, roles),
    )
    return _admin_out(admin, roles)
