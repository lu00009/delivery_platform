"""Authentication: phone OTP and Google login, refresh-token rotation, admin password login,
and the signed-in user's login methods (verify a phone, link or unlink Google)."""

import uuid
from datetime import UTC, datetime, timedelta

import structlog
from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import rate_limit
from app.core.config import Settings
from app.core.errors import Conflict, Unauthorized, ValidationFailed
from app.core.google_auth import GoogleIdentity, GoogleTokenVerifier
from app.core.phone import mask_phone, normalize_phone
from app.core.rate_limit import Limit
from app.core.sms import SmsAdapter
from app.db.ids import uuid7
from app.modules.auth import otp_sms, redis_store, refresh_grace, repository, security
from app.modules.auth.errors import (
    AccountLocked,
    AccountSuspended,
    AdminGoogleLoginNotAllowed,
    AdminOtpLoginNotAllowed,
    GoogleAccountInUse,
    GoogleAlreadyLinked,
    IdentityNotFound,
    InvalidCredentials,
    InvalidRefreshToken,
    LastLoginMethod,
    OtpAttemptsExceeded,
    OtpExpired,
    OtpInvalid,
    PhoneAlreadyVerified,
    PhoneInUse,
    RefreshTokenExpired,
    RefreshTokenReused,
)
from app.modules.auth.models import IdentityProvider, RefreshToken, UserIdentity
from app.modules.auth.redis_store import OtpCheck
from app.modules.auth.schemas import (
    AuthUserOut,
    GoogleLoginOut,
    IdentityOut,
    OtpRequestOut,
    OtpVerifyOut,
    RoleHint,
    TokenPairOut,
)
from app.modules.users import repository as users_repository
from app.modules.users.models import Language, User, UserRole, UserStatus

logger = structlog.get_logger(__name__)

# OTP request limits.
OTP_RESEND_SECONDS = 60
OTP_PHONE_HOURLY_LIMIT = 5
OTP_IP_HOURLY_LIMIT = 20
HOUR_SECONDS = 3600

# ENV=dev only: this phone accepts this code, so mobile builds can sign in
# without reading SMS. Never active in staging or prod.
DEV_TEST_PHONE = "+251900000000"
DEV_TEST_CODE = "000000"

MIN_ADMIN_PASSWORD_LENGTH = 12

# OTP purposes. A code sent for one purpose is never accepted for another.
LOGIN_PURPOSE = "login"
PHONE_LINK_PURPOSE = "phone_link"

FULL_NAME_MAX_LENGTH = 200


def _now() -> datetime:
    return datetime.now(UTC)


def auth_user_out(user: User) -> AuthUserOut:
    return AuthUserOut(
        id=user.id,
        phone=user.phone,
        phone_verified=user.phone_verified,
        role=user.role,
        status=user.status,
        full_name=user.full_name,
    )


def ensure_can_sign_in(user: User) -> None:
    """Raise unless ``user`` may hold a session. Checked on every authenticated call."""
    if user.status is UserStatus.SUSPENDED:
        raise AccountSuspended()
    if user.status is not UserStatus.ACTIVE:
        raise Unauthorized()


async def _issue_tokens(
    session: AsyncSession,
    settings: Settings,
    user: User,
    *,
    device_id: str | None,
    family_id: uuid.UUID | None = None,
) -> tuple[TokenPairOut, uuid.UUID]:
    """Create an access token and a stored refresh token. Returns the pair and the token row id."""
    now = _now()
    refresh_token = security.generate_refresh_token()
    row = await repository.add_refresh_token(
        session,
        user_id=user.id,
        token_hash=security.hash_refresh_token(refresh_token),
        family_id=family_id or uuid7(),
        device_id=device_id,
        expires_at=now + security.REFRESH_TOKEN_TTL,
    )
    pair = TokenPairOut(
        access_token=security.create_access_token(
            settings, user_id=user.id, role=user.role, now=now
        ),
        access_token_expires_in=int(security.ACCESS_TOKEN_TTL.total_seconds()),
        refresh_token=refresh_token,
        refresh_token_expires_in=int(security.REFRESH_TOKEN_TTL.total_seconds()),
        user=auth_user_out(user),
    )
    return pair, row.id


# ---------------------------------------------------------------------------
# Phone OTP


