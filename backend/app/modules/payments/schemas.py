import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.payments.models import PaymentProviderName, PaymentStatus, RefundStatus


class PaymentInitiateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    checkout_group_id: uuid.UUID = Field(description="From POST /checkout/place.")


class PaymentInitiateOut(BaseModel):
    payment_id: uuid.UUID
    checkout_group_id: uuid.UUID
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
    checkout_group_id: uuid.UUID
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
    amount_santim: int
    reason: str
    status: RefundStatus
    provider_reference: str | None
    failure_reason: str | None
    processed_at: datetime | None
    created_at: datetime
