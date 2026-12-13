import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin


class RefreshToken(IdTimestampMixin, Base):
    """One opaque refresh token. Only its SHA-256 hash is stored.

    Rotation revokes the presented token and points ``replaced_by`` at the new
    one. Every token issued from one login shares a ``family_id``, so reuse of
    a revoked token (a sign of theft) can revoke the whole chain at once.
    """

    __tablename__ = "refresh_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Hex SHA-256 of the token.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    device_id: Mapped[str | None] = mapped_column(String(128))
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    replaced_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("refresh_tokens.id", ondelete="SET NULL")
    )


class IdentityProvider(StrEnum):
    PHONE = "phone"
    GOOGLE = "google"


class UserIdentity(IdTimestampMixin, Base):
    """An external login linked to a user, found by the provider's stable subject id.

    Google identities are matched on ``sub`` only, never on email: an email can
    change owner, ``sub`` cannot. Phone login still uses ``users.phone``; the
    ``phone`` provider is reserved for when phone logins move to this table.
    A user has at most one identity per provider.
    """

    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint(
            "provider", "provider_subject", name="uq_user_identities_provider_subject"
        ),
        UniqueConstraint("user_id", "provider", name="uq_user_identities_user_id_provider"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    provider: Mapped[IdentityProvider] = mapped_column(
        Enum(
            IdentityProvider,
            name="identity_provider",
            values_callable=lambda members: [m.value for m in members],
        )
    )
    provider_subject: Mapped[str] = mapped_column(String(255))
    # As the provider reported it at the last sign-in. Informational only.
    email: Mapped[str | None] = mapped_column(String(320))
    email_verified: Mapped[bool] = mapped_column(default=False, server_default="false")
