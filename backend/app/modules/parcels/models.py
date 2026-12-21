import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar

from geoalchemy2 import Geography
from sqlalchemy import BigInteger, CheckConstraint, Enum, Float, ForeignKey, Index, Integer, String
from sqlalchemy import func as sql_func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.db.base import Base, IdTimestampMixin
from app.modules.addresses.models import WGS84_SRID
from app.modules.orders.models import ActorRole
from app.modules.users.models import E164_PATTERN

SHORT_CODE_MAX_LENGTH = 16
ADDRESS_TEXT_MAX_LENGTH = 500
LANDMARK_MAX_LENGTH = 200
INSTRUCTIONS_MAX_LENGTH = 500
NAME_MAX_LENGTH = 100
DESCRIPTION_MAX_LENGTH = 200
CANCEL_REASON_MAX_LENGTH = 500
MAX_PHOTOS = 3


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class ParcelSize(StrEnum):
    """What the sender declares; prices and eligible vehicles depend on it. Smallest first."""

    ENVELOPE = "envelope"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class ParcelStatus(StrEnum):
    """The parcel lifecycle. Only ``pending_payment`` is reached so far; payment,
    dispatch and delivery are later tasks. ``delivered``, ``returned``,
    ``cancelled`` and ``failed`` are final.
    """

    PENDING_PAYMENT = "pending_payment"
    SEARCHING_COURIER = "searching_courier"
    COURIER_ASSIGNED = "courier_assigned"
    PICKED_UP = "picked_up"
    DELIVERED = "delivered"
    RETURNING = "returning"
    RETURNED = "returned"
    CANCELLED = "cancelled"
    FAILED = "failed"


