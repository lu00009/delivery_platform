from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.core.errors import ErrorResponse
from app.core.pagination import Page, PageParamsDep
from app.db.session import SessionDep
from app.modules.auth.dependencies import require_roles
from app.modules.notifications import service
from app.modules.notifications.schemas import NotificationOut
from app.modules.users.models import User, UserRole

router = APIRouter(prefix="/notifications", tags=["notifications"])

# Admins get no notifications (they use the admin web app, which has no push).
AppUser = Annotated[
    User,
    Depends(
        require_roles(
            UserRole.CUSTOMER,
            UserRole.COURIER,
            UserRole.MERCHANT_OWNER,
            UserRole.MERCHANT_STAFF,
        )
    ),
]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("", response_model=Page[NotificationOut], responses=_errors(401, 403, 422))
async def list_notifications(
    user: AppUser, session: SessionDep, page: PageParamsDep
) -> Page[NotificationOut]:
    """The caller's notifications, newest first: what was pushed, in the language it was sent.

    A notification is listed even if the push did not reach a device
    (``pushed`` false). Opening one should load the order with
    ``GET /orders/{order_id}`` (or the courier's offer), never trust ``data``
    alone.
    """
    return await service.list_mine(session, user, page)
