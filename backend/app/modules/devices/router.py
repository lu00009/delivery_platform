from typing import Any

from fastapi import APIRouter, status

from app.core.errors import ErrorResponse
from app.db.session import SessionDep
from app.modules.auth.dependencies import CurrentUser
from app.modules.devices import service
from app.modules.devices.schemas import DeviceOut, DeviceRegisterIn, DeviceUnregisterIn

router = APIRouter(prefix="/devices", tags=["devices"])


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@router.post("", response_model=DeviceOut, responses=_errors(401, 403, 422))
async def register_device(
    body: DeviceRegisterIn, user: CurrentUser, session: SessionDep
) -> DeviceOut:
    """Register this install's FCM push token; call after sign-in and whenever it changes.

    Upserts by token, so repeating the call is safe, and a token last used by
    another account moves to this one. ``app`` must be the caller's app
    (customer, courier or merchant), else 403 ``APP_ROLE_MISMATCH``.
    """
    return await service.register(session, user, body)


# The token travels in the body, not the URL, so it never reaches the access log.
@router.delete("", status_code=status.HTTP_204_NO_CONTENT, responses=_errors(401, 403, 422))
async def unregister_device(
    body: DeviceUnregisterIn, user: CurrentUser, session: SessionDep
) -> None:
    """Stop pushes to this install; call on logout, before ``/auth/logout``.

    Always 204: a token that is unknown or belongs to another account is left alone.
    """
    await service.unregister(session, user, fcm_token=body.fcm_token)
