import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from geoalchemy2 import Geography
from sqlalchemy import CheckConstraint, Enum, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin
from app.modules.addresses.models import WGS84_SRID
from app.modules.uploads.models import OBJECT_KEY_MAX_LENGTH


class VehicleType(StrEnum):
    BICYCLE = "bicycle"
    MOTORBIKE = "motorbike"
    CAR = "car"
    ON_FOOT = "on_foot"
    BAJAJ = "bajaj"  # three-wheeled auto rickshaw


# Motor vehicles carry a plate and need a driving licence, a vehicle
# registration and insurance.
MOTOR_VEHICLES = frozenset({VehicleType.MOTORBIKE, VehicleType.CAR, VehicleType.BAJAJ})
# MOTOR_VEHICLES as a check-constraint condition. It compares text: the
# migration adding 'bajaj' cannot use the new enum value in its transaction.
MOTOR_VEHICLE_SQL = "vehicle_type::text IN ('motorbike', 'car', 'bajaj')"
INSURANCE_POLICY_NUMBER_MAX_LENGTH = 50


class CourierStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUSPENDED = "suspended"


class CourierDocumentType(StrEnum):
    ID_CARD = "id_card"
    DRIVING_LICENSE = "driving_license"
    VEHICLE_REGISTRATION = "vehicle_registration"
    PHOTO = "photo"
    INSURANCE = "insurance"  # the vehicle's insurance certificate
    VEHICLE_PHOTO = "vehicle_photo"  # a picture of the vehicle itself


class CourierDocumentStatus(StrEnum):
    PENDING = "pending"  # not reviewed yet
    VERIFIED = "verified"  # the courier was approved with it


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class Courier(IdTimestampMixin, Base):
    """An independent courier; one per user.

    draft -> submitted -> approved | rejected; rejected -> submitted;
    approved <-> suspended. Only approved couriers will be offered orders.
    """

    __tablename__ = "couriers"
    __table_args__ = (
        CheckConstraint(
            f"plate_number IS NULL OR {MOTOR_VEHICLE_SQL}",
            name="plate_number_motor_only",
        ),
        CheckConstraint(
            "(insurance_policy_number IS NULL AND insurance_expires_on IS NULL) "
            f"OR {MOTOR_VEHICLE_SQL}",
            name="insurance_motor_only",
        ),
        # A courier who is not approved is never online.
        CheckConstraint("NOT is_online OR status = 'approved'", name="online_only_when_approved"),
        CheckConstraint("current_order_count >= 0", name="current_order_count_non_negative"),
        CheckConstraint("rating_count >= 0", name="rating_count_non_negative"),
        CheckConstraint(
            "rating_avg IS NULL OR rating_avg BETWEEN 1 AND 5", name="rating_avg_range"
        ),
        Index("ix_couriers_status", "status"),
        # For "nearest online courier" queries.
        Index("ix_couriers_last_location", "last_location", postgresql_using="gist"),
    )

    # RESTRICT: a courier (and later their deliveries) never disappears with a user.
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), unique=True
    )
    full_name: Mapped[str] = mapped_column(String(200))
    # Nullable while a draft; required to submit. Never logged or audited.
    national_id_number: Mapped[str | None] = mapped_column(String(50))
    vehicle_type: Mapped[VehicleType] = mapped_column(_pg_enum(VehicleType, "vehicle_type"))
    # Only for motor vehicles; required for them to submit.
    plate_number: Mapped[str | None] = mapped_column(String(20))
    # The vehicle's insurance, only for motor vehicles; both required for them
    # to submit, and the expiry date must not have passed.
    insurance_policy_number: Mapped[str | None] = mapped_column(
        String(INSURANCE_POLICY_NUMBER_MAX_LENGTH)
    )
    insurance_expires_on: Mapped[date | None]
    status: Mapped[CourierStatus] = mapped_column(
        _pg_enum(CourierStatus, "courier_status"),
        default=CourierStatus.DRAFT,
        server_default=CourierStatus.DRAFT.value,
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(1000))
    is_online: Mapped[bool] = mapped_column(default=False, server_default="false")
    last_location: Mapped[object | None] = mapped_column(
        Geography(geometry_type="POINT", srid=WGS84_SRID, spatial_index=False)
    )
    last_location_at: Mapped[datetime | None]
    current_order_count: Mapped[int] = mapped_column(default=0, server_default="0")
    # Null until the first rating.
    rating_avg: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    rating_count: Mapped[int] = mapped_column(default=0, server_default="0")


class CourierDocument(IdTimestampMixin, Base):
    """An ID, licence, registration or photo the courier uploaded for review. Private bucket."""

    __tablename__ = "courier_documents"

    courier_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("couriers.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[CourierDocumentType] = mapped_column(
        _pg_enum(CourierDocumentType, "courier_document_type")
    )
    object_key: Mapped[str] = mapped_column(String(OBJECT_KEY_MAX_LENGTH), unique=True)
    status: Mapped[CourierDocumentStatus] = mapped_column(
        _pg_enum(CourierDocumentStatus, "courier_document_status"),
        default=CourierDocumentStatus.PENDING,
        server_default=CourierDocumentStatus.PENDING.value,
    )
