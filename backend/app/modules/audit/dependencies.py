"""``AdminActorDep``: the dependency every admin endpoint takes.

    @router.post("/admin/things/{thing_id}/approve")
    async def approve(thing_id: uuid.UUID, actor: AdminActorDep, session: SessionDep) -> ...:
        ...
        await record_admin_action(session, actor, action="thing.approve", ...)

It refuses non-admins (401 / 403 ``FORBIDDEN``, ``ACCOUNT_SUSPENDED``) and
carries what the audit row needs besides the change itself: the admin and the
client IP.
"""

import ipaddress
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from app.modules.auth.dependencies import require_roles
from app.modules.users.models import User, UserRole


@dataclass(frozen=True)
class AdminActor:
    user: User
    # The peer address as uvicorn sees it. Behind the reverse proxy this is the
    # client only when uvicorn trusts the proxy's X-Forwarded-For
    # (--proxy-headers / --forwarded-allow-ips).
    ip: str | None


def _client_ip(request: Request) -> str | None:
    host = request.client.host if request.client else None
    if host is None:
        return None
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:  # e.g. "testclient"; the column is INET
        return None


async def get_admin_actor(
    request: Request, user: Annotated[User, Depends(require_roles(UserRole.ADMIN))]
) -> AdminActor:
    return AdminActor(user=user, ip=_client_ip(request))


AdminActorDep = Annotated[AdminActor, Depends(get_admin_actor)]
