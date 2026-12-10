from typing import Any

from fastapi import APIRouter

from app.core.errors import ErrorResponse
from app.db.session import SessionDep
from app.modules.auth.dependencies import CurrentUser
from app.modules.users import service
from app.modules.users.schemas import ProfileOut, ProfileUpdateIn

router = APIRouter(prefix="/me", tags=["me"])


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.get("", response_model=ProfileOut, responses=_errors(401, 403))
async def get_profile(user: CurrentUser) -> ProfileOut:
    """The signed-in user's profile."""
    return service.profile_out(user)


@router.patch("", response_model=ProfileOut, responses=_errors(401, 403, 409, 422))
async def update_profile(
    body: ProfileUpdateIn, user: CurrentUser, session: SessionDep
) -> ProfileOut:
    """Change ``full_name``, ``email`` and ``preferred_language``; only the fields sent change.

    The phone cannot be changed here (a ``phone`` field is a 422). 409
    ``EMAIL_IN_USE`` if another account has the email (compared ignoring case);
    403 ``ADMIN_EMAIL_CHANGE_NOT_ALLOWED`` for an admin's email.
    """
    return await service.update_profile(session, user, body)
