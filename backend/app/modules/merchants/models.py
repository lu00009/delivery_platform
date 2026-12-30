import uuid
from datetime import time
from decimal import Decimal
from enum import StrEnum

from geoalchemy2 import Geography
from sqlalchemy import (
    CheckConstraint,
    Enum,
    Float,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.db.base import Base, IdTimestampMixin
from app.modules.addresses.models import WGS84_SRID
from app.modules.uploads.models import OBJECT_KEY_MAX_LENGTH
from app.modules.users.models import E164_PATTERN

DEFAULT_PREP_TIME_MIN = 20
SLUG_MAX_LENGTH = 80
# Lowercase words of ASCII letters and digits joined by single hyphens.
SLUG_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class MerchantCategory(StrEnum):
    FOOD = "food"
    GROCERY_SHOP = "grocery_shop"
    PHARMACY = "pharmacy"


class MerchantStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class MerchantDocumentType(StrEnum):
    BUSINESS_LICENSE = "business_license"
    TIN_CERTIFICATE = "tin_certificate"
    PHARMACY_LICENSE = "pharmacy_license"
    ID_CARD = "id_card"


class MerchantDocumentStatus(StrEnum):
    PENDING = "pending"  # not reviewed yet
    VERIFIED = "verified"  # the merchant was approved with it


class MerchantStaffRole(StrEnum):
    OWNER = "owner"
    STAFF = "staff"


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class Merchant(IdTimestampMixin, Base):
    """A restaurant, shop or pharmacy.

    draft -> submitted -> approved | rejected; rejected -> submitted;
    approved <-> suspended. Only approved merchants will be shown to customers.
    """

    __tablename__ = "merchants"
    __table_args__ = (
        CheckConstraint(f"phone ~ '{E164_PATTERN}'", name="phone_e164"),
        CheckConstraint(
            "commission_rate_bps BETWEEN 0 AND 10000", name="commission_rate_bps_range"
        ),
        CheckConstraint("prep_time_default_min BETWEEN 1 AND 240", name="prep_time_range"),
        Index("ix_merchants_owner_user_id", "owner_user_id"),
        Index("ix_merchants_status", "status"),
        # For "merchants near me" queries.
        Index("ix_merchants_location", "location", postgresql_using="gist"),
        CheckConstraint(f"slug ~ '{SLUG_PATTERN}'", name="slug_format"),
        CheckConstraint("rating_count >= 0", name="rating_count_non_negative"),
        CheckConstraint(
            "rating_avg IS NULL OR rating_avg BETWEEN 1 AND 5", name="rating_avg_range"
        ),
        # Typo-tolerant name search (pg_trgm).
        Index(
            "ix_merchants_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    # RESTRICT: a merchant (and later its orders) never disappears with a user.
    owner_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(120))
    # Public URL name, set once at creation and never changed. Null only for
    # merchants created before slugs existed.
    slug: Mapped[str | None] = mapped_column(String(SLUG_MAX_LENGTH), unique=True)
    category: Mapped[MerchantCategory] = mapped_column(
        _pg_enum(MerchantCategory, "merchant_category")
    )
    description: Mapped[str | None] = mapped_column(String(1000))
    phone: Mapped[str | None] = mapped_column(String(16))
    # Nullable while a draft; required to submit.
    location: Mapped[object | None] = mapped_column(
        Geography(geometry_type="POINT", srid=WGS84_SRID, spatial_index=False)
    )
    address_text: Mapped[str | None] = mapped_column(String(500))
    logo_key: Mapped[str | None] = mapped_column(String(OBJECT_KEY_MAX_LENGTH))
    cover_key: Mapped[str | None] = mapped_column(String(OBJECT_KEY_MAX_LENGTH))
    status: Mapped[MerchantStatus] = mapped_column(
        _pg_enum(MerchantStatus, "merchant_status"),
        default=MerchantStatus.DRAFT,
        server_default=MerchantStatus.DRAFT.value,
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(1000))
    # The owner's manual open/closed switch, on top of the opening hours.
    is_open: Mapped[bool] = mapped_column(default=False, server_default="false")
    prep_time_default_min: Mapped[int] = mapped_column(
        SmallInteger, default=DEFAULT_PREP_TIME_MIN, server_default=str(DEFAULT_PREP_TIME_MIN)
    )
    # Basis points (1250 = 12.5 %). Null: the platform default applies.
    commission_rate_bps: Mapped[int | None] = mapped_column(SmallInteger)
    # Null until the first rating.
    rating_avg: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    rating_count: Mapped[int] = mapped_column(default=0, server_default="0")
    # The automatic weekly payout; the payee can switch it off.
    auto_weekly_payout: Mapped[bool] = mapped_column(default=True, server_default="true")

    # Read-only coordinates computed by PostGIS (null without a location).
    latitude: Mapped[float | None] = column_property(
        func.ST_Y(func.geometry(location), type_=Float), deferred=False
    )
    longitude: Mapped[float | None] = column_property(
        func.ST_X(func.geometry(location), type_=Float), deferred=False
    )


class MerchantDocument(IdTimestampMixin, Base):
    """A licence or ID the owner uploaded for the admin review. Private bucket."""

    __tablename__ = "merchant_documents"

    merchant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("merchants.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[MerchantDocumentType] = mapped_column(
        _pg_enum(MerchantDocumentType, "merchant_document_type")
    )
    object_key: Mapped[str] = mapped_column(String(OBJECT_KEY_MAX_LENGTH), unique=True)
    status: Mapped[MerchantDocumentStatus] = mapped_column(
        _pg_enum(MerchantDocumentStatus, "merchant_document_status"),
        default=MerchantDocumentStatus.PENDING,
        server_default=MerchantDocumentStatus.PENDING.value,
    )


class MerchantHours(IdTimestampMixin, Base):
    """Opening hours for one weekday, in local time (Africa/Addis_Ababa).

    ``weekday`` 0 is Monday, 6 is Sunday. A day is either closed (no times) or
    open from ``opens_at`` to ``closes_at``; ``closes_at`` earlier than
    ``opens_at`` means the merchant closes after midnight. A weekday with no
    row has no hours set and counts as closed.
    """

    __tablename__ = "merchant_hours"
    __table_args__ = (
        UniqueConstraint("merchant_id", "weekday"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint(
            "(is_closed AND opens_at IS NULL AND closes_at IS NULL) OR "
            "(NOT is_closed AND opens_at IS NOT NULL AND closes_at IS NOT NULL "
            "AND opens_at <> closes_at)",
            name="open_or_closed",
        ),
    )

    merchant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("merchants.id", ondelete="CASCADE"))
    weekday: Mapped[int] = mapped_column(SmallInteger)
    # Wall-clock times, not instants: "08:00" is 08:00 in Adama all year.
    opens_at: Mapped[time | None]
    closes_at: Mapped[time | None]
    is_closed: Mapped[bool] = mapped_column(default=False, server_default="false")


class MerchantStaff(IdTimestampMixin, Base):
    """Who works for a merchant. The creator is added as ``owner``."""

    __tablename__ = "merchant_staff"
    __table_args__ = (UniqueConstraint("merchant_id", "user_id"),)

    merchant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("merchants.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[MerchantStaffRole] = mapped_column(
        _pg_enum(MerchantStaffRole, "merchant_staff_role")
    )


class MerchantCategorySetting(IdTimestampMixin, Base):
    """Whether a merchant category (food, grocery_shop, pharmacy) is offered.

    An admin switches a category off to stop offering it: its merchants are
    hidden from customers (browse, search, cart and checkout refuse them) and
    no new store can register in it. Nothing is deleted; switching it back on
    restores everything. A category without a row is on.
    """

    __tablename__ = "merchant_category_settings"

    category: Mapped[MerchantCategory] = mapped_column(
        _pg_enum(MerchantCategory, "merchant_category"), unique=True
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
