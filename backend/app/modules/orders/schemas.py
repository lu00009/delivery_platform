import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.checkout.schemas import OrderItemOut, OrderOut
from app.modules.couriers.models import VehicleType
from app.modules.orders.models import (
    CANCEL_REASON_MAX_LENGTH,
    ActorRole,
    DispatchStatus,
    OrderStatus,
    PaymentMethod,
    SettlementChoice,
)
from app.modules.payments.models import PaymentProviderName, PaymentStatus
from app.modules.reviews.models import ReviewTarget

ReasonText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=CANCEL_REASON_MAX_LENGTH),
]


class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: ReasonText = Field(description="Why the customer cancels; shown to the merchant.")


class OrderSummaryOut(BaseModel):
    id: uuid.UUID
    short_code: str = Field(examples=["AD-7K3Q9"])
    merchant_id: uuid.UUID
    merchant_name: str
    status: OrderStatus
    item_count: int = Field(description="Sum of the line quantities.")
    total_santim: int
    created_at: datetime
    updated_at: datetime


class StatusChangeOut(BaseModel):
    from_status: OrderStatus | None = Field(description="Null for the order's creation.")
    to_status: OrderStatus
    actor_role: ActorRole
    reason: str | None
    created_at: datetime


class OrderCourierOut(BaseModel):
    """The courier delivering the order, as the customer sees them."""

    full_name: str
    vehicle_type: VehicleType
    rating_avg: Decimal | None = Field(description="Null until the courier's first rating.")
    rating_count: int
    phone: str | None = Field(
        description="The courier's phone, to call them; only while the order is "
        "courier_assigned, picked_up or on_the_way.",
        examples=["+251911234567"],
    )
    latitude: float | None = Field(
        description="The courier's last known position; only while picked_up or on_the_way."
    )
    longitude: float | None
    location_at: datetime | None = Field(description="When that position was recorded.")


class OrderPaymentOut(BaseModel):
    """The payment of the order's checkout (shared by every order of a multi-merchant checkout)."""

    method: PaymentMethod
    provider: PaymentProviderName | None = Field(description="Null before any payment attempt.")
    status: PaymentStatus | None = Field(description="Null before any payment attempt.")
    reference: str | None = Field(
        description="The provider's transaction reference, else our tx_ref; for receipts "
        "and support.",
        examples=["DP-0193f1c2a7b84c4e"],
    )
    amount_santim: int | None = Field(description="What the checkout's payment was for.")
    paid_at: datetime | None


class OrderDetailOut(OrderOut):
    dispatch_status: DispatchStatus = Field(
        description="The courier search, which runs while the merchant prepares the order."
    )
    delivery_otp: str | None = Field(
        default=None,
        description="The 4-digit code to give the courier at the door; only while the order "
        "is picked_up or on_the_way.",
        examples=["4821"],
    )
    cancel_reason: str | None = Field(
        description="Set when the order is cancelled, rejected or failed."
    )
    updated_at: datetime
    history: list[StatusChangeOut] = Field(description="Every status change, oldest first.")
    can_cancel: bool = Field(
        default=False,
        description="Whether POST /orders/{id}/cancel is allowed now (before the merchant "
        "accepts).",
    )
    prep_ready_at: datetime | None = Field(
        default=None,
        description="When the merchant expects the order to be ready: acceptance time plus "
        "the preparation estimate. Null until accepted.",
    )
    courier: OrderCourierOut | None = Field(
        default=None, description="Null until dispatch assigns a courier."
    )
    payment: OrderPaymentOut | None = Field(default=None)
    reviewed_targets: list[ReviewTarget] = Field(
        default_factory=list, description="What the customer has already rated for this order."
    )


# ---------------------------------------------------------------------------
# Merchant side

PREP_MINUTES_RANGE = (5, 120)


class RejectReasonCode(StrEnum):
    """Why a merchant rejects an order; stored as the order's ``cancel_reason``."""

    OUT_OF_STOCK = "OUT_OF_STOCK"
    CLOSING = "CLOSING"
    TOO_BUSY = "TOO_BUSY"
    OTHER = "OTHER"


class MerchantAcceptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prep_minutes: int = Field(
        ge=PREP_MINUTES_RANGE[0],
        le=PREP_MINUTES_RANGE[1],
        description="How long the order will take to prepare; replaces the default estimate.",
    )


class MerchantRejectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason_code: RejectReasonCode
    note: ReasonText | None = Field(
        default=None, description="Free text for the record; required with OTHER."
    )

    @model_validator(mode="after")
    def _note_with_other(self) -> Self:
        if self.reason_code == RejectReasonCode.OTHER and self.note is None:
            raise ValueError("note is required when reason_code is OTHER")
        return self


