import uuid
from datetime import date, datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.payouts.models import (
    ACCOUNT_HOLDER_MAX_LENGTH,
    ACCOUNT_NUMBER_MAX_LENGTH,
    BANK_NAME_MAX_LENGTH,
    BONUS_REASON_MAX_LENGTH,
    NOTE_MAX_LENGTH,
    REFERENCE_MAX_LENGTH,
    PayoutMethod,
    PayoutPartyType,
    PayoutStatus,
)

# Generous: ETB 100 million.
MAX_PAYOUT_SANTIM = 10_000_000_000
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


class PayoutAccountOut(BaseModel):
    method: PayoutMethod
    account_holder_name: str
    bank_name: str | None
    account_number: str | None
    telebirr_phone: str | None
    updated_at: datetime = Field(description="When it was last entered or changed.")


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


class PayoutOut(BaseModel):
    id: uuid.UUID
    party_type: PayoutPartyType
    party_id: uuid.UUID
    party_name: str | None = Field(
        default=None, description="The merchant's or courier's name; set in lists."
    )
    payout_account: PayoutAccountOut | None = Field(
        default=None,
        description="Where to send the money, as the party entered it; set in lists and "
        "on the detail. Null if they have not entered one.",
    )
    amount_santim: int
    period_start: date
    period_end: date
    status: PayoutStatus
    method: PayoutMethod | None
    reference: str | None
    note: str | None
    created_by_admin_id: uuid.UUID
    paid_by_admin_id: uuid.UUID | None
    paid_at: datetime | None
    cancelled_at: datetime | None
    created_at: datetime
    updated_at: datetime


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
    cancelled_at: datetime | None
    created_at: datetime


class PartyBalanceOut(BaseModel):
    party_type: PayoutPartyType
    party_id: uuid.UUID
    name: str
    balance_santim: int = Field(description="What the platform owes the party (ledger balance).")
    requested_santim: int = Field(description="Reserved by payouts still requested.")
    available_santim: int = Field(description="balance - requested: what a new payout may take.")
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