async def _sms_language(
    session: AsyncSession, phone: str, user: User | None, accept_language: str | None
) -> Language:
    """The user's language (the account holding the phone, or the caller), else the header's."""
    if user is None:
        user = await users_repository.get_by_phone(session, phone)
    if user is not None:
        return user.preferred_language
    return otp_sms.from_accept_language(accept_language) or Language.EN


async def request_otp(
    session: AsyncSession,
    redis: Redis,
    sms: SmsAdapter,
    settings: Settings,
    *,
    phone: str,
    purpose: str,
    client_ip: str,
    accept_language: str | None = None,
    user: User | None = None,
) -> OtpRequestOut:
    """Send a code. The response is the same whether or not the phone has an account.

    The rate limits count per phone and per IP across every purpose. The SMS
    is in the language of the account holding the phone (``user`` for a
    phone being added to an account), else ``accept_language``, else English.
    """
    phone = normalize_phone(phone)
    await rate_limit.hit(
        redis,
        Limit(f"rl:otp:phone:resend:{phone}", 1, OTP_RESEND_SECONDS),
        Limit(f"rl:otp:phone:hour:{phone}", OTP_PHONE_HOURLY_LIMIT, HOUR_SECONDS),
        Limit(f"rl:otp:ip:hour:{client_ip}", OTP_IP_HOURLY_LIMIT, HOUR_SECONDS),
    )
    language = await _sms_language(session, phone, user, accept_language)

    code = security.generate_otp_code()
    await redis_store.store_otp(
        redis,
        purpose=purpose,
        phone=phone,
        code_hash=security.hash_otp(settings, purpose=purpose, phone=phone, code=code),
    )
    text = otp_sms.otp_text(language, code=code, minutes=redis_store.OTP_TTL_SECONDS // 60)
    try:
        await sms.send_sms(phone, text)
    except Exception:
        await redis_store.delete_otp(redis, purpose=purpose, phone=phone)
        raise
    logger.info("otp_sent", phone=mask_phone(phone), purpose=purpose, language=language.value)
    return OtpRequestOut(
        expires_in=redis_store.OTP_TTL_SECONDS,
        resend_after=OTP_RESEND_SECONDS,
        test_code=code if settings.otp_show_code else None,
    )


def _is_dev_test_login(settings: Settings, phone: str, code: str) -> bool:
    return settings.env == "dev" and phone == DEV_TEST_PHONE and code == DEV_TEST_CODE


async def _check_code(
    redis: Redis, settings: Settings, *, purpose: str, phone: str, code: str
) -> None:
    if _is_dev_test_login(settings, phone, code):
        await redis_store.delete_otp(redis, purpose=purpose, phone=phone)
        return
    result, remaining = await redis_store.check_otp(
        redis,
        purpose=purpose,
        phone=phone,
        code_hash=security.hash_otp(settings, purpose=purpose, phone=phone, code=code),
    )
    if result is OtpCheck.MATCH:
        return
    if result is OtpCheck.MISSING:
        raise OtpExpired()
    if result is OtpCheck.EXHAUSTED:
        raise OtpAttemptsExceeded()
    raise OtpInvalid(details={"attempts_remaining": remaining})


async def confirm_code(
    redis: Redis, settings: Settings, *, purpose: str, phone: str, code: str
) -> None:
    """Check a code sent with ``request_otp`` for a purpose of another module; raises if wrong."""
    await _check_code(redis, settings, purpose=purpose, phone=phone, code=code)


async def verify_otp(
    session: AsyncSession,
    redis: Redis,
    settings: Settings,
    *,
    phone: str,
    code: str,
    role_hint: RoleHint,
    device_id: str | None,
) -> OtpVerifyOut:
    """Check the code, create the user if the phone is new, and start a session.

    ``role_hint`` is used only for a new user; an existing user keeps their role.
    """
    phone = normalize_phone(phone)
    await _check_code(redis, settings, purpose=LOGIN_PURPOSE, phone=phone, code=code)

    user, created = await users_repository.get_or_create_by_phone(
        session, phone, UserRole(role_hint)
    )
    if user.role is UserRole.ADMIN:
        raise AdminOtpLoginNotAllowed()
    ensure_can_sign_in(user)
    user.last_login_at = _now()

    pair, _ = await _issue_tokens(session, settings, user, device_id=device_id)
    logger.info("otp_login", user_id=str(user.id), is_new_user=created)
    return OtpVerifyOut(**pair.model_dump(), is_new_user=created)


# ---------------------------------------------------------------------------
# Google


def _full_name_from(google: GoogleIdentity) -> str | None:
    return google.name.strip()[:FULL_NAME_MAX_LENGTH] if google.name else None


async def _get_or_create_google_user(
    session: AsyncSession, google: GoogleIdentity, role: UserRole
) -> tuple[User, UserIdentity, bool]:
    """Return ``(user, identity, created)`` for the Google subject.

    Safe when two first logins of one Google account race: the loser's insert
    hits the unique (provider, provider_subject) constraint, its savepoint is
    rolled back (no orphan user), and it reads the winner's rows.
    """
    identity = await repository.get_identity(session, IdentityProvider.GOOGLE, google.subject)
    created = False
    if identity is None:
        try:
            async with session.begin_nested():
                new_user = await users_repository.create_without_phone(
                    session, role=role, full_name=_full_name_from(google)
                )
                identity = await repository.add_identity(
                    session,
                    user_id=new_user.id,
                    provider=IdentityProvider.GOOGLE,
                    subject=google.subject,
                    email=google.email,
                    email_verified=google.email_verified,
                )
            created = True
        except IntegrityError:
            identity = await repository.get_identity(
                session, IdentityProvider.GOOGLE, google.subject
            )
            if identity is None:
                raise
    user = await users_repository.get_by_id(session, identity.user_id)
    if user is None:  # impossible: the foreign key cascades deletes
        raise RuntimeError("identity without user")
    return user, identity, created


async def google_login(
    session: AsyncSession,
    settings: Settings,
    verifier: GoogleTokenVerifier,
    *,
    id_token: str,
    role_hint: RoleHint,
    device_id: str | None,
) -> GoogleLoginOut:
    """Verify a Google ID token and start a session; create the user if the account is new.

    The account is found by Google's ``sub`` only. Email and name come from the
    verified token, never from the client. ``role_hint`` is used only for a new
    user, who has no phone yet (``phone_verified`` false) until they verify one.
    """
    google = await verifier.verify(id_token)
    user, identity, created = await _get_or_create_google_user(session, google, UserRole(role_hint))
    if user.role is UserRole.ADMIN:
        raise AdminGoogleLoginNotAllowed()
    ensure_can_sign_in(user)

    identity.email = google.email
    identity.email_verified = google.email_verified
    user.last_login_at = _now()

    pair, _ = await _issue_tokens(session, settings, user, device_id=device_id)
    logger.info("google_login", user_id=str(user.id), is_new_user=created)
    return GoogleLoginOut(**pair.model_dump(), is_new_user=created)


# ---------------------------------------------------------------------------
# The signed-in user's login methods


async def _lock_user(session: AsyncSession, user: User) -> User:
    locked = await users_repository.get_by_id_for_update(session, user.id)
    if locked is None:  # deleted after authentication
        raise Unauthorized()
    return locked


async def request_phone_otp(
    session: AsyncSession,
    redis: Redis,
    sms: SmsAdapter,
    settings: Settings,
    user: User,
    *,
    phone: str,
    client_ip: str,
) -> OtpRequestOut:
    """Send a code to the phone the user wants to add, with the login rate limits.

    Whether the phone belongs to another account is checked only once the
    code is verified, so this endpoint cannot be used to discover registered phones.
    """
    if user.phone is not None:
        raise PhoneAlreadyVerified()
    return await request_otp(
        session,
        redis,
        sms,
        settings,
        phone=phone,
        purpose=PHONE_LINK_PURPOSE,
        client_ip=client_ip,
        user=user,
    )


async def verify_phone_otp(
    session: AsyncSession,
    redis: Redis,
    settings: Settings,
    user: User,
    *,
    phone: str,
    code: str,
) -> AuthUserOut:
    """Check the code and attach the phone. Never merges accounts: a taken phone is refused."""
    phone = normalize_phone(phone)
    await _check_code(redis, settings, purpose=PHONE_LINK_PURPOSE, phone=phone, code=code)

    user = await _lock_user(session, user)
    if user.phone is not None:
        raise PhoneAlreadyVerified()
    owner = await users_repository.get_by_phone(session, phone)
    if owner is not None:
        raise PhoneInUse()
    try:
        async with session.begin_nested():
            user.phone = phone
            await session.flush()
    except IntegrityError as exc:  # another account took the phone just now
        raise PhoneInUse() from exc
    logger.info("phone_verified", user_id=str(user.id), phone=mask_phone(phone))
    return auth_user_out(user)


def _identity_out(identity: UserIdentity) -> IdentityOut:
    return IdentityOut(
        provider=identity.provider,
        email=identity.email,
        email_verified=identity.email_verified,
        created_at=identity.created_at,
    )


async def link_google(
    session: AsyncSession, verifier: GoogleTokenVerifier, user: User, *, id_token: str
) -> IdentityOut:
    """Link a Google account to the signed-in user. Linking the same account again is a no-op."""
    if user.role is UserRole.ADMIN:
        raise AdminGoogleLoginNotAllowed()
    google = await verifier.verify(id_token)
    user = await _lock_user(session, user)

    existing = await repository.get_identity(session, IdentityProvider.GOOGLE, google.subject)
    if existing is not None:
        if existing.user_id != user.id:
            raise GoogleAccountInUse()
        return _identity_out(existing)
    if await repository.get_user_identity(session, user.id, IdentityProvider.GOOGLE):
        raise GoogleAlreadyLinked()
    try:
        async with session.begin_nested():
            identity = await repository.add_identity(
                session,
                user_id=user.id,
                provider=IdentityProvider.GOOGLE,
                subject=google.subject,
                email=google.email,
                email_verified=google.email_verified,
            )
    except IntegrityError as exc:  # another user linked this Google account just now
        raise GoogleAccountInUse() from exc
    logger.info("google_linked", user_id=str(user.id))
    return _identity_out(identity)


async def unlink_google(session: AsyncSession, user: User) -> None:
    """Remove the user's Google login, unless it is the only way left to sign in."""
    user = await _lock_user(session, user)
    identity = await repository.get_user_identity(session, user.id, IdentityProvider.GOOGLE)
    if identity is None:
        raise IdentityNotFound()
    if user.phone is None:
        raise LastLoginMethod()
    await repository.delete_identity(session, identity)
    logger.info("google_unlinked", user_id=str(user.id))


# ---------------------------------------------------------------------------
# Refresh tokens


async def _grace_replacement(
    session: AsyncSession,
    redis: Redis,
    settings: Settings,
    token: RefreshToken,
    *,
    refresh_token: str,
    token_hash: str,
    now: datetime,
) -> TokenPairOut | None:
    """The pair ``token``'s rotation issued, if it may be handed out again.

    Only within ``REFRESH_REUSE_GRACE_SECONDS`` of the rotation, and only while
    the replacement token is unused (not rotated, logged out or revoked). The
    replacement row is locked (old row first, then new: the order every
    refresh takes), so it cannot be rotated while this pair is returned.
    """
    grace = timedelta(seconds=settings.refresh_reuse_grace_seconds)
    if token.replaced_by is None or token.revoked_at is None or now - token.revoked_at > grace:
        return None
    replacement = await repository.get_refresh_token_by_id_for_update(session, token.replaced_by)
    if replacement is None or replacement.revoked_at is not None:
        return None
    pair = await refresh_grace.recall(redis, settings, old_token=refresh_token, old_hash=token_hash)
    if pair is None:
        return None
    user = await users_repository.get_by_id(session, token.user_id)
    if user is None:
        return None
    ensure_can_sign_in(user)
    return pair


async def refresh(
    session: AsyncSession, redis: Redis, settings: Settings, *, refresh_token: str
) -> TokenPairOut:
    """Rotate a refresh token: revoke it and issue a new pair in the same family.

    The token row is locked, so concurrent refreshes of one token run one
    after the other. A token rotated less than ``REFRESH_REUSE_GRACE_SECONDS``
    ago whose replacement is still unused gets that same replacement pair
    (two requests sent at once, or a retry). Any other use of a revoked token
    means it was copied (the legitimate client would hold its replacement),
    so every token in its family is revoked and the user must sign in again.
    """
    now = _now()
    token_hash = security.hash_refresh_token(refresh_token)
    token = await repository.get_refresh_token_for_update(session, token_hash)
    if token is None:
        raise InvalidRefreshToken()
    if token.revoked_at is not None:
        pair = await _grace_replacement(
            session,
            redis,
            settings,
            token,
            refresh_token=refresh_token,
            token_hash=token_hash,
            now=now,
        )
        if pair is not None:
            logger.info(
                "refresh_token_grace_reuse",
                user_id=str(token.user_id),
                family_id=str(token.family_id),
            )
            return pair
        await repository.revoke_family(session, token.family_id, now)
        await refresh_grace.forget(redis, token_hash)
        # Commit now: raising below makes the request session roll back.
        await session.commit()
        logger.warning(
            "refresh_token_reuse_detected",
            user_id=str(token.user_id),
            family_id=str(token.family_id),
        )
        raise RefreshTokenReused()
    if token.expires_at <= now:
        raise RefreshTokenExpired()

    user = await users_repository.get_by_id(session, token.user_id)
    if user is None:
        raise InvalidRefreshToken()
    ensure_can_sign_in(user)

    pair, new_id = await _issue_tokens(
        session, settings, user, device_id=token.device_id, family_id=token.family_id
    )
    token.revoked_at = now
    token.replaced_by = new_id
    await session.flush()
    # Before the request commits and releases the row lock, so a concurrent
    # refresh of this token, waiting on that lock, finds the pair.
    await refresh_grace.remember(
        redis, settings, old_token=refresh_token, old_hash=token_hash, pair=pair
    )
    return pair


async def logout(session: AsyncSession, user: User, *, refresh_token: str) -> None:
    """Revoke the caller's refresh token. Unknown or already revoked tokens are ignored."""
    await repository.revoke_user_token(
        session,
        user_id=user.id,
        token_hash=security.hash_refresh_token(refresh_token),
        now=_now(),
    )


# ---------------------------------------------------------------------------
# Access tokens


async def authenticate(session: AsyncSession, settings: Settings, access_token: str) -> User:
    """Return the active user an access token belongs to."""
    claims = security.decode_access_token(settings, access_token)
    user = await users_repository.get_by_id(session, claims.user_id)
    if user is None:
        raise security.InvalidToken()
    ensure_can_sign_in(user)
    return user


# ---------------------------------------------------------------------------
# Admins


async def admin_login(
    session: AsyncSession,
    redis: Redis,
    settings: Settings,
    *,
    email: str,
    password: str,
    device_id: str | None,
) -> TokenPairOut:
    """Email + password login for admins, locked for 15 min after 10 failures.

    Unknown emails count failures and cost the same time as known ones, so the
    response does not reveal which emails belong to admins.
    """
    locked_for = await redis_store.admin_lock_remaining(redis, email)
    if locked_for:
        raise AccountLocked(details={"retry_after": locked_for})

    user = await users_repository.get_by_email(session, email)
    password_hash = user.password_hash if user and user.role is UserRole.ADMIN else None
    if (
        user is None
        or password_hash is None
        or not await security.verify_password(password_hash, password)
    ):
        if password_hash is None:
            await security.verify_password(None, password)  # same cost as a real check
        locked_for = await redis_store.record_admin_failure(redis, email)
        if locked_for:
            raise AccountLocked(details={"retry_after": locked_for})
        raise InvalidCredentials()

    await redis_store.clear_admin_failures(redis, email)
    ensure_can_sign_in(user)
    if security.password_needs_rehash(password_hash):
        user.password_hash = await security.hash_password(password)
    user.last_login_at = _now()

    pair, _ = await _issue_tokens(session, settings, user, device_id=device_id)
    logger.info("admin_login", user_id=str(user.id))
    return pair


async def create_admin(
    session: AsyncSession,
    *,
    email: str,
    phone: str,
    full_name: str | None,
    password: str,
    admin_role_id: uuid.UUID | None = None,
) -> User:
    """Create an active admin holding ``admin_role_id``.

    Used by ``python -m app.cli create-admin`` and ``POST /admin/admins``.
    """
    phone = normalize_phone(phone)
    email = email.strip()
    if "@" not in email:
        raise ValidationFailed("Enter a valid email address.", code="INVALID_EMAIL")
    if len(password) < MIN_ADMIN_PASSWORD_LENGTH:
        raise ValidationFailed(
            f"The password must be at least {MIN_ADMIN_PASSWORD_LENGTH} characters.",
            code="PASSWORD_TOO_SHORT",
        )
    if await users_repository.get_by_email(session, email) is not None:
        raise Conflict("A user with this email already exists.", code="EMAIL_TAKEN")
    if await users_repository.get_by_phone(session, phone) is not None:
        raise Conflict("A user with this phone already exists.", code="PHONE_TAKEN")

    user = User(
        phone=phone,
        email=email,
        full_name=full_name,
        role=UserRole.ADMIN,
        admin_role_id=admin_role_id,
        password_hash=await security.hash_password(password),
    )
    session.add(user)
    await session.flush()
    return user
