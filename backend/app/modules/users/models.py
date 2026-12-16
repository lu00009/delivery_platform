import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

# E.164: "+", a country code that does not start with 0, at most 15 digits in all.
E164_PATTERN = r"^\+[1-9][0-9]{6,14}$"


class UserRole(StrEnum):
    CUSTOMER = "customer"
    MERCHANT_OWNER = "merchant_owner"
    MERCHANT_STAFF = "merchant_staff"
    COURIER = "courier"
    ADMIN = "admin"


class UserStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class Language(StrEnum):
    EN = "en"
    AM = "am"
    OM = "om"


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    # Store the lowercase values ("customer"), not the member names ("CUSTOMER").
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class User(IdTimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        # NULL until a user who signed up with Google verifies a phone.
        CheckConstraint(f"phone ~ '{E164_PATTERN}'", name="phone_e164"),
        # Only admins sign in with a password; everyone else uses phone OTP or Google.
        CheckConstraint("password_hash IS NULL OR role = 'admin'", name="password_hash_admin_only"),
        CheckConstraint("admin_role_id IS NULL OR role = 'admin'", name="admin_role_admin_only"),
    )

    phone: Mapped[str | None] = mapped_column(String(16), unique=True)
    full_name: Mapped[str | None] = mapped_column(String(200))
    # citext: unique regardless of case, so A@x.com and a@x.com cannot both exist.
    email: Mapped[str | None] = mapped_column(CITEXT, unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(_pg_enum(UserRole, "user_role"))
    status: Mapped[UserStatus] = mapped_column(
        _pg_enum(UserStatus, "user_status"),
        default=UserStatus.ACTIVE,
        server_default=UserStatus.ACTIVE.value,
    )
    preferred_language: Mapped[Language] = mapped_column(
        _pg_enum(Language, "language"),
        default=Language.EN,
        server_default=Language.EN.value,
    )
    last_login_at: Mapped[datetime | None]
    # Admins only: the role whose permissions they hold. Null: no permissions.
    # RESTRICT: a role in use cannot be deleted.
    admin_role_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("admin_roles.id", ondelete="RESTRICT"), index=True
    )

    @property
    def phone_verified(self) -> bool:
        """Phones are only ever stored after an OTP check (or by an admin via the CLI)."""
        return self.phone is not None