class MerchantOrderSummaryOut(BaseModel):
    id: uuid.UUID
    short_code: str = Field(examples=["AD-7K3Q9"])
    status: OrderStatus
    dispatch_status: DispatchStatus
    item_count: int = Field(description="Sum of the line quantities.")
    subtotal_santim: int
    total_santim: int
    prep_minutes: int
    created_at: datetime
    accepted_at: datetime | None
    accept_deadline_at: datetime | None = Field(
        description="While payment_confirmed: when the order is rejected automatically "
        "(MERCHANT_TIMEOUT) unless accepted or rejected first. Null in every other status."
    )
    updated_at: datetime


class MerchantDeliveryAddressOut(BaseModel):
    latitude: float
    longitude: float
    address_text: str
    landmark: str | None
    instructions: str | None


class MerchantOrderDetailOut(BaseModel):
    id: uuid.UUID
    short_code: str = Field(examples=["AD-7K3Q9"])
    merchant_id: uuid.UUID
    status: OrderStatus
    dispatch_status: DispatchStatus
    cancel_reason: str | None = Field(
        description="Set when the order is cancelled, rejected or failed; a reason code for "
        "rejections (OUT_OF_STOCK, CLOSING, TOO_BUSY, OTHER, MERCHANT_TIMEOUT)."
    )
    customer_phone_masked: str = Field(examples=["+2519******12"])
    delivery_address: MerchantDeliveryAddressOut | None = Field(
        description="Null until the merchant has accepted the order."
    )
    distance_m: int
    prep_minutes: int
    subtotal_santim: int
    commission_santim: int
    total_santim: int
    items: list[OrderItemOut]
    created_at: datetime
    accepted_at: datetime | None
    accept_deadline_at: datetime | None = Field(
        description="While payment_confirmed: when the order is rejected automatically "
        "(MERCHANT_TIMEOUT) unless accepted or rejected first. Null in every other status."
    )
    updated_at: datetime
    history: list[StatusChangeOut] = Field(description="Every status change, oldest first.")


# ---------------------------------------------------------------------------
# Admin side


class RefundChoice(StrEnum):
    FULL = "full"
    PARTIAL = "partial"
    NONE = "none"


class SettlementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    choice: SettlementChoice = Field(
        description="retain_platform: the platform keeps what was not refunded. "
        "compensate_merchant: the merchant earns subtotal minus commission, the courier "
        "its fee if the order was picked up."
    )
    reason: ReasonText = Field(description="Why; stored on the order and in the audit log.")


class AdminFailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: ReasonText
    settlement: SettlementIn | None = Field(
        default=None,
        description="Required when the customer has paid money for the order that is not "
        "refunded (422 SETTLEMENT_REQUIRED otherwise).",
    )


class AdminCancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: ReasonText
    refund: RefundChoice
    amount_santim: int | None = Field(
        default=None,
        gt=0,
        description="Required with partial (less than the order total); not allowed otherwise.",
    )
    settlement: SettlementIn | None = Field(
        default=None,
        description="Required with partial or none when the customer has paid for the order "
        "(422 SETTLEMENT_REQUIRED otherwise).",
    )

    @model_validator(mode="after")
    def _amount_with_partial(self) -> Self:
        if (self.refund == RefundChoice.PARTIAL) != (self.amount_santim is not None):
            raise ValueError("amount_santim is required with refund=partial and only then")
        return self


class AdminUnlockOtpIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: ReasonText = Field(description="Why the code is unlocked; kept in the audit log.")


class AttentionCategory(StrEnum):
    """Why an order is in the admin's attention queue, grouped from ``needs_attention_reason``."""

    NO_COURIER = "no_courier"
    DELIVERY_ISSUE = "delivery_issue"
    OTP_LOCKED = "otp_locked"
    PAYMENT_MISMATCH = "payment_mismatch"
    OTHER = "other"


class AdminOrderOut(BaseModel):
    id: uuid.UUID
    short_code: str = Field(examples=["AD-7K3Q9"])
    status: OrderStatus
    dispatch_status: DispatchStatus
    courier_id: uuid.UUID | None
    needs_attention: bool
    needs_attention_reason: str | None
    needs_attention_at: datetime | None
    cancel_reason: str | None
    total_santim: int
    refund_santim: int | None = Field(
        default=None, description="What this action refunded, if anything."
    )
    settlement: SettlementChoice | None = Field(
        default=None, description="How money not refunded on cancel or fail was settled."
    )
    settlement_reason: str | None = None
    updated_at: datetime


class AdminOrderSummaryOut(AdminOrderOut):
    """An order in the admin list."""

    merchant_id: uuid.UUID
    merchant_name: str
    customer_id: uuid.UUID
    attention: AttentionCategory | None = Field(
        description="Why it needs attention (null when it does not); "
        "needs_attention_reason has the detail, e.g. the delivery issue type."
    )
    created_at: datetime
