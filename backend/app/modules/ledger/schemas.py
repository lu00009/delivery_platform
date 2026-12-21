import datetime as dt
import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.modules.parcels.models import ParcelSize, ParcelStatus


class EarningsTotalsOut(BaseModel):
    order_count: int = Field(description="Orders credited (delivered) in the period.")
    gross_santim: int = Field(
        description="Merchant: order subtotals. Courier: delivery earnings. Negative entries "
        "(none today) would reduce it."
    )
    commission_santim: int = Field(description="Platform commission charged (merchants only).")
    refunds_santim: int = Field(description="Earnings taken back by refunds (zero or negative).")
    adjustments_santim: int
    net_santim: int = Field(
        description="gross - commission + refunds + adjustments: what was earned."
    )
    payouts_santim: int = Field(description="Paid out in the period.")
    parcel_count: int = Field(
        default=0, description="Couriers: parcels credited (delivered, returned or paid on fail)."
    )
    parcel_santim: int = Field(
        default=0, description="Couriers: what those parcels earned (part of net_santim)."
    )
    cancellation_fee_santim: int = Field(
        default=0,
        description="Couriers: cancellation fees (late sender cancels, refusals), part of "
        "net_santim.",
    )


class EarningsDayOut(EarningsTotalsOut):
    date: dt.date = Field(description="Local day (Africa/Addis_Ababa).")


class EarningsOut(BaseModel):
    from_date: dt.date
    to_date: dt.date
    days: list[EarningsDayOut] = Field(description="Every day of the range, oldest first.")
    totals: EarningsTotalsOut
    pending_payout_santim: int = Field(
        description="Earned and not yet paid out (the ledger balance), at the time of the request."
    )
    requested_payout_santim: int = Field(
        description="Part of pending_payout_santim already in payouts an admin has requested."
    )


class MerchantEarningsOut(EarningsOut):
    merchant_id: uuid.UUID


class CourierEarningsOut(EarningsOut):
    courier_id: uuid.UUID


class CustomerBalanceOut(BaseModel):
    customer_id: uuid.UUID
    balance_santim: int = Field(
        description="Paid and neither delivered nor refunded (positive: owed to the customer)."
    )


class ParcelEarningKind(StrEnum):
    PARCEL = "parcel"  # delivered, returned, or paid although an admin failed it
    CANCELLATION_FEE = "cancellation_fee"  # a late sender cancel or a refusal at pickup


class CourierParcelEarningOut(BaseModel):
    """One credit of a courier for a parcel: its earning or a cancellation fee."""

    id: uuid.UUID = Field(description="The ledger entry.")
    parcel_id: uuid.UUID
    short_code: str
    kind: ParcelEarningKind
    outcome: ParcelStatus = Field(description="The parcel's status now.")
    size: ParcelSize
    amount_santim: int
    earned_at: datetime
