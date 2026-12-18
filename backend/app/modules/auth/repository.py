import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import IdentityProvider, RefreshToken, UserIdentity


async def add_refresh_token(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    token_hash: str,
    family_id: uuid.UUID,
    device_id: str | None,
    expires_at: datetime,
) -> RefreshToken:
    token = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        family_id=family_id,
        device_id=device_id,
        expires_at=expires_at,
    )
    session.add(token)
    await session.flush()
    return token


async def get_refresh_token_for_update(
    session: AsyncSession, token_hash: str
) -> RefreshToken | None:
    """Lock the row, so two refreshes of the same token run one after the other."""
    return await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == token_hash)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def get_refresh_token_by_id_for_update(
    session: AsyncSession, token_id: uuid.UUID
) -> RefreshToken | None:
    """Lock a token row by id (the replacement of a token already locked)."""
    return await session.scalar(
        select(RefreshToken)
        .where(RefreshToken.id == token_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def revoke_family(session: AsyncSession, family_id: uuid.UUID, now: datetime) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    """End every session of ``user_id`` (an admin suspended them): no refresh token works again."""
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def revoke_user_token(
    session: AsyncSession, *, user_id: uuid.UUID, token_hash: str, now: datetime
) -> None:
    """Revoke the token if it belongs to ``user_id`` and is still active."""
    await session.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )


async def get_identity(
    session: AsyncSession, provider: IdentityProvider, subject: str
) -> UserIdentity | None:
    return await session.scalar(
        select(UserIdentity).where(
            UserIdentity.provider == provider, UserIdentity.provider_subject == subject
        )
    )


async def get_user_identity(
    session: AsyncSession, user_id: uuid.UUID, provider: IdentityProvider
) -> UserIdentity | None:
    return await session.scalar(
        select(UserIdentity).where(
            UserIdentity.user_id == user_id, UserIdentity.provider == provider
        )
    )


async def add_identity(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    provider: IdentityProvider,
    subject: str,
    email: str | None,
    email_verified: bool,
) -> UserIdentity:
    """Insert and flush. Raises ``IntegrityError`` if the subject or the user's slot is taken."""
    identity = UserIdentity(
        user_id=user_id,
        provider=provider,
        provider_subject=subject,
        email=email,
        email_verified=email_verified,
    )
    session.add(identity)
    await session.flush()
    return identity


async def delete_identity(session: AsyncSession, identity: UserIdentity) -> None:
    await session.delete(identity)
    await session.flush()
