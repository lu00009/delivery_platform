import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.deliveries.models import ISSUE_NOTE_MAX_LENGTH, DeliveryIssueType
from app.modules.orders.models import DispatchStatus, OrderStatus
from app.modules.uploads.schemas import ObjectKey

IssueNote = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=ISSUE_NOTE_MAX_LENGTH)
]
OtpCode = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{4}$")]


class DeliveryMerchantOut(BaseModel):
    id: uuid.UUID
    name: str
    phone: str
    address_text: str
    latitude: float
    longitude: float


class DropOffOut(BaseModel):
    latitude: float
    longitude: float
    address_text: str
    landmark: str | None
    instructions: str | None


class DeliveryItemOut(BaseModel):
    product_name: str
    quantity: int
    options: list[str] = Field(description="Chosen option names.")
    note: str | None


class DeliveryOut(BaseModel):
    """An order as its assigned courier sees it."""

    order_id: uuid.UUID
    short_code: str = Field(examples=["AD-7K3Q9"])
    status: OrderStatus
    dispatch_status: DispatchStatus
    merchant: DeliveryMerchantOut
    drop_off: DropOffOut
    customer_phone: str | None = Field(
        description="The customer's contact phone, once the order is picked up."
    )
    items: list[DeliveryItemOut]
    delivery_distance_m: int
    courier_earning_santim: int
    prep_minutes: int
    arrived_at_merchant_at: datetime | None
    arrived_at_customer_at: datetime | None
    otp_attempts_left: int = Field(description="Wrong delivery codes allowed before the lock.")
    created_at: datetime
    updated_at: datetime


class DeliverIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    otp: OtpCode = Field(description="The 4-digit code the customer reads out.")


class IssueIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: DeliveryIssueType
    note: IssueNote | None = Field(default=None, description="Required with OTHER.")
    photo_key: ObjectKey | None = Field(
        default=None, description="A confirmed delivery_issue_photo upload of the caller."
    )

    @model_validator(mode="after")
    def _note_with_other(self) -> Self:
        if self.type == DeliveryIssueType.OTHER and self.note is None:
            raise ValueError("note is required when type is OTHER")
        return self


class IssueOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    type: DeliveryIssueType
    note: str | None
    photo_key: str | None
    created_at: datetime
