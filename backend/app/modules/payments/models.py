import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

CURRENCY_ETB = "ETB"
TX_REF_MAX_LENGTH = 64
REASON_MAX_LENGTH = 500


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class PaymentProviderName(StrEnum):
    CHAPA = "chapa"
    TELEBIRR = "telebirr"  # no adapter yet
    FAKE = "fake"  # dev and tests only


class PaymentStatus(StrEnum):
    """``initiated``: checkout URL handed out. ``pending``: the provider has it but no
    final answer yet (also: a success with the wrong amount, held for review with
    ``amount_mismatch``). ``succeeded`` and the refund states are settled."""

    INITIATED = "initiated"
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"


class RefundStatus(StrEnum):
    """``requested``: waiting to be sent, or the provider is working on it
    (``Refund.provider_status``). ``failed``: the provider refused or reversed it;
    the customer is still owed the money, so an admin refunds by hand."""

    REQUESTED = "requested"
    PROCESSED = "processed"
    FAILED = "failed"
    # The provider has no refund API (or its answer was unclear): an admin
    # refunds by hand from the provider's dashboard.
    MANUAL_REQUIRED = "manual_required"


class Payment(IdTimestampMixin, Base):
    """One payment attempt for a target: a checkout group or a parcel.

    A target may have several attempts (a failed one is retried with a new
    ``tx_ref``), but at most one active (initiated or pending) and at most one
    successful (succeeded or refunded), enforced by partial unique indexes.

    ``tx_ref`` is our reference, sent to the provider; ``provider_reference``
    is theirs. Only the server marks a payment ``succeeded``, after verifying
    it with the provider; never from a client redirect.
    """

    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount_santim > 0", name="amount_santim_positive"),
        CheckConstraint(f"currency = '{CURRENCY_ETB}'", name="currency_etb"),
        CheckConstraint(
            "status NOT IN ('succeeded', 'refunded', 'partially_refunded') OR paid_at IS NOT NULL",
            name="paid_at_set_when_paid",
        ),
        # The reconciliation job's queue.
        Index("ix_payments_status_created_at", "status", "created_at"),
        Index("ix_payments_checkout_group_id", "checkout_group_id"),
        Index("ix_payments_parcel_id", "parcel_id"),
        CheckConstraint("num_nonnulls(checkout_group_id, parcel_id) = 1", name="one_target"),
        Index(
            "uq_payments_one_active_per_parcel",
            "parcel_id",
            unique=True,
            postgresql_where=text("status IN ('initiated', 'pending')"),
        ),
        Index(
            "uq_payments_one_success_per_parcel",
            "parcel_id",
            unique=True,
            postgresql_where=text("status IN ('succeeded', 'refunded', 'partially_refunded')"),
        ),
        Index(
            "uq_payments_one_active_per_group",
            "checkout_group_id",
            unique=True,
            postgresql_where=text("status IN ('initiated', 'pending')"),
        ),
        Index(
            "uq_payments_one_success_per_group",
            "checkout_group_id",
            unique=True,
            postgresql_where=text("status IN ('succeeded', 'refunded', 'partially_refunded')"),
        ),
    )

    # What is paid for (the target): a checkout group, or one parcel (exactly one).
    checkout_group_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("checkout_groups.id", ondelete="RESTRICT")
    )
    parcel_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT")
    )
    provider: Mapped[PaymentProviderName] = mapped_column(
        _pg_enum(PaymentProviderName, "payment_provider")
    )
    tx_ref: Mapped[str] = mapped_column(String(TX_REF_MAX_LENGTH), unique=True)
    provider_reference: Mapped[str | None] = mapped_column(String(128))
    # Integer santim (1 ETB = 100 santim): the checkout group's or parcel's total.
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(
        String(3), default=CURRENCY_ETB, server_default=CURRENCY_ETB
    )
    status: Mapped[PaymentStatus] = mapped_column(_pg_enum(PaymentStatus, "payment_status"))
    checkout_url: Mapped[str | None] = mapped_column(String(2048))
    raw_init_response: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    raw_verify_response: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    failure_reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH))
    # The provider reported success for another amount or currency: held in
    # ``pending`` for manual review, skipped by reconciliation and timeouts.
    amount_mismatch: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    paid_at: Mapped[datetime | None]
    last_verified_at: Mapped[datetime | None]


class PaymentWebhookEvent(IdTimestampMixin, Base):
    """Every webhook call received, valid or not, kept as sent.

    ``processed`` becomes true once the payment was verified with the provider
    and the result applied (or there was nothing to apply).
    """

    __tablename__ = "payment_webhook_events"
    __table_args__ = (
        Index("ix_payment_webhook_events_tx_ref", "tx_ref"),
        Index("ix_payment_webhook_events_payment_id", "payment_id"),
    )

    provider: Mapped[PaymentProviderName] = mapped_column(
        _pg_enum(PaymentProviderName, "payment_provider")
    )
    tx_ref: Mapped[str | None] = mapped_column(String(TX_REF_MAX_LENGTH))
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT")
    )
    raw_body: Mapped[str] = mapped_column(Text)
    headers: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    signature_valid: Mapped[bool] = mapped_column(Boolean)
    processed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    processed_at: Mapped[datetime | None]
    # Why processing stopped early, e.g. an unknown tx_ref.
    note: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH))


class Refund(IdTimestampMixin, Base):
    """Money going back to the customer: a whole payment, one order of it, or a parcel's."""

    __tablename__ = "refunds"
    __table_args__ = (
        CheckConstraint("amount_santim > 0", name="amount_santim_positive"),
        Index("ix_refunds_payment_id", "payment_id"),
        Index("ix_refunds_status_created_at", "status", "created_at"),
    )

    payment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payments.id", ondelete="RESTRICT"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    parcel_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT"), index=True
    )
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(REASON_MAX_LENGTH))
    status: Mapped[RefundStatus] = mapped_column(_pg_enum(RefundStatus, "refund_status"))
    # The provider's reference of the refund (Chapa's ref_id), or an admin's by-hand one.
    provider_reference: Mapped[str | None] = mapped_column(String(128))
    # The provider's own word on it, e.g. Chapa's initiated, processing, refunded, reversed.
    provider_status: Mapped[str | None] = mapped_column(String(32))
    # Set just before the provider is asked, so a refund is never sent twice.
    sent_at: Mapped[datetime | None]
    last_checked_at: Mapped[datetime | None]
    raw_response: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    failure_reason: Mapped[str | None] = mapped_column(String(REASON_MAX_LENGTH))
    processed_at: Mapped[datetime | None]
