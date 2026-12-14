import datetime as dt
import uuid

from pydantic import BaseModel, Field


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
