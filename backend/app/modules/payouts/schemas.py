import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.auth.schemas import OtpCode
from app.modules.payouts.models import (
    ACCOUNT_HOLDER_MAX_LENGTH,
    ACCOUNT_NUMBER_MAX_LENGTH,
    BANK_NAME_MAX_LENGTH,
    BONUS_REASON_MAX_LENGTH,
    NOTE_MAX_LENGTH,
    REFERENCE_MAX_LENGTH,
    PayoutAccountEvent,
    PayoutKind,
    PayoutMethod,
    PayoutPartyType,
    PayoutStatus,
)

# Generous: ETB 100 million.
MAX_PAYOUT_SANTIM = 10_000_000_000
# A bank balance: at most ETB 10 billion.
MAX_FUNDS_SANTIM = 1_000_000_000_000
# One bonus: at most ETB 10,000, a guard against a typo adding zeros.
MAX_BONUS_SANTIM = 1_000_000

ReferenceText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=REFERENCE_MAX_LENGTH)
]
NoteText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NOTE_MAX_LENGTH)
]


HolderName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=ACCOUNT_HOLDER_MAX_LENGTH),
]
BankName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=2, max_length=BANK_NAME_MAX_LENGTH)
]
AccountNumber = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=rf"^[0-9]{{6,{ACCOUNT_NUMBER_MAX_LENGTH}}}$"),
]
PhoneText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class PayoutAccountIn(BaseModel):
    """Where payouts go: a bank account or a Telebirr wallet. Replaces any earlier one."""

    model_config = ConfigDict(extra="forbid")

    method: PayoutMethod
    account_holder_name: HolderName = Field(
        description="The name the bank account or Telebirr wallet is registered to."
    )
    bank_name: BankName | None = Field(
        default=None,
        description="bank_transfer only, required for it.",
        examples=["Commercial Bank of Ethiopia"],
    )
    account_number: AccountNumber | None = Field(
        default=None,
        description="bank_transfer only, required for it: 6 to 30 digits, no spaces.",
    )
    telebirr_phone: PhoneText | None = Field(
        default=None,
        description=(
            "telebirr only, required for it: an Ethiopian mobile number, stored as "
            "+2519xxxxxxxx (422 INVALID_PHONE otherwise)."
        ),
    )

    @model_validator(mode="after")
    def _fields_match_method(self) -> Self:
        bank = {"bank_name": self.bank_name, "account_number": self.account_number}
        if self.method is PayoutMethod.BANK_TRANSFER:
            missing = [name for name, value in bank.items() if value is None]
            if missing:
                raise ValueError(f"bank_transfer needs {' and '.join(missing)}")
            if self.telebirr_phone is not None:
                raise ValueError("telebirr_phone is only for telebirr")
        else:
            if self.telebirr_phone is None:
                raise ValueError("telebirr needs telebirr_phone")
            if any(value is not None for value in bank.values()):
                raise ValueError("bank_name and account_number are only for bank_transfer")
        return self


class PayoutAccountChangeIn(PayoutAccountIn):
    otp_code: OtpCode | None = Field(
        default=None,
        description="The code from the account's ``/otp`` endpoint. Required once the courier "
        "or merchant was approved or has earned money (409 PAYOUT_OTP_REQUIRED).",
    )


class PayoutAccountOut(BaseModel):
    method: PayoutMethod
    account_holder_name: str
    bank_name: str | None
    account_number: str | None
    telebirr_phone: str | None
    updated_at: datetime = Field(description="When it was last entered or changed.")
    verified: bool = Field(
        description="The holder's name matches expected_name, or an admin accepted it. "
        "Withdrawals and the weekly payout need it."
    )
    expected_name: str = Field(description="The courier's name, or the merchant's business name.")
    withdrawals_blocked_until: datetime | None = Field(
        description="Set for 24 hours after a change; null when withdrawals are not paused."
    )


class PayoutOptionsOut(BaseModel):
    """What a payout account may be."""

    telebirr: bool = Field(description="False: money cannot be sent to Telebirr now.")
    banks: list[str] | None = Field(
        description="The banks to choose from, for bank_name. Null: any bank may be typed."
    )


class PayoutCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    party_type: PayoutPartyType
    party_id: uuid.UUID = Field(description="merchants.id or couriers.id, as party_type says.")
    amount_santim: int = Field(gt=0, le=MAX_PAYOUT_SANTIM)
    period_start: date
    period_end: date
    note: NoteText | None = None

    @model_validator(mode="after")
    def _period_ordered(self) -> Self:
        if self.period_start > self.period_end:
            raise ValueError("period_start must not be after period_end")
        return self


class PayoutMarkPaidIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    method: PayoutMethod
    reference: ReferenceText = Field(description="The bank or Telebirr transaction reference.")


class PayoutFailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: NoteText = Field(description="For finance; the payee is only told that it failed.")


class PayoutHistoryOut(BaseModel):
    from_status: PayoutStatus | None
    to_status: PayoutStatus
    by: str | None = Field(description="Who did it; null for the system.")
    note: str | None
    at: datetime


class PayoutOut(BaseModel):
    id: uuid.UUID
    party_type: PayoutPartyType
    party_id: uuid.UUID
    party_name: str | None = Field(
        default=None, description="The merchant's or courier's name; set in lists."
    )
    payout_account: PayoutAccountOut | None = Field(
        default=None,
        description="The party's payout account as it is now; set in lists and on the "
        "detail. Null if they have not entered one.",
    )
    kind: PayoutKind
    batch_id: uuid.UUID | None = Field(description="The weekly run it belongs to.")
    provider: str = Field(description="manual: finance sends the money. chapa: Chapa does.")
    provider_status: str | None = Field(
        description="An automatic provider's last word, such as pending, blocked or auth_needed; "
        "or low_balance, exceeds_balance (both wait), not_found or amount_mismatch."
    )
    amount_santim: int
    fee_santim: int = Field(description="Kept by the platform out of amount_santim.")
    send_santim: int = Field(description="What the party receives: amount - fee.")
    to_method: PayoutMethod | None = Field(
        description="Where to send this payout: the account when it was requested. Null for "
        "older payouts and parties without an account."
    )
    to_holder_name: str | None
    to_bank_name: str | None
    to_account: str | None = Field(description="Bank account number or Telebirr phone.")
    period_start: date
    period_end: date
    status: PayoutStatus
    method: PayoutMethod | None
    reference: str | None
    note: str | None
    created_by_admin_id: uuid.UUID | None = Field(description="Set for kind admin only.")
    paid_by_admin_id: uuid.UUID | None
    processing_at: datetime | None
    paid_at: datetime | None
    failed_at: datetime | None
    failure_reason: str | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime
    history: list[PayoutHistoryOut] | None = Field(
        default=None, description="Oldest first; set on the detail only."
    )


class CourierPayoutOut(BaseModel):
    """A payout as the courier it is for sees it."""

    id: uuid.UUID
    amount_santim: int
    period_start: date
    period_end: date
    status: PayoutStatus
    method: PayoutMethod | None
    reference: str | None = Field(description="The transfer's reference, once paid.")
    paid_at: datetime | None
    kind: PayoutKind
    fee_santim: int = Field(description="Taken out of amount_santim.")
    sent_to: str | None = Field(
        description="The account it goes to, number masked. Null for older payouts."
    )
    failed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime


class PartyBalanceOut(BaseModel):
    party_type: PayoutPartyType
    party_id: uuid.UUID
    name: str
    balance_santim: int = Field(description="What the platform owes the party (ledger balance).")
    requested_santim: int = Field(description="Reserved by payouts still requested.")
    available_santim: int = Field(description="balance - requested: what a new payout may take.")
    pending_santim: int = Field(
        description="Part of available_santim the party cannot withdraw yet: recent earnings, "
        "and orders under a complaint or refund."
    )
    payout_account: PayoutAccountOut | None = Field(
        description="Where to send the money; null if the party has not entered one."
    )


