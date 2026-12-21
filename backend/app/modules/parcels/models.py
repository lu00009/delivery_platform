import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any, ClassVar

from geoalchemy2 import Geography
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy import func as sql_func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.db.base import Base, IdTimestampMixin
from app.modules.addresses.models import WGS84_SRID
from app.modules.orders.models import ActorRole
from app.modules.uploads.models import OBJECT_KEY_MAX_LENGTH
from app.modules.users.models import E164_PATTERN

SHORT_CODE_MAX_LENGTH = 16
ADDRESS_TEXT_MAX_LENGTH = 500
LANDMARK_MAX_LENGTH = 200
INSTRUCTIONS_MAX_LENGTH = 500
NAME_MAX_LENGTH = 100
DESCRIPTION_MAX_LENGTH = 200
CANCEL_REASON_MAX_LENGTH = 500
MAX_PHOTOS = 3
CODE_NONCE_MAX_LENGTH = 64
ATTENTION_REASON_MAX_LENGTH = 64
TRACKING_TOKEN_MAX_LENGTH = 64
EVENT_TYPE_MAX_LENGTH = 64
ISSUE_NOTE_MAX_LENGTH = 500


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class ParcelSize(StrEnum):
    """What the sender declares; prices and eligible vehicles depend on it. Smallest first."""

    ENVELOPE = "envelope"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class ParcelStatus(StrEnum):
    """The parcel lifecycle (``state_machine`` has the allowed moves).

    ``delivered``, ``returned``, ``refused_at_pickup``, ``cancelled`` and
    ``failed`` are final.
    """

    PENDING_PAYMENT = "pending_payment"
    SEARCHING_COURIER = "searching_courier"
    COURIER_ASSIGNED = "courier_assigned"
    COURIER_AT_PICKUP = "courier_at_pickup"
    PICKED_UP = "picked_up"
    ON_THE_WAY = "on_the_way"
    AT_DROPOFF = "at_dropoff"
    DELIVERED = "delivered"
    RETURNING = "returning"
    RETURNED = "returned"
    REFUSED_AT_PICKUP = "refused_at_pickup"
    CANCELLED = "cancelled"
    FAILED = "failed"


class RefusalReason(StrEnum):
    """Why the courier refused the parcel at the pickup point."""

    PROHIBITED = "PROHIBITED"
    TOO_LARGE = "TOO_LARGE"
    NOT_AS_DESCRIBED = "NOT_AS_DESCRIBED"
    SENDER_ABSENT = "SENDER_ABSENT"


class ParcelAttentionReason(StrEnum):
    """Why a parcel was flagged ``needs_attention`` (the latest reason wins).

    A courier's issue is flagged with the issue's type (``ParcelIssueType``).
    """

    NO_COURIER_FOUND = "NO_COURIER_FOUND"
    PICKUP_CODE_LOCKED = "PICKUP_CODE_LOCKED"
    DELIVERY_CODE_LOCKED = "DELIVERY_CODE_LOCKED"
    PAYMENT_MISMATCH = "PAYMENT_MISMATCH"
    # The courier refused it at pickup: an admin checks the refusal and the refund.
    REFUSED_AT_PICKUP = "REFUSED_AT_PICKUP"


class ParcelAttention(StrEnum):
    """The admins' needs-attention tab groups flagged parcels by kind.

    ``no_courier``: still searching after ``NO_COURIER_ATTENTION_MIN`` minutes, or
    dispatch gave up; ``refused``: refused at pickup; ``code_locked``: too many
    wrong pickup or delivery codes; ``recipient_unreachable``: the courier says
    so; ``other``: any other flag (another issue, a payment mismatch).
    """

    NO_COURIER = "no_courier"
    REFUSED = "refused"
    CODE_LOCKED = "code_locked"
    RECIPIENT_UNREACHABLE = "recipient_unreachable"
    OTHER = "other"


class ParcelSettlementChoice(StrEnum):
    """Where the money of a parcel failed with less than a full refund goes (FX6 for parcels).

    ``retain_platform``: the platform keeps what was not refunded.
    ``compensate_courier``: the courier earns ``courier_earning_santim`` out of it,
    the platform the rest (it funds any shortfall).
    """

    RETAIN_PLATFORM = "retain_platform"
    COMPENSATE_COURIER = "compensate_courier"


class ParcelIssueType(StrEnum):
    SENDER_UNREACHABLE = "SENDER_UNREACHABLE"
    RECIPIENT_UNREACHABLE = "RECIPIENT_UNREACHABLE"
    WRONG_LOCATION = "WRONG_LOCATION"
    PARCEL_DAMAGED = "PARCEL_DAMAGED"
    OTHER = "OTHER"


