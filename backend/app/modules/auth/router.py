from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, status
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.core.redis import get_redis
from app.core.sms import SmsAdapterDep
from app.db.session import SessionDep
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.schemas import (
    AdminLoginIn,
    LogoutIn,
    OtpRequestIn,
    OtpRequestOut,
    OtpVerifyIn,
    OtpVerifyOut,
    RefreshIn,
    TokenPairOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])

SettingsDep = Annotated[Settings, Depends(get_settings)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/otp/request", response_model=OtpRequestOut, responses=_errors(422, 429, 502))
async def request_otp(
    body: OtpRequestIn,
    request: Request,
    redis: RedisDep,
    sms: SmsAdapterDep,
    settings: SettingsDep,
) -> OtpRequestOut:
    """Send a 6-digit login code by SMS.

    Answers 200 whether or not the phone has an account. Limits: one request
    per phone per 60 s, 5 per phone per hour, 20 per IP per hour (429
    ``RATE_LIMITED`` with ``details.retry_after``).
    """
    return await service.request_otp(
        redis,
        sms,
        settings,
        phone=body.phone,
        purpose=body.purpose,
        client_ip=_client_ip(request),
    )


@router.post("/otp/verify", response_model=OtpVerifyOut, responses=_errors(401, 403, 422, 429))
async def verify_otp(
    body: OtpVerifyIn, session: SessionDep, redis: RedisDep, settings: SettingsDep
) -> OtpVerifyOut:
    """Exchange a login code for tokens; creates the user (with ``role_hint``) if new.

    A code is single use, lives 5 minutes, and is invalidated after 5 wrong attempts.
    """
    return await service.verify_otp(
        session,
        redis,
        settings,
        phone=body.phone,
        code=body.code,
        role_hint=body.role_hint,
        device_id=body.device_id,
    )


@router.post("/refresh", response_model=TokenPairOut, responses=_errors(401, 403, 422))
async def refresh(body: RefreshIn, session: SessionDep, settings: SettingsDep) -> TokenPairOut:
    """Rotate a refresh token. Reusing a rotated token ends the whole session family."""
    return await service.refresh(session, settings, refresh_token=body.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, responses=_errors(401, 403, 422))
async def logout(body: LogoutIn, session: SessionDep, user: CurrentUser) -> None:
    """Revoke the given refresh token of the signed-in user."""
    await service.logout(session, user, refresh_token=body.refresh_token)


@router.post("/admin/login", response_model=TokenPairOut, responses=_errors(401, 403, 422, 429))
async def admin_login(
    body: AdminLoginIn, session: SessionDep, redis: RedisDep, settings: SettingsDep
) -> TokenPairOut:
    """Admin email + password login. Locked for 15 minutes after 10 failed attempts."""
    return await service.admin_login(
        session,
        redis,
        settings,
        email=body.email,
        password=body.password,
        device_id=body.device_id,
    )
