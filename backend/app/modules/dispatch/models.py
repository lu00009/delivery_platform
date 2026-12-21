import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Index, Integer, SmallInteger, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

DECLINE_REASON_MAX_LENGTH = 200


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class JobKind(StrEnum):
    """What a courier job delivers; each kind is a ``jobs.JobSource``."""

    ORDER = "order"
    PARCEL = "parcel"


class OfferStatus(StrEnum):
    OFFERED = "offered"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    # Not answered in time, or withdrawn (the order was cancelled or reassigned).
    EXPIRED = "expired"


class DeliveryOffer(IdTimestampMixin, Base):
    """A job (an order or a parcel) offered to one courier, who has until ``expires_at`` to accept.

    The dispatch engine offers an order to one courier at a time. A courier
    has at most one ``offered`` row (partial unique index), so two orders are
    never offered to the same courier at once. ``distance_m`` is the
    courier's distance to the merchant when the offer was made.
    """

    __tablename__ = "delivery_offers"
    __table_args__ = (
        CheckConstraint("round >= 1", name="round_positive"),
        CheckConstraint("radius_m > 0", name="radius_m_positive"),
        CheckConstraint("distance_m >= 0", name="distance_m_non_negative"),
        CheckConstraint(
            "(status IN ('accepted', 'declined')) = (responded_at IS NOT NULL)",
            name="responded_at_when_answered",
        ),
        CheckConstraint(
            "decline_reason IS NULL OR status = 'declined'", name="decline_reason_when_declined"
        ),
        CheckConstraint("num_nonnulls(order_id, parcel_id) = 1", name="one_job"),
        Index("ix_delivery_offers_order_id", "order_id"),
        Index("ix_delivery_offers_parcel_id", "parcel_id"),
        Index(
            "uq_delivery_offers_courier_id_offered",
            "courier_id",
            unique=True,
            postgresql_where=text("status = 'offered'"),
        ),
    )

    # The job offered: an order or a parcel (exactly one). ``order_id`` is typed as
    # set because order code only reads order offers; it is NULL on a parcel offer.
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="RESTRICT"), nullable=True
    )
    parcel_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT")
    )
    courier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("couriers.id", ondelete="RESTRICT"))
    status: Mapped[OfferStatus] = mapped_column(
        _pg_enum(OfferStatus, "delivery_offer_status"),
        default=OfferStatus.OFFERED,
        server_default=OfferStatus.OFFERED.value,
    )
    # The dispatch round that made the offer and the search radius it used.
    round: Mapped[int] = mapped_column(SmallInteger)
    radius_m: Mapped[int] = mapped_column(Integer)
    distance_m: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime]
    # When the courier accepted or declined.
    responded_at: Mapped[datetime | None]
    decline_reason: Mapped[str | None] = mapped_column(String(DECLINE_REASON_MAX_LENGTH))


class DispatchJob(IdTimestampMixin, Base):
    """The courier search for one job (an order or a parcel): when it started and how far it got.

    Created when the merchant accepts the order and reset when an admin sends
    the order back to automatic dispatch. Every write happens with the
    order's row locked, so one engine run at a time works on it.

    ``current_offer_id`` is the offer the last round made, or null if that
    round found nobody. The next round is due when that offer is declined or
    expires, or ``RETRY_INTERVAL`` after an empty round.
    """

    __tablename__ = "dispatch_jobs"
    __table_args__ = (
        CheckConstraint("rounds >= 0", name="rounds_non_negative"),
        CheckConstraint("num_nonnulls(order_id, parcel_id) = 1", name="one_job"),
    )

    # The job searched for: an order or a parcel (exactly one).
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("orders.id", ondelete="RESTRICT"), unique=True
    )
    parcel_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT"), unique=True
    )
    started_at: Mapped[datetime]
    rounds: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_round_at: Mapped[datetime | None]
    current_offer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("delivery_offers.id", ondelete="SET NULL")
    )