class WaitStop(StrEnum):
    """Where the courier waited: the pickup point, the drop-off, or back at the sender."""

    PICKUP = "pickup"
    DROPOFF = "dropoff"
    RETURN = "return"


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
        CheckConstraint("pickup_code_attempts >= 0", name="pickup_code_attempts_non_negative"),
        CheckConstraint("delivery_code_attempts >= 0", name="delivery_code_attempts_non_negative"),
        CheckConstraint(
            "cancellation_fee_santim IS NULL OR cancellation_fee_santim BETWEEN 0 AND total_santim",
            name="cancellation_fee_santim_range",
        ),
        CheckConstraint(
            "return_fee_santim IS NULL OR return_fee_santim >= 0",
            name="return_fee_santim_non_negative",
        ),
        Index("ix_parcel_orders_courier_id", "courier_id"),
        Index(
            "ix_parcel_orders_needs_attention_at",
            "needs_attention_at",
            postgresql_where="needs_attention",
        ),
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

    # HMACs of the codes the courier must be given at pickup and at drop-off
    # (``codes``). The nonce lets the server show the code again (to the
    # sender, in the recipient's SMS) without storing it.
    pickup_code_hash: Mapped[str | None] = mapped_column(String(255))
    delivery_code_hash: Mapped[str | None] = mapped_column(String(255))
    pickup_code_nonce: Mapped[str | None] = mapped_column(String(CODE_NONCE_MAX_LENGTH))
    delivery_code_nonce: Mapped[str | None] = mapped_column(String(CODE_NONCE_MAX_LENGTH))
    # Wrong codes entered so far; MAX_CODE_ATTEMPTS locks the code until an admin unlocks it.
    pickup_code_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    delivery_code_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The courier carrying it (set when an offer is accepted or an admin assigns one).
    courier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("couriers.id", ondelete="RESTRICT")
    )
    # Flagged for an admin; never changes the status. Cleared only by an admin.
    needs_attention: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    needs_attention_reason: Mapped[str | None] = mapped_column(String(ATTENTION_REASON_MAX_LENGTH))
    needs_attention_at: Mapped[datetime | None]
    # The courier's photo of the parcel when it was picked up (parcel_courier_photo).
    pickup_photo_key: Mapped[str | None] = mapped_column(String(OBJECT_KEY_MAX_LENGTH))
    refusal_reason: Mapped[RefusalReason | None] = mapped_column(
        _pg_enum(RefusalReason, "parcel_refusal_reason")
    )
    refusal_photo_key: Mapped[str | None] = mapped_column(String(OBJECT_KEY_MAX_LENGTH))
    # Kept by the courier when the sender cancelled late or the courier refused the parcel.
    cancellation_fee_santim: Mapped[int | None] = mapped_column(BigInteger)
    # Recorded (not charged in the MVP) when an admin sends the parcel back.
    return_fee_santim: Mapped[int | None] = mapped_column(BigInteger)
    # The secret in the recipient's tracking link (set once paid).
    tracking_token: Mapped[str | None] = mapped_column(
        String(TRACKING_TOKEN_MAX_LENGTH), unique=True
    )
    # The reason given for the move to cancelled or failed.
    cancel_reason: Mapped[str | None] = mapped_column(String(CANCEL_REASON_MAX_LENGTH))
    # An admin's settlement of money not refunded on fail (ParcelSettlementChoice).
    settlement: Mapped[str | None] = mapped_column(String(32))
    settlement_reason: Mapped[str | None] = mapped_column(String(CANCEL_REASON_MAX_LENGTH))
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


class ParcelEvent(IdTimestampMixin, Base):
    """Transactional outbox of parcel events, like ``order_events``.

    Written in the same transaction as the change; ``outbox`` hands each to
    notifications (push and SMS) and then sets ``processed_at``. At least
    once: consumers dedupe on ``payload["event_id"]``.
    """

    __tablename__ = "parcel_events"
    __table_args__ = (
        Index("ix_parcel_events_parcel_id", "parcel_id"),
        Index("ix_parcel_events_unprocessed", "id", postgresql_where="processed_at IS NULL"),
    )

    parcel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT")
    )
    event_type: Mapped[str] = mapped_column(String(EVENT_TYPE_MAX_LENGTH))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    processed_at: Mapped[datetime | None]


class ParcelWait(IdTimestampMixin, Base):
    """The courier's wait at one stop: from arrival until the parcel changed hands.

    ``extra_min`` is the minutes beyond the parcel's ``free_wait_min`` and
    ``wait_fee_santim`` what they would cost at ``wait_fee_per_min_santim``
    (both from the settings version the parcel was priced with). Recorded
    for admins only: nothing is charged in the MVP.
    """

    __tablename__ = "parcel_waits"
    __table_args__ = (
        CheckConstraint("extra_min IS NULL OR extra_min >= 0", name="extra_min_non_negative"),
        CheckConstraint(
            "wait_fee_santim IS NULL OR wait_fee_santim >= 0", name="wait_fee_santim_non_negative"
        ),
        CheckConstraint(
            "(ended_at IS NULL) = (extra_min IS NULL AND wait_fee_santim IS NULL)",
            name="ended_with_fee",
        ),
        Index("ix_parcel_waits_parcel_id", "parcel_id"),
    )

    parcel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT")
    )
    courier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("couriers.id", ondelete="RESTRICT"))
    stop: Mapped[WaitStop] = mapped_column(_pg_enum(WaitStop, "parcel_wait_stop"))
    arrived_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    extra_min: Mapped[int | None] = mapped_column(Integer)
    wait_fee_santim: Mapped[int | None] = mapped_column(BigInteger)


class ParcelIssue(IdTimestampMixin, Base):
    """A problem the parcel's courier reported; the parcel is flagged ``needs_attention``."""

    __tablename__ = "parcel_issues"
    __table_args__ = (Index("ix_parcel_issues_parcel_id", "parcel_id"),)

    parcel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT")
    )
    courier_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("couriers.id", ondelete="RESTRICT"), index=True
    )
    type: Mapped[ParcelIssueType] = mapped_column(_pg_enum(ParcelIssueType, "parcel_issue_type"))
    note: Mapped[str | None] = mapped_column(String(ISSUE_NOTE_MAX_LENGTH))
    photo_key: Mapped[str | None] = mapped_column(String(OBJECT_KEY_MAX_LENGTH))
