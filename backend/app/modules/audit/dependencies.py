"""Admin dependencies: every admin endpoint takes ``require_permission(...)``.

    MerchantsApprove = Annotated[
        AdminActor, Depends(require_permission(Permission.MERCHANTS_APPROVE))
    ]

    @router.post("/admin/things/{thing_id}/approve")
    async def approve(thing_id: uuid.UUID, actor: MerchantsApprove, session: SessionDep) -> ...:
        ...
        await record_admin_action(session, actor, action="thing.approve", ...)

It refuses non-admins (401 / 403 ``FORBIDDEN``, ``ACCOUNT_SUSPENDED``) and
admins whose role lacks the permission (403 ``PERMISSION_DENIED``), and
carries what the audit row needs besides the change itself: the admin and the
client IP. ``tests/modules/admins/test_permissions.py`` checks that every
``/admin`` route has one.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Request

from app.core.client_ip import get_client_ip
from app.core.errors import Forbidden
from app.db.session import SessionDep
from app.modules.admins import repository as admins_repository
from app.modules.admins.permissions import Permission, parse_permissions
from app.modules.auth.dependencies import require_roles
from app.modules.users.models import User, UserRole


class PermissionDenied(Forbidden):
    # details: required (the permissions the endpoint needs)
    default_code = "PERMISSION_DENIED"
    default_message = "Your admin role does not allow this action."


@dataclass(frozen=True)
class AdminActor:
    user: User
    # The client address (app.core.client_ip): the proxy's X-Forwarded-For
    # value only when the proxy is in TRUSTED_PROXY_IPS. None if not an IP
    # (the column is INET).
    ip: str | None
    role_name: str | None = None
    permissions: frozenset[Permission] = field(default_factory=frozenset)


async def get_admin_actor(
    request: Request,
    session: SessionDep,
    user: Annotated[User, Depends(require_roles(UserRole.ADMIN))],
) -> AdminActor:
    role = (
        await admins_repository.get_role(session, user.admin_role_id)
        if user.admin_role_id is not None
        else None
    )
    return AdminActor(
        user=user,
        ip=get_client_ip(request),
        role_name=role.name if role is not None else None,
        permissions=parse_permissions(role.permissions) if role is not None else frozenset(),
    )


AdminActorDep = Annotated[AdminActor, Depends(get_admin_actor)]


def require_permission(*permissions: Permission) -> Callable[[AdminActor], Awaitable[AdminActor]]:
    """Dependency: the admin, if their role holds every one of ``permissions``; else 403."""
    if not permissions:
        raise ValueError("require_permission needs at least one permission")
    required = frozenset(permissions)

    async def dependency(actor: AdminActorDep) -> AdminActor:
        if not required <= actor.permissions:
            raise PermissionDenied(details={"required": sorted(p.value for p in required)})
        return actor

    dependency.required_permissions = required  # type: ignore[attr-defined]
    return dependency
