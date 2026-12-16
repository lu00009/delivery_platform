from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request, status
from redis.asyncio import Redis

from app.core.client_ip import get_client_ip
from app.core.config import Settings, get_settings
from app.core.errors import ErrorResponse
from app.core.google_auth import GoogleVerifierDep
from app.core.redis import get_redis
from app.core.sms import SmsAdapterDep
from app.db.session import SessionDep
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUser
from app.modules.auth.schemas import (
    AdminLoginIn,
    AuthUserOut,
    GoogleLoginIn,
    GoogleLoginOut,
    IdentityOut,
    LinkGoogleIn,
    LogoutIn,
    OtpRequestIn,
    OtpRequestOut,
    OtpVerifyIn,
    OtpVerifyOut,
    PhoneOtpRequestIn,
    PhoneOtpVerifyIn,
    RefreshIn,
    TokenPairOut,
)

router = APIRouter(prefix="/auth", tags=["auth"])
# The signed-in user's own login methods.
me_router = APIRouter(prefix="/me", tags=["me"])

SettingsDep = Annotated[Settings, Depends(get_settings)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


def _client_ip(request: Request) -> str:
    """The rate-limit key for the client (``get_client_ip``; "unknown" if none)."""
    return get_client_ip(request) or "unknown"


@router.post("/otp/request", response_model=OtpRequestOut, responses=_errors(422, 429, 502))
async def request_otp(
    body: OtpRequestIn,
    request: Request,
    session: SessionDep,
    redis: RedisDep,
    sms: SmsAdapterDep,
    settings: SettingsDep,
    accept_language: Annotated[str | None, Header(max_length=256)] = None,
) -> OtpRequestOut:
    """Send a 6-digit login code by SMS.

    The SMS is in the account's preferred language; for a phone without an
    account, in the ``Accept-Language`` (``am``, ``om``, ``en``), else English.

    Answers 200 whether or not the phone has an account. Limits: one request
    per phone per 60 s, 5 per phone per hour, 20 per IP per hour (429
    ``RATE_LIMITED`` with ``details.retry_after``).
    """
    return await service.request_otp(
        session,
        redis,
        sms,
        settings,
        phone=body.phone,
        purpose=body.purpose,
        client_ip=_client_ip(request),
        accept_language=accept_language,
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


@router.post("/google", response_model=GoogleLoginOut, responses=_errors(401, 403, 422, 502))
async def google_login(
    body: GoogleLoginIn,
    session: SessionDep,
    settings: SettingsDep,
    verifier: GoogleVerifierDep,
) -> GoogleLoginOut:
    """Exchange a Google ID token for tokens; creates the user (with ``role_hint``) if new.

    The token is verified on the server (signature, expiry, issuer, audience).
    A new user has ``phone_verified: false`` and gets 403 ``PHONE_REQUIRED``
    on checkout and courier/merchant submission until they verify a phone
    with ``/me/phone/otp/*``.
    """
    return await service.google_login(
        session,
        settings,
        verifier,
        id_token=body.id_token,
        role_hint=body.role_hint,
        device_id=body.device_id,
    )


@router.post("/refresh", response_model=TokenPairOut, responses=_errors(401, 403, 422))
async def refresh(
    body: RefreshIn, session: SessionDep, redis: RedisDep, settings: SettingsDep
) -> TokenPairOut:
    """Rotate a refresh token. Reusing a rotated token ends the whole session family.

    Exception: within ``REFRESH_REUSE_GRACE_SECONDS`` (default 20) of its
    rotation, a token whose replacement is still unused returns that same
    replacement pair, so two refreshes sent at once both succeed.
    """
    return await service.refresh(session, redis, settings, refresh_token=body.refresh_token)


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


@me_router.post(
    "/phone/otp/request",
    response_model=OtpRequestOut,
    responses=_errors(401, 403, 409, 422, 429, 502),
)
async def request_phone_otp(
    body: PhoneOtpRequestIn,
    request: Request,
    user: CurrentUser,
    session: SessionDep,
    redis: RedisDep,
    sms: SmsAdapterDep,
    settings: SettingsDep,
) -> OtpRequestOut:
    """Send a code to the phone to add to this account (same limits as ``/auth/otp/request``).

    The SMS is in the user's preferred language.

    409 ``PHONE_ALREADY_VERIFIED`` if the account already has a phone.
    """
    return await service.request_phone_otp(
        session, redis, sms, settings, user, phone=body.phone, client_ip=_client_ip(request)
    )


@me_router.post(
    "/phone/otp/verify", response_model=AuthUserOut, responses=_errors(401, 403, 409, 422, 429)
)
async def verify_phone_otp(
    body: PhoneOtpVerifyIn,
    user: CurrentUser,
    session: SessionDep,
    redis: RedisDep,
    settings: SettingsDep,
) -> AuthUserOut:
    """Attach the phone after checking its code.

    409 ``PHONE_IN_USE`` if another account has this phone: accounts are never
    merged automatically.
    """
    return await service.verify_phone_otp(
        session, redis, settings, user, phone=body.phone, code=body.code
    )


@me_router.post(
    "/identities/google", response_model=IdentityOut, responses=_errors(401, 403, 409, 422, 502)
)
async def link_google(
    body: LinkGoogleIn, user: CurrentUser, session: SessionDep, verifier: GoogleVerifierDep
) -> IdentityOut:
    """Link a Google account so it can be used to sign in.

    409 ``GOOGLE_ACCOUNT_IN_USE`` if it is linked to another account,
    409 ``GOOGLE_ALREADY_LINKED`` if this account has a different one.
    """
    return await service.link_google(session, verifier, user, id_token=body.id_token)


@me_router.delete(
    "/identities/google",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_errors(401, 403, 404, 409),
)
async def unlink_google(user: CurrentUser, session: SessionDep) -> None:
    """Unlink Google. 409 ``LAST_LOGIN_METHOD`` if the account has no verified phone."""
    await service.unlink_google(session, user)
