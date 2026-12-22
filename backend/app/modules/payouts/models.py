import uuid
from datetime import date, datetime
from enum import StrEnum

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

REFERENCE_MAX_LENGTH = 128
NOTE_MAX_LENGTH = 500


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class PayoutPartyType(StrEnum):
    MERCHANT = "merchant"
    COURIER = "courier"


class PayoutStatus(StrEnum):
    REQUESTED = "requested"
    PAID = "paid"
    CANCELLED = "cancelled"


class PayoutMethod(StrEnum):
    """How the money was sent: always by hand, outside the platform."""

    BANK_TRANSFER = "bank_transfer"
    TELEBIRR = "telebirr"


class Payout(IdTimestampMixin, Base):
    """Money an admin sends a merchant or courier by hand, for a period.

    ``requested`` reserves the amount (it can no longer be paid out twice);
    ``paid`` records the transfer (``method`` and its ``reference``, who and
    when) and writes the ledger entries; ``cancelled`` releases the amount.
    ``party_id`` is ``merchants.id`` or ``couriers.id`` as ``party_type`` says;
    it has no foreign key because it points at one of two tables.
    """

    __tablename__ = "payouts"
    __table_args__ = (
        CheckConstraint("amount_santim > 0", name="amount_santim_positive"),
        CheckConstraint("period_start <= period_end", name="period_ordered"),
        CheckConstraint(
            "(status = 'paid') = (paid_at IS NOT NULL AND paid_by_admin_id IS NOT NULL "
            "AND reference IS NOT NULL AND method IS NOT NULL)",
            name="paid_fields_when_paid",
        ),
        CheckConstraint(
            "(status = 'cancelled') = (cancelled_at IS NOT NULL)",
            name="cancelled_at_when_cancelled",
        ),
        Index("ix_payouts_party_type_party_id_status", "party_type", "party_id", "status"),
        Index("ix_payouts_status_created_at", "status", "created_at"),
    )

    party_type: Mapped[PayoutPartyType] = mapped_column(
        _pg_enum(PayoutPartyType, "payout_party_type")
    )
    party_id: Mapped[uuid.UUID]
    # Integer santim (1 ETB = 100 santim).
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    period_start: Mapped[date]
    period_end: Mapped[date]
    status: Mapped[PayoutStatus] = mapped_column(_pg_enum(PayoutStatus, "payout_status"))
    method: Mapped[PayoutMethod | None] = mapped_column(_pg_enum(PayoutMethod, "payout_method"))
    # The bank or Telebirr transaction reference of the transfer.
    reference: Mapped[str | None] = mapped_column(String(REFERENCE_MAX_LENGTH))
    note: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH))
    created_by_admin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    paid_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    paid_at: Mapped[datetime | None]
    cancelled_at: Mapped[datetime | None]


BONUS_REASON_MAX_LENGTH = 200


class CourierBonus(IdTimestampMixin, Base):
    """Extra money an admin gives a courier, all of it theirs.

    No commission or share is taken. The same transaction writes the ledger
    event ``courier_bonus:<id>`` (platform -amount, courier +amount, both
    ``adjustment``), so the bonus is in the courier's balance and is paid out
    with their next payout. Never edited or deleted: a mistake is corrected
    by a new entry, like everything in the ledger.
    """

    __tablename__ = "courier_bonuses"
    __table_args__ = (
        CheckConstraint("amount_santim > 0", name="amount_santim_positive"),
        Index("ix_courier_bonuses_courier_id_created_at", "courier_id", "created_at"),
    )

    courier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("couriers.id", ondelete="RESTRICT"))
    # Integer santim (1 ETB = 100 santim).
    amount_santim: Mapped[int] = mapped_column(BigInteger)
    # Shown to the courier, e.g. "Rainy day" or "Top courier of the week".
    reason: Mapped[str] = mapped_column(String(BONUS_REASON_MAX_LENGTH))
    granted_by_admin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )


BANK_NAME_MAX_LENGTH = 100
ACCOUNT_HOLDER_MAX_LENGTH = 200
ACCOUNT_NUMBER_MAX_LENGTH = 30


class PayoutAccount(IdTimestampMixin, Base):
    """Where finance sends a merchant's or courier's payouts; at most one each.

    Entered by the merchant's owner or the courier, required before they
    submit for review, changeable at any time. ``method`` says which fields
    are set: ``bank_transfer`` a bank name and account number, ``telebirr``
    a Telebirr phone (``+2519xxxxxxxx``). The account holder's name is always
    set. ``party_id`` is ``merchants.id`` or ``couriers.id`` as ``party_type``
    says (no foreign key, like ``payouts``).
    """

    __tablename__ = "payout_accounts"
    __table_args__ = (
        UniqueConstraint("party_type", "party_id"),
        CheckConstraint(
            "(method = 'bank_transfer' AND bank_name IS NOT NULL "
            "AND account_number IS NOT NULL AND telebirr_phone IS NULL) "
            "OR (method = 'telebirr' AND telebirr_phone IS NOT NULL "
            "AND bank_name IS NULL AND account_number IS NULL)",
            name="fields_match_method",
        ),
    )

    party_type: Mapped[PayoutPartyType] = mapped_column(
        _pg_enum(PayoutPartyType, "payout_party_type")
    )
    party_id: Mapped[uuid.UUID]
    method: Mapped[PayoutMethod] = mapped_column(_pg_enum(PayoutMethod, "payout_method"))
    account_holder_name: Mapped[str] = mapped_column(String(ACCOUNT_HOLDER_MAX_LENGTH))
    bank_name: Mapped[str | None] = mapped_column(String(BANK_NAME_MAX_LENGTH))
    # Never logged or audited in full.
    account_number: Mapped[str | None] = mapped_column(String(ACCOUNT_NUMBER_MAX_LENGTH))
    telebirr_phone: Mapped[str | None] = mapped_column(String(16))
