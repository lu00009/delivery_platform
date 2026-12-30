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
PROVIDER_MAX_LENGTH = 20
TRANSFER_REFERENCE_MAX_LENGTH = 20
PROVIDER_STATUS_MAX_LENGTH = 32
BANK_NAME_MAX_LENGTH = 100
ACCOUNT_HOLDER_MAX_LENGTH = 200
ACCOUNT_NUMBER_MAX_LENGTH = 30


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class PayoutPartyType(StrEnum):
    MERCHANT = "merchant"
    COURIER = "courier"


class PayoutStatus(StrEnum):
    """requested -> processing -> paid | failed; requested -> paid | failed | cancelled."""

    REQUESTED = "requested"
    PAID = "paid"
    CANCELLED = "cancelled"
    # Being sent: by finance, or by the payout provider.
    PROCESSING = "processing"
    # Not sent: the amount is back in the party's balance.
    FAILED = "failed"


# Their amount is reserved.
OPEN_PAYOUT_STATUSES = (PayoutStatus.REQUESTED, PayoutStatus.PROCESSING)


class PayoutKind(StrEnum):
    """Who asked for the payout."""

    ADMIN = "admin"
    ON_DEMAND = "on_demand"  # the courier or the merchant's owner
    WEEKLY = "weekly"  # the automatic weekly payout


class PayoutProviderName(StrEnum):
    MANUAL = "manual"  # finance sends the money and records the reference
    CHAPA = "chapa"  # Chapa sends it from our Chapa balance


class PayoutMethod(StrEnum):
    """How the money is sent."""

    BANK_TRANSFER = "bank_transfer"
    TELEBIRR = "telebirr"


class PayoutBatch(IdTimestampMixin, Base):
    """One run of the automatic weekly payout; at most one per Monday."""

    __tablename__ = "payout_batches"

    # The Monday it ran for (Africa/Addis_Ababa).
    run_date: Mapped[date] = mapped_column(unique=True)
    # Null while it runs, or if it was interrupted (a rerun continues it).
    finished_at: Mapped[datetime | None]


class Payout(IdTimestampMixin, Base):
    """Money sent to a merchant or courier.

    ``requested`` reserves the amount in the ledger (it can no longer be paid
    out twice); ``paid`` records the transfer (``method`` and its
    ``reference``, who and when) and writes the payout's ledger entries;
    ``failed`` and ``cancelled`` give the amount back. The party receives
    ``amount_santim - fee_santim``. ``party_id`` is ``merchants.id`` or
    ``couriers.id`` as ``party_type`` says; it has no foreign key because it
    points at one of two tables.

    The ``to_*`` columns are the payout account as it was when the payout was
    requested, so changing the account never redirects a payout already
    requested. Null for payouts older than the columns, and for an admin's
    payout to a party without an account.
    """

    __tablename__ = "payouts"
    __table_args__ = (
        CheckConstraint("amount_santim > 0", name="amount_santim_positive"),
        CheckConstraint("period_start <= period_end", name="period_ordered"),
        CheckConstraint(
            "fee_santim >= 0 AND fee_santim < amount_santim", name="fee_santim_below_amount"
        ),
        CheckConstraint(
            "(status = 'paid') = (paid_at IS NOT NULL "
            "AND reference IS NOT NULL AND method IS NOT NULL)",
            name="paid_fields_when_paid",
        ),
        CheckConstraint(
            "(status = 'cancelled') = (cancelled_at IS NOT NULL)",
            name="cancelled_at_when_cancelled",
        ),
        # Text: the migration adding 'failed' cannot use the new enum value.
        CheckConstraint(
            "(status::text = 'failed') = (failed_at IS NOT NULL AND failure_reason IS NOT NULL)",
            name="failed_fields_when_failed",
        ),
        CheckConstraint(
            "(kind = 'admin') = (created_by_admin_id IS NOT NULL)", name="admin_when_admin_kind"
        ),
        CheckConstraint("(kind = 'weekly') = (batch_id IS NOT NULL)", name="batch_when_weekly"),
        # One weekly payout per party and batch, however often the job runs.
        UniqueConstraint("batch_id", "party_type", "party_id"),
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
    # Set for kind ``admin`` only.
    created_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    # Null when a payout provider confirmed the transfer.
    paid_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    paid_at: Mapped[datetime | None]
    cancelled_at: Mapped[datetime | None]
    kind: Mapped[PayoutKind] = mapped_column(
        _pg_enum(PayoutKind, "payout_kind"),
        default=PayoutKind.ADMIN,
        server_default=PayoutKind.ADMIN.value,
    )
    batch_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("payout_batches.id", ondelete="RESTRICT")
    )
    # Integer santim, kept by the platform out of ``amount_santim``.
    fee_santim: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    # A PayoutProviderName value; a string so a new provider needs no migration.
    provider: Mapped[str] = mapped_column(
        String(PROVIDER_MAX_LENGTH),
        default=PayoutProviderName.MANUAL.value,
        server_default=PayoutProviderName.MANUAL.value,
    )
    # Our reference at an automatic provider; set just before it is asked to send.
    transfer_reference: Mapped[str | None] = mapped_column(
        String(TRANSFER_REFERENCE_MAX_LENGTH), unique=True
    )
    # The provider's last word, or ours (``low_balance``, ``not_found``, ...), for finance.
    provider_status: Mapped[str | None] = mapped_column(String(PROVIDER_STATUS_MAX_LENGTH))
    processing_at: Mapped[datetime | None]
    failed_at: Mapped[datetime | None]
    # Shown to finance; the party only sees that it failed.
    failure_reason: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH))
    to_method: Mapped[PayoutMethod | None] = mapped_column(_pg_enum(PayoutMethod, "payout_method"))
    to_holder_name: Mapped[str | None] = mapped_column(String(ACCOUNT_HOLDER_MAX_LENGTH))
    to_bank_name: Mapped[str | None] = mapped_column(String(BANK_NAME_MAX_LENGTH))
    # The bank account number or the Telebirr phone. Never logged in full.
    to_account: Mapped[str | None] = mapped_column(String(ACCOUNT_NUMBER_MAX_LENGTH))


