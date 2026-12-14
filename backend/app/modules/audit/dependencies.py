"""``AdminActorDep``: the dependency every admin endpoint takes.

    @router.post("/admin/things/{thing_id}/approve")
    async def approve(thing_id: uuid.UUID, actor: AdminActorDep, session: SessionDep) -> ...:
        ...
        await record_admin_action(session, actor, action="thing.approve", ...)

It refuses non-admins (401 / 403 ``FORBIDDEN``, ``ACCOUNT_SUSPENDED``) and
carries what the audit row needs besides the change itself: the admin and the
client IP.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from app.core.client_ip import get_client_ip
from app.modules.auth.dependencies import require_roles
from app.modules.users.models import User, UserRole


@dataclass(frozen=True)
class AdminActor:
    user: User
    # The client address (app.core.client_ip): the proxy's X-Forwarded-For
    # value only when the proxy is in TRUSTED_PROXY_IPS. None if not an IP
    # (the column is INET).
    ip: str | None


async def get_admin_actor(
    request: Request, user: Annotated[User, Depends(require_roles(UserRole.ADMIN))]
) -> AdminActor:
    return AdminActor(user=user, ip=get_client_ip(request))


AdminActorDep = Annotated[AdminActor, Depends(get_admin_actor)]