class MerchantPayoutOut(BaseModel):
    """A payout as the owner of the merchant it is for sees it."""

    id: uuid.UUID
    amount_santim: int
    period_start: date
    period_end: date
    status: PayoutStatus
    method: PayoutMethod | None
    reference: str | None = Field(description="The transfer's reference, once paid.")
    paid_at: datetime | None
    kind: PayoutKind
    fee_santim: int = Field(description="Taken out of amount_santim.")
    sent_to: str | None = Field(
        description="The account it goes to, number masked. Null for older payouts."
    )
    failed_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime


BonusReason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=BONUS_REASON_MAX_LENGTH)
]


class CourierBonusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_santim: int = Field(gt=0, le=MAX_BONUS_SANTIM, description="At most ETB 10,000.")
    reason: BonusReason = Field(
        description="Shown to the courier.", examples=["Top courier of the week"]
    )


class CourierBonusOut(BaseModel):
    """A bonus as the courier sees it."""

    id: uuid.UUID
    amount_santim: int
    reason: str
    created_at: datetime


class AdminCourierBonusOut(CourierBonusOut):
    courier_id: uuid.UUID
    granted_by_admin_id: uuid.UUID
    granted_by_name: str | None = Field(description="The admin's name, or email when unnamed.")


# ---------------------------------------------------------------------------
# Balances, withdrawals and the weekly payout, as the courier or owner sees them


class WithdrawIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    amount_santim: int = Field(gt=0, le=MAX_PAYOUT_SANTIM, examples=[50_000])


class PayoutPreferencesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    auto_weekly_payout: bool


class WithdrawalBlock(StrEnum):
    """Why nothing can be withdrawn now, whatever the amount."""

    NOT_ACTIVE = "not_active"
    NO_ACCOUNT = "no_account"
    ACCOUNT_UNVERIFIED = "account_unverified"
    ACCOUNT_CHANGED = "account_changed"
    DAILY_LIMIT = "daily_limit"
    BELOW_MINIMUM = "below_minimum"


class PayoutSummaryOut(BaseModel):
    """Everything the payout screen shows but the history."""

    available_santim: int = Field(description="What can be withdrawn. Never negative.")
    pending_santim: int = Field(
        description="Earned less than settlement_hold_days ago, or from an order under a "
        "complaint or refund."
    )
    requested_santim: int = Field(description="In payouts requested or being sent.")
    settlement_hold_days: int
    min_withdrawal_santim: int
    withdrawal_fee_santim: int = Field(description="Taken out of each withdrawal.")
    max_withdrawals_per_day: int
    withdrawals_left_today: int
    auto_weekly_payout: bool
    next_auto_payout_at: datetime | None = Field(description="Null when it is switched off.")
    payout_account: PayoutAccountOut | None
    account_change_needs_otp: bool
    blocked: WithdrawalBlock | None = Field(description="Null when a withdrawal is possible.")


# ---------------------------------------------------------------------------
# Finance


class PayoutBatchOut(BaseModel):
    id: uuid.UUID
    run_date: date = Field(description="The Monday it ran for.")
    finished_at: datetime | None = Field(description="Null while it runs.")
    payout_count: int
    total_santim: int
    open_count: int = Field(description="Still requested or being sent.")
    failed_count: int


class NameApprovalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: NoteText = Field(examples=["Licence shows the owner's name"])


class PayoutAccountChangeOut(BaseModel):
    id: uuid.UUID
    party_type: PayoutPartyType
    party_id: uuid.UUID
    party_name: str | None
    event: PayoutAccountEvent
    before: str | None = Field(description="The account before, its number masked.")
    after: str
    reason: str | None
    by: str | None = Field(description="The name, or masked phone, of who did it.")
    created_at: datetime


class FundsReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    balance_santim: int = Field(
        ge=0, le=MAX_FUNDS_SANTIM, description="What is in the platform's bank account now."
    )
    note: NoteText | None = None


class FundsCheckOut(BaseModel):
    open_count: int = Field(description="Payouts requested or being sent.")
    open_santim: int = Field(description="What they need, fees left out.")
    bank_balance_santim: int | None = Field(description="As last reported; null if never.")
    reported_at: datetime | None
    reported_by: str | None
    paid_since_santim: int = Field(description="Payouts paid since that report.")
    shortfall_santim: int | None = Field(
        description="How much is missing: open - (reported - paid since). 0 when it is enough; "
        "null without a report."
    )
