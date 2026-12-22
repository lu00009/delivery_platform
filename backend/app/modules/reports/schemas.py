"""Report rows. Money is integer santim; days are Africa/Addis_Ababa days."""

import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.orders.models import ActorRole, OrderStatus
from app.modules.payouts.models import PayoutPartyType
from app.modules.reports.models import ExportStatus, ReportKind


class Granularity(StrEnum):
    DAY = "day"
    WEEK = "week"  # weeks start on Monday
    MONTH = "month"


class ReportRange(BaseModel):
    from_date: date
    to_date: date


# ---------------------------------------------------------------------------
# Sales


class SalesRowOut(BaseModel):
    period_start: date = Field(
        description="First day of the bucket; the first and last buckets may be partial."
    )
    paid_orders: int = Field(description="Orders placed in the period whose payment succeeded.")
    delivered_orders: int
    cancelled_orders: int = Field(description="Paid orders cancelled, rejected or failed.")
    gmv_santim: int = Field(description="Item subtotal of delivered orders.")
    delivery_fee_santim: int
    service_fee_santim: int
    discount_santim: int
    total_santim: int = Field(description="What customers paid for delivered orders.")
    commission_santim: int
    courier_earning_santim: int


class ParcelsRowOut(BaseModel):
    period_start: date = Field(description="First local day of the bucket.")
    paid_parcels: int = Field(description="Parcels created in the period whose payment succeeded.")
    delivered_parcels: int
    returned_parcels: int = Field(description="Brought back to the sender.")
    cancelled_parcels: int = Field(description="Paid, then cancelled by the sender.")
    refused_parcels: int = Field(description="Refused by the courier at pickup.")
    failed_parcels: int = Field(description="Paid, then failed by an admin.")
    revenue_santim: int = Field(description="What senders paid for delivered and returned ones.")
    commission_santim: int = Field(description="The platform's share of that revenue.")
    courier_earning_santim: int = Field(description="The couriers' share of that revenue.")
    cancellation_fee_santim: int = Field(
        description="Kept by couriers after late cancels and refusals."
    )


class ParcelsReportOut(ReportRange):
    granularity: Granularity
    rows: list[ParcelsRowOut] = Field(description="One per bucket, oldest first, empty ones too.")
    totals: ParcelsRowOut = Field(description="period_start is from_date.")


class SalesReportOut(ReportRange):
    granularity: Granularity
    rows: list[SalesRowOut] = Field(description="One per bucket, oldest first, empty ones too.")
    totals: SalesRowOut = Field(description="period_start is from_date.")


# ---------------------------------------------------------------------------
# Merchants and couriers


class MerchantPerformanceOut(BaseModel):
    merchant_id: uuid.UUID
    merchant_name: str
    paid_orders: int
    delivered_orders: int
    rejected_orders: int
    cancelled_orders: int
    failed_orders: int
    gmv_santim: int
    commission_santim: int
    average_order_santim: int = Field(description="Delivered total / delivered orders, rounded.")


class MerchantsReportOut(ReportRange):
    rows: list[MerchantPerformanceOut] = Field(description="Largest GMV first.")


class CourierPerformanceOut(BaseModel):
    courier_id: uuid.UUID
    courier_name: str
    offers: int = Field(description="Offers made to the courier in the period.")
    offers_accepted: int
    offers_declined: int
    offers_expired: int
    delivered_orders: int
    failed_orders: int
    earnings_santim: int = Field(description="courier_earning of delivered orders.")
    average_delivery_minutes: float | None = Field(
        description="Pickup to delivery, delivered orders only."
    )


class CouriersReportOut(ReportRange):
    rows: list[CourierPerformanceOut] = Field(description="Most deliveries first.")


# ---------------------------------------------------------------------------
# Cancellations


class CancellationRowOut(BaseModel):
    status: OrderStatus = Field(description="cancelled, rejected or failed.")
    actor_role: ActorRole = Field(description="Who ended the order.")
    reason_code: str | None = Field(
        description="The code (e.g. OUT_OF_STOCK, PAYMENT_TIMEOUT); null for a reason "
        "written in words by a customer or an admin."
    )
    paid: bool = Field(description="Whether the customer had paid.")
    orders: int
    total_santim: int = Field(description="Order totals affected.")


class CancellationsReportOut(ReportRange):
    rows: list[CancellationRowOut] = Field(description="Most orders first.")
    total_orders: int


# ---------------------------------------------------------------------------
# Commission and settlement (from the ledger, by entry date)


class CommissionRowOut(BaseModel):
    merchant_id: uuid.UUID
    merchant_name: str
    orders: int = Field(description="Orders whose commission was booked in the period.")
    gmv_santim: int = Field(description="Their item subtotal.")
    commission_santim: int
    effective_rate_bps: int = Field(description="commission / gmv in basis points.")


class CommissionReportOut(ReportRange):
    rows: list[CommissionRowOut] = Field(description="Largest commission first.")
    totals: CommissionRowOut = Field(description="merchant_id is the nil UUID.")


class SettlementRowOut(BaseModel):
    party_type: PayoutPartyType
    party_id: uuid.UUID
    name: str
    opening_balance_santim: int = Field(description="Owed before from_date.")
    earned_santim: int = Field(description="Order payments, commission and courier fees.")
    refunds_santim: int = Field(description="Reversed by refunds (negative).")
    adjustments_santim: int
    payouts_santim: int = Field(description="Paid out (negative).")
    closing_balance_santim: int = Field(description="Owed at the end of to_date.")


class SettlementReportOut(ReportRange):
    party_type: PayoutPartyType
    rows: list[SettlementRowOut] = Field(description="Largest closing balance first.")


# ---------------------------------------------------------------------------
# Exports


class ExportCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report: ReportKind
    from_date: date
    to_date: date
    granularity: Granularity | None = Field(default=None, description="sales only; default day.")
    party_type: PayoutPartyType | None = Field(
        default=None, description="settlement only; required there."
    )

    @model_validator(mode="after")
    def _options_match_report(self) -> Self:
        if self.granularity is not None and self.report != ReportKind.SALES:
            raise ValueError("granularity is only for the sales report")
        if (self.party_type is not None) != (self.report == ReportKind.SETTLEMENT):
            raise ValueError("party_type is required for settlement and only there")
        return self


class ExportOut(BaseModel):
    id: uuid.UUID
    report: ReportKind
    params: dict[str, str]
    status: ExportStatus
    row_count: int | None
    error: str | None
    download_url: str | None = Field(description="Presigned, set when ready.")
    download_url_expires_in: int | None
    created_at: datetime
    finished_at: datetime | None
