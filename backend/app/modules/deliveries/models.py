import uuid
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin
from app.modules.uploads.models import OBJECT_KEY_MAX_LENGTH

ISSUE_NOTE_MAX_LENGTH = 500


class DeliveryIssueType(StrEnum):
    CUSTOMER_UNREACHABLE = "CUSTOMER_UNREACHABLE"
    WRONG_LOCATION = "WRONG_LOCATION"
    MERCHANT_NOT_READY = "MERCHANT_NOT_READY"
    ORDER_UNAVAILABLE = "ORDER_UNAVAILABLE"
    OTHER = "OTHER"


class DeliveryIssue(IdTimestampMixin, Base):
    """A problem the assigned courier reported; the order is flagged ``needs_attention``.

    ``photo_key`` is a confirmed ``delivery_issue_photo`` upload (private bucket).
    """

    __tablename__ = "delivery_issues"
    __table_args__ = (Index("ix_delivery_issues_order_id", "order_id"),)

    order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    courier_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("couriers.id", ondelete="RESTRICT"), index=True
    )
    type: Mapped[DeliveryIssueType] = mapped_column(
        Enum(
            DeliveryIssueType,
            name="delivery_issue_type",
            values_callable=lambda members: [m.value for m in members],
        )
    )
    note: Mapped[str | None] = mapped_column(String(ISSUE_NOTE_MAX_LENGTH))
    photo_key: Mapped[str | None] = mapped_column(String(OBJECT_KEY_MAX_LENGTH))