class ParcelOrder(IdTimestampMixin, Base):
    """One AdamaGo Send delivery: a parcel a customer sends from a pickup point to a recipient.

    The price is copied from the quote when the parcel is created and never
    recomputed: ``total_santim = base_fee + distance_fee`` and
    ``total_santim = courier_earning + commission``. ``settings_version`` is
    the platform_settings version it was priced with.

    ``version`` is an optimistic lock: every ORM update checks and increments
    it, so two actors changing the same parcel cannot overwrite each other.
    """

    __tablename__ = "parcel_orders"
    __table_args__ = (
        CheckConstraint(
            f"pickup_contact_phone ~ '{E164_PATTERN}'", name="pickup_contact_phone_e164"
        ),
        CheckConstraint(
            f"dropoff_contact_phone ~ '{E164_PATTERN}'", name="dropoff_contact_phone_e164"
        ),
        CheckConstraint(f"recipient_phone ~ '{E164_PATTERN}'", name="recipient_phone_e164"),
        CheckConstraint("length(description) >= 1", name="description_not_empty"),
        CheckConstraint("declared_value_santim >= 0", name="declared_value_santim_non_negative"),
        CheckConstraint("distance_m >= 0", name="distance_m_non_negative"),
        CheckConstraint("base_fee_santim >= 0", name="base_fee_santim_non_negative"),
        CheckConstraint("distance_fee_santim >= 0", name="distance_fee_santim_non_negative"),
        CheckConstraint(
            "total_santim = base_fee_santim + distance_fee_santim", name="total_santim_sum"
        ),
        CheckConstraint("courier_earning_santim >= 0", name="courier_earning_santim_non_negative"),
        CheckConstraint("commission_santim >= 0", name="commission_santim_non_negative"),
        CheckConstraint(
            "total_santim = courier_earning_santim + commission_santim", name="total_santim_split"
        ),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_parcel_orders_sender_user_id_created_at", "sender_user_id", "created_at"),
        Index("ix_parcel_orders_recipient_user_id", "recipient_user_id"),
        Index("ix_parcel_orders_status_created_at", "status", "created_at"),
        Index("ix_parcel_orders_created_at", "created_at"),
    )

    # Human-readable, e.g. "AS-4F7KQ": what senders, recipients and couriers read out.
    short_code: Mapped[str] = mapped_column(String(SHORT_CODE_MAX_LENGTH), unique=True)
    # RESTRICT: parcels and their money never disappear with a user.
    sender_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    # Set when the recipient's phone belonged to a user when the parcel was created.
    recipient_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    status: Mapped[ParcelStatus] = mapped_column(
        _pg_enum(ParcelStatus, "parcel_status"), default=ParcelStatus.PENDING_PAYMENT
    )
    size: Mapped[ParcelSize] = mapped_column(_pg_enum(ParcelSize, "parcel_size"))

    pickup_location: Mapped[object] = mapped_column(
        Geography(geometry_type="POINT", srid=WGS84_SRID, spatial_index=False)
    )
    pickup_address_text: Mapped[str] = mapped_column(String(ADDRESS_TEXT_MAX_LENGTH))
    pickup_landmark: Mapped[str | None] = mapped_column(String(LANDMARK_MAX_LENGTH))
    pickup_instructions: Mapped[str | None] = mapped_column(String(INSTRUCTIONS_MAX_LENGTH))
    pickup_contact_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    pickup_contact_phone: Mapped[str] = mapped_column(String(16))

    dropoff_location: Mapped[object] = mapped_column(
        Geography(geometry_type="POINT", srid=WGS84_SRID, spatial_index=False)
    )
    dropoff_address_text: Mapped[str] = mapped_column(String(ADDRESS_TEXT_MAX_LENGTH))
    dropoff_landmark: Mapped[str | None] = mapped_column(String(LANDMARK_MAX_LENGTH))
    dropoff_instructions: Mapped[str | None] = mapped_column(String(INSTRUCTIONS_MAX_LENGTH))
    # Who meets the courier at the drop-off; the recipient unless the sender named someone else.
    dropoff_contact_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    dropoff_contact_phone: Mapped[str] = mapped_column(String(16))
    recipient_name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH))
    recipient_phone: Mapped[str] = mapped_column(String(16))

    description: Mapped[str] = mapped_column(String(DESCRIPTION_MAX_LENGTH))
    declared_value_santim: Mapped[int] = mapped_column(BigInteger)
    # Object keys of the sender's confirmed ``parcel_photo`` uploads, at most MAX_PHOTOS.
    photo_keys: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    # When the sender confirmed the parcel holds no prohibited items.
    prohibited_items_confirmed_at: Mapped[datetime]

    # The quote, in metres and integer santim (1 ETB = 100 santim).
    distance_m: Mapped[int] = mapped_column(Integer)
    base_fee_santim: Mapped[int] = mapped_column(BigInteger)
    distance_fee_santim: Mapped[int] = mapped_column(BigInteger)
    total_santim: Mapped[int] = mapped_column(BigInteger)
    courier_earning_santim: Mapped[int] = mapped_column(BigInteger)
    commission_santim: Mapped[int] = mapped_column(BigInteger)
    settings_version: Mapped[int] = mapped_column(Integer)

    # HMACs of the codes given to the courier at pickup and at drop-off (set by dispatch).
    pickup_code_hash: Mapped[str | None] = mapped_column(String(255))
    delivery_code_hash: Mapped[str | None] = mapped_column(String(255))
    # The reason given for the move to cancelled or failed.
    cancel_reason: Mapped[str | None] = mapped_column(String(CANCEL_REASON_MAX_LENGTH))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    # Read-only coordinates computed by PostGIS. Reload them with session.refresh().
    pickup_latitude: Mapped[float] = column_property(
        sql_func.ST_Y(sql_func.geometry(pickup_location), type_=Float), deferred=False
    )
    pickup_longitude: Mapped[float] = column_property(
        sql_func.ST_X(sql_func.geometry(pickup_location), type_=Float), deferred=False
    )
    dropoff_latitude: Mapped[float] = column_property(
        sql_func.ST_Y(sql_func.geometry(dropoff_location), type_=Float), deferred=False
    )
    dropoff_longitude: Mapped[float] = column_property(
        sql_func.ST_X(sql_func.geometry(dropoff_location), type_=Float), deferred=False
    )

    # Replaces IdTimestampMixin's mapper args, so eager_defaults is repeated.
    __mapper_args__: ClassVar[dict[str, Any]] = {  # type: ignore[misc]
        "eager_defaults": True,
        "version_id_col": version,
    }


class ParcelStatusHistory(IdTimestampMixin, Base):
    """One row per parcel status change, like ``order_status_history``.

    The row for the parcel's creation has ``from_status`` null. Rows are only
    ever inserted; ``actor_user_id`` is null when the platform acted (``system``).
    """

    __tablename__ = "parcel_status_history"
    __table_args__ = (
        CheckConstraint(
            "(actor_role = 'system') = (actor_user_id IS NULL)", name="actor_user_matches_role"
        ),
        Index("ix_parcel_status_history_parcel_id_created_at", "parcel_id", "created_at"),
        Index("ix_parcel_status_history_actor_user_id", "actor_user_id"),
    )

    parcel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT")
    )
    from_status: Mapped[ParcelStatus | None] = mapped_column(
        _pg_enum(ParcelStatus, "parcel_status")
    )
    to_status: Mapped[ParcelStatus] = mapped_column(_pg_enum(ParcelStatus, "parcel_status"))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    # The same roles (and database enum) as order status changes.
    actor_role: Mapped[ActorRole] = mapped_column(_pg_enum(ActorRole, "order_actor_role"))
    reason: Mapped[str | None] = mapped_column(String(CANCEL_REASON_MAX_LENGTH))
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
