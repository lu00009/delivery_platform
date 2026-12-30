import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import Enum, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin
from app.modules.users.models import Language

KIND_MAX_LENGTH = 32
TITLE_MAX_LENGTH = 200
BODY_MAX_LENGTH = 500


class NotificationKind(StrEnum):
    """What a notification is about; also its template key and the push ``data.type``."""

    # Customer
    PAYMENT_CONFIRMED = "payment_confirmed"
    ORDER_ACCEPTED = "order_accepted"
    ORDER_REJECTED = "order_rejected"
    COURIER_ASSIGNED = "courier_assigned"
    ORDER_PICKED_UP = "order_picked_up"
    ORDER_DELIVERED = "order_delivered"
    REFUND = "refund"
    # Merchant staff
    NEW_ORDER = "new_order"
    # Courier
    NEW_OFFER = "new_offer"
    # Parcels (AdamaGo Send): the sender
    PARCEL_COURIER_ASSIGNED = "parcel_courier_assigned"
    PARCEL_PICKED_UP = "parcel_picked_up"
    PARCEL_DELIVERED = "parcel_delivered"
    PARCEL_REFUSED = "parcel_refused"
    PARCEL_RETURNING = "parcel_returning"
    PARCEL_RETURNED = "parcel_returned"
    PARCEL_REFUND = "parcel_refund"
    # Parcels: the courier
    PARCEL_NEW_OFFER = "parcel_new_offer"
    JOB_REASSIGNED = "job_reassigned"
    # Payouts (payouts.notify): the courier or the merchant's owner
    PAYOUT_PAID = "payout_paid"
    PAYOUT_FAILED = "payout_failed"
    PAYOUT_ACCOUNT_NEEDED = "payout_account_needed"
    PAYOUT_ACCOUNT_CHANGED = "payout_account_changed"


class Notification(IdTimestampMixin, Base):
    """A notification sent to a user: the in-app list, and the record of the push.

    One row per (event, user): the push task inserts it before pushing and
    pushes only if the insert was new, so an event relayed twice is pushed
    once. ``title`` and ``body`` are the text sent, in ``language``.
    ``pushed_at`` is set once at least one of the user's devices took the
    push; it stays null when the user has no device or every send failed.
    """

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("event_id", "user_id"),
        Index("ix_notifications_user_id_created_at", "user_id", "created_at"),
        Index("ix_notifications_order_id", "order_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # What caused it: an order_events or parcel_events row (payload["event_id"]), or
    # a payout's status change or account change.
    event_id: Mapped[uuid.UUID]
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    # A NotificationKind value; a string so new kinds need no enum migration.
    kind: Mapped[str] = mapped_column(String(KIND_MAX_LENGTH))
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH))
    body: Mapped[str] = mapped_column(String(BODY_MAX_LENGTH))
    # The push's data payload (string values), for the app to open the right screen.
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    language: Mapped[Language] = mapped_column(
        Enum(
            Language,
            name="language",
            values_callable=lambda members: [m.value for m in members],
            create_type=False,
        )
    )
    pushed_at: Mapped[datetime | None]
