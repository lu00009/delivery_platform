import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

DESCRIPTION_MAX_LENGTH = 2000
RESOLUTION_NOTE_MAX_LENGTH = 1000


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class ComplaintCategory(StrEnum):
    LATE_DELIVERY = "late_delivery"
    MISSING_OR_WRONG_ITEMS = "missing_or_wrong_items"
    QUALITY = "quality"
    PAYMENT = "payment"
    PAYOUT = "payout"
    BEHAVIOUR = "behaviour"
    APP_PROBLEM = "app_problem"
    OTHER = "other"


class ComplaintStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    REJECTED = "rejected"


class ComplaintPartyRole(StrEnum):
    """Who filed a complaint, or acted on it. Merchant owners and staff are both ``merchant``."""

    CUSTOMER = "customer"
    MERCHANT = "merchant"
    COURIER = "courier"
    ADMIN = "admin"


class ComplaintEventType(StrEnum):
    CREATED = "created"
    ASSIGNED = "assigned"
    STATUS_CHANGED = "status_changed"
    # Admin-only: an internal note, never shown to whoever filed the complaint.
    NOTE_ADDED = "note_added"
    # An admin linked the complaint to an order (order_id), or unlinked it (null).
    ORDER_LINKED = "order_linked"


class Complaint(IdTimestampMixin, Base):
    """A complaint by a customer, merchant or courier, optionally about one order.

    ``resolution_note`` is required to close it (``resolved`` or
    ``rejected``) and is shown to whoever filed it. Every change also writes a
    ``complaint_events`` row.
    """

    __tablename__ = "complaints"
    __table_args__ = (
        CheckConstraint("created_by_role <> 'admin'", name="created_by_not_admin"),
        CheckConstraint(
            "(status IN ('resolved', 'rejected')) = "
            "(resolution_note IS NOT NULL AND closed_at IS NOT NULL)",
            name="resolution_when_closed",
        ),
        Index("ix_complaints_created_by_user_id_created_at", "created_by_user_id", "created_at"),
        Index("ix_complaints_status_created_at", "status", "created_at"),
        Index("ix_complaints_assigned_admin_id", "assigned_admin_id"),
        Index("ix_complaints_order_id", "order_id"),
    )

    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_by_role: Mapped[ComplaintPartyRole] = mapped_column(
        _pg_enum(ComplaintPartyRole, "complaint_party_role")
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    category: Mapped[ComplaintCategory] = mapped_column(
        _pg_enum(ComplaintCategory, "complaint_category")
    )
    description: Mapped[str] = mapped_column(String(DESCRIPTION_MAX_LENGTH))
    status: Mapped[ComplaintStatus] = mapped_column(
        _pg_enum(ComplaintStatus, "complaint_status"), default=ComplaintStatus.OPEN
    )
    assigned_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    resolution_note: Mapped[str | None] = mapped_column(String(RESOLUTION_NOTE_MAX_LENGTH))
    closed_at: Mapped[datetime | None]


class ComplaintEvent(IdTimestampMixin, Base):
    """The history of a complaint: one row per change, only ever inserted."""

    __tablename__ = "complaint_events"
    __table_args__ = (
        Index("ix_complaint_events_complaint_id_created_at", "complaint_id", "created_at"),
    )

    complaint_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("complaints.id", ondelete="RESTRICT")
    )
    event_type: Mapped[ComplaintEventType] = mapped_column(
        _pg_enum(ComplaintEventType, "complaint_event_type")
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    actor_role: Mapped[ComplaintPartyRole] = mapped_column(
        _pg_enum(ComplaintPartyRole, "complaint_party_role")
    )
    from_status: Mapped[ComplaintStatus | None] = mapped_column(
        _pg_enum(ComplaintStatus, "complaint_status")
    )
    to_status: Mapped[ComplaintStatus | None] = mapped_column(
        _pg_enum(ComplaintStatus, "complaint_status")
    )
    assigned_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    note: Mapped[str | None] = mapped_column(String(RESOLUTION_NOTE_MAX_LENGTH))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
