import uuid
from enum import StrEnum
from typing import Final

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

ACCOUNT_MAX_LENGTH = 64
EVENT_KEY_MAX_LENGTH = 64

# Accounts. A party's account is "<kind>:<id>": merchants.id, couriers.id, users.id.
PLATFORM_ACCOUNT: Final = "platform"
GATEWAY_ACCOUNT: Final = "payment_gateway"
# Money reserved by payouts that are requested or being sent.
PAYOUTS_PENDING_ACCOUNT: Final = "payouts_pending"
ACCOUNT_PATTERN: Final = (
    r"^(platform|payment_gateway|payouts_pending|(merchant|courier|customer):"
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)

# Postgres objects created by the migration, named here so tests can refer to them.
APPEND_ONLY_TRIGGER: Final = "ledger_entries_append_only"
NO_TRUNCATE_TRIGGER: Final = "ledger_entries_no_truncate"
BALANCED_TRIGGER: Final = "ledger_entries_balanced"


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class LedgerEntryType(StrEnum):
    ORDER_PAYMENT = "order_payment"
    COMMISSION = "commission"
    COURIER_FEE = "courier_fee"
    REFUND = "refund"
    PAYOUT = "payout"
    ADJUSTMENT = "adjustment"
    # AdamaGo Send: a parcel's price, and the fee a late cancel or refusal leaves the courier.
    PARCEL_PAYMENT = "parcel_payment"
    CANCELLATION_FEE = "cancellation_fee"
    # A payout's amount set aside when it is requested, and given back when it
    # is paid (the payout entry replaces it), fails or is cancelled.
    PAYOUT_RESERVE = "payout_reserve"


class LedgerEntry(IdTimestampMixin, Base):
    """One signed movement of money on one account. Append-only.

    Sign convention: a positive amount is a credit (the platform owes the
    account's holder more, or, for ``platform``, earned more); a negative
    amount is a debit. ``payment_gateway`` is the platform's cash: it is
    debited when a customer's money arrives and credited when money leaves
    (refunds, payouts), so its balance is minus the cash held.

    Every business event writes its entries under one ``event_key`` (e.g.
    ``delivery:<order id>``) and they sum to zero. The database enforces it:
    a deferred constraint trigger (``ledger_entries_balanced``) checks each
    event's sum at commit; another trigger refuses UPDATE, DELETE and
    TRUNCATE. ``(event_key, account, entry_type)`` is unique, so writing an
    event twice fails instead of counting it twice.

    ``updated_at`` exists because every table has one; it always equals
    ``created_at``.
    """

    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint(f"account ~ '{ACCOUNT_PATTERN}'", name="account_format"),
        CheckConstraint("amount_santim <> 0", name="amount_santim_non_zero"),
        UniqueConstraint(
            "event_key",
            "account",
            "entry_type",
            name="uq_ledger_entries_event_key_account_entry_type",
        ),
        # Balances and earnings: one account over a time range.
        Index("ix_ledger_entries_account_created_at", "account", "created_at"),
        Index("ix_ledger_entries_order_id", "order_id"),
        Index("ix_ledger_entries_payout_id", "payout_id"),
        Index("ix_ledger_entries_parcel_id", "parcel_id"),
    )

    event_key: Mapped[str] = mapped_column(String(EVENT_KEY_MAX_LENGTH))
    account: Mapped[str] = mapped_column(String(ACCOUNT_MAX_LENGTH))
    entry_type: Mapped[LedgerEntryType] = mapped_column(
        _pg_enum(LedgerEntryType, "ledger_entry_type")
    )
    # Integer santim (1 ETB = 100 santim), signed.
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    # RESTRICT everywhere: money records never disappear with what they describe.
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id", ondelete="RESTRICT"))
    parcel_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("parcel_orders.id", ondelete="RESTRICT")
    )
    # Set only on entries written while the payment is locked (capture, refund).
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payments.id", ondelete="RESTRICT")
    )
    refund_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("refunds.id", ondelete="RESTRICT")
    )
    payout_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payouts.id", ondelete="RESTRICT")
    )
