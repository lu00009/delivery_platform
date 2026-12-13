"""FastAPI dependencies for authenticated endpoints.

    @router.get("/orders")
    async def list_orders(user: CurrentUser) -> ...

    @router.post("/couriers/shift", dependencies=[Depends(require_roles(UserRole.COURIER))])

    @router.post("/orders/checkout")
    async def checkout(user: PhoneVerifiedUser) -> ...

Every authenticated call loads the user, so a suspended user is refused
(403 ``ACCOUNT_SUSPENDED``) even while holding an unexpired access token.

``PhoneVerifiedUser`` (403 ``PHONE_REQUIRED`` while the user has no verified
phone) guards every action that needs a reachable phone: checkout, courier
application submit and merchant application submit.
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.errors import Forbidden, Unauthorized
from app.db.session import SessionDep
from app.modules.auth import service
from app.modules.auth.errors import PhoneRequired
from app.modules.users.models import User, UserRole

_bearer = HTTPBearer(auto_error=False, description="Access token from /auth endpoints.")


async def get_current_user(
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise Unauthorized()
    return await service.authenticate(session, settings, credentials.credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_verified_phone(user: CurrentUser) -> User:
    """Return the current user if they have a verified phone, else 403 ``PHONE_REQUIRED``."""
    if not user.phone_verified:
        raise PhoneRequired()
    return user


PhoneVerifiedUser = Annotated[User, Depends(require_verified_phone)]


def require_roles(*roles: UserRole) -> Callable[[User], Awaitable[User]]:
    """Dependency that returns the current user if their role is one of ``roles``, else 403."""
    if not roles:
        raise ValueError("require_roles needs at least one role")
    allowed = frozenset(roles)

    async def dependency(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise Forbidden()
        return user

    return dependency
