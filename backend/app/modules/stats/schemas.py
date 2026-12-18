from datetime import date, datetime

from pydantic import BaseModel, Field

from app.modules.orders.models import OrderStatus


class StatusCount(BaseModel):
    status: OrderStatus
    count: int


class OverviewOut(BaseModel):
    """Platform totals now, and today's activity (``day``, Africa/Addis_Ababa)."""

    generated_at: datetime = Field(description="When these numbers were computed (cached 30 s).")
    day: date = Field(description="Today in Africa/Addis_Ababa.")
    customers_total: int = Field(description="Customer accounts that are not deleted.")
    merchants_approved: int
    couriers_approved: int
    couriers_online: int = Field(description="Approved couriers online right now.")
    orders_today: int = Field(description="Orders placed today.")
    orders_today_by_status: list[StatusCount] = Field(
        description="Orders placed today by their current status; every status is listed."
    )
    deliveries_completed_today: int = Field(description="Orders delivered today.")
    orders_cancelled_today: int = Field(description="Orders cancelled today.")
    sales_today_santim: int = Field(description="Total paid for the orders delivered today.")
    platform_earnings_today_santim: int = Field(
        description="Net change of the platform's ledger account today: commission and fees "
        "minus courier shares, discounts, refunds and adjustments."
    )
    orders_needing_attention: int = Field(description="Orders flagged for an admin, any day.")
