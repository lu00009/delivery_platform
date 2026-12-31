import uuid
from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.payments.models import PaymentProviderName, PaymentStatus, RefundStatus


class ReturnTo(StrEnum):
    """Where the customer goes after paying."""

    WEB = "web"
    APP = "app"


class PaymentInitiateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkout_group_id: uuid.UUID | None = Field(
        default=None, description="From POST /checkout/place. Give this or parcel_id."
    )
    parcel_id: uuid.UUID | None = Field(
        default=None, description="A parcel of yours in pending_payment (AdamaGo Send)."
    )
    return_to: ReturnTo = Field(
        default=ReturnTo.WEB,
        description="web: the provider sends the customer to the website's return page. app: the "
        "customer stays on the provider's receipt and closes it to be back in the app. An "
        "attempt that is already open keeps its own.",
    )

    @model_validator(mode="after")
    def _one_target(self) -> Self:
        if (self.checkout_group_id is None) == (self.parcel_id is None):
            raise ValueError("give exactly one of checkout_group_id and parcel_id")
        return self


class PaymentInitiateOut(BaseModel):
    payment_id: uuid.UUID
    checkout_group_id: uuid.UUID | None = Field(description="Null for a parcel payment.")
    parcel_id: uuid.UUID | None = Field(default=None, description="Null for a checkout payment.")
    provider: PaymentProviderName
    tx_ref: str
    status: PaymentStatus
    amount_santim: int
    currency: str
    checkout_url: str = Field(
        description="Open in a browser. Afterwards poll GET /payments/{id}/status: "
        "returning from the checkout page proves nothing."
    )


class PaymentStatusOut(BaseModel):
    payment_id: uuid.UUID
    checkout_group_id: uuid.UUID | None = Field(description="Null for a parcel payment.")
    parcel_id: uuid.UUID | None = Field(default=None, description="Null for a checkout payment.")
    provider: PaymentProviderName
    status: PaymentStatus
    is_final: bool = Field(description="True once the status will not change by itself.")
    amount_santim: int
    currency: str
    paid_at: datetime | None
    updated_at: datetime


class WebhookAckOut(BaseModel):
    received: bool = True


class RefundOut(BaseModel):
    id: uuid.UUID
    payment_id: uuid.UUID
    order_id: uuid.UUID | None
    parcel_id: uuid.UUID | None = None
    amount_santim: int
    reason: str
    status: RefundStatus
    provider_reference: str | None
    provider_status: str | None = Field(
        default=None,
        description="The provider's own status, e.g. Chapa's pending, success or failed.",
    )
    failure_reason: str | None
    processed_at: datetime | None
    created_at: datetime


class RefundMarkProcessedIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider_reference: str = Field(
        min_length=1,
        max_length=128,
        description="The provider's or bank's reference for the money sent back.",
        examples=["CHAPA-RF-12345"],
    )
    note: str = Field(
        min_length=1, max_length=500, description="How it was refunded; kept in the audit log."
    )


class AdminPaymentOut(BaseModel):
    id: uuid.UUID
    checkout_group_id: uuid.UUID
    customer_id: uuid.UUID
    customer_name: str | None
    order_short_codes: list[str] = Field(description="The checkout's orders.")
    provider: PaymentProviderName
    status: PaymentStatus
    tx_ref: str
    provider_reference: str | None
    amount_santim: int
    refunded_santim: int = Field(description="Refunds that did not fail.")
    amount_mismatch: bool
    failure_reason: str | None
    paid_at: datetime | None
    created_at: datetime
