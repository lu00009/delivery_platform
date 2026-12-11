import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.checkout.schemas import OrderOut
from app.modules.orders.models import (
    CANCEL_REASON_MAX_LENGTH,
    ActorRole,
    DispatchStatus,
    OrderStatus,
)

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


class OrderDetailOut(OrderOut):
    dispatch_status: DispatchStatus = Field(
        description="The courier search, which runs while the merchant prepares the order."
    )
    cancel_reason: str | None = Field(
        description="Set when the order is cancelled, rejected or failed."
    )
    updated_at: datetime
    history: list[StatusChangeOut] = Field(description="Every status change, oldest first.")