class PayoutStatusHistory(IdTimestampMixin, Base):
    """Every status a payout went through. Only ever inserted."""

    __tablename__ = "payout_status_history"
    __table_args__ = (Index("ix_payout_status_history_payout_id", "payout_id", "created_at"),)

    payout_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("payouts.id", ondelete="RESTRICT"))
    from_status: Mapped[PayoutStatus | None] = mapped_column(
        _pg_enum(PayoutStatus, "payout_status")
    )
    to_status: Mapped[PayoutStatus] = mapped_column(_pg_enum(PayoutStatus, "payout_status"))
    # Who did it; null for the system (the weekly job, a payout provider).
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    note: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH))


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


class PayoutAccount(IdTimestampMixin, Base):
    """Where finance sends a merchant's or courier's payouts; at most one each.

    Entered by the merchant's owner or the courier, required before they
    submit for review. Once the party is approved or has earned money, every
    change needs an OTP and stops withdrawals for 24 hours
    (``withdrawals_blocked_until``). Money is only sent on request or weekly
    when the holder's name matches the party's, or an admin accepted the name
    (``name_approved_*``, cleared by every change). ``method`` says which fields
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
    withdrawals_blocked_until: Mapped[datetime | None]
    name_approved_at: Mapped[datetime | None]
    name_approved_by_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    name_approval_reason: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH))


class PayoutAccountEvent(StrEnum):
    ADDED = "added"
    CHANGED = "changed"
    NAME_APPROVED = "name_approved"


# "telebirr +2519******12, Abebe Kebede" or "Awash Bank ******6789, Abebe Kebede".
ACCOUNT_TEXT_MAX_LENGTH = 350


class PayoutAccountChange(IdTimestampMixin, Base):
    """The payout accounts' change log, for finance. Only ever inserted.

    ``before`` and ``after`` describe the account with its number masked.
    """

    __tablename__ = "payout_account_changes"
    __table_args__ = (
        Index("ix_payout_account_changes_created_at", "created_at"),
        Index("ix_payout_account_changes_party", "party_type", "party_id", "created_at"),
    )

    party_type: Mapped[PayoutPartyType] = mapped_column(
        _pg_enum(PayoutPartyType, "payout_party_type")
    )
    party_id: Mapped[uuid.UUID]
    event: Mapped[PayoutAccountEvent] = mapped_column(
        _pg_enum(PayoutAccountEvent, "payout_account_event")
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    before: Mapped[str | None] = mapped_column(String(ACCOUNT_TEXT_MAX_LENGTH))
    after: Mapped[str] = mapped_column(String(ACCOUNT_TEXT_MAX_LENGTH))
    # Why an admin accepted the holder's name.
    reason: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH))


class PlatformFundsReport(IdTimestampMixin, Base):
    """What finance says is in the platform's bank account, for the funds check.

    Only ever inserted; the latest one counts.
    """

    __tablename__ = "platform_funds_reports"
    __table_args__ = (
        CheckConstraint("balance_santim >= 0", name="balance_santim_non_negative"),
        Index("ix_platform_funds_reports_created_at", "created_at"),
    )

    # Integer santim (1 ETB = 100 santim).
    balance_santim: Mapped[int] = mapped_column(BigInteger)
    note: Mapped[str | None] = mapped_column(String(NOTE_MAX_LENGTH))
    reported_by_admin_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
