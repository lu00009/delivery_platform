import uuid
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

COMMENT_MAX_LENGTH = 500
RATING_MIN = 1
RATING_MAX = 5


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class ReviewTarget(StrEnum):
    MERCHANT = "merchant"
    COURIER = "courier"


class Review(IdTimestampMixin, Base):
    """A customer's rating of the merchant or the courier of one delivered order.

    One per order and target. ``merchant_id`` is set for a merchant review,
    ``courier_id`` for a courier review (the order's courier at delivery).
    """

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint(f"rating BETWEEN {RATING_MIN} AND {RATING_MAX}", name="rating_range"),
        CheckConstraint(
            "(target = 'merchant' AND merchant_id IS NOT NULL AND courier_id IS NULL) "
            "OR (target = 'courier' AND courier_id IS NOT NULL AND merchant_id IS NULL)",
            name="target_matches_party",
        ),
        UniqueConstraint("order_id", "target", name="uq_reviews_order_id_target"),
        Index("ix_reviews_merchant_id_created_at", "merchant_id", "created_at"),
        Index("ix_reviews_courier_id_created_at", "courier_id", "created_at"),
        Index("ix_reviews_customer_id", "customer_id"),
    )

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    customer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    target: Mapped[ReviewTarget] = mapped_column(_pg_enum(ReviewTarget, "review_target"))
    merchant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("merchants.id", ondelete="RESTRICT")
    )
    courier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("couriers.id", ondelete="RESTRICT")
    )
    rating: Mapped[int] = mapped_column(SmallInteger)
    comment: Mapped[str | None] = mapped_column(String(COMMENT_MAX_LENGTH))
