import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

from app.modules.couriers.models import CourierStatus
from app.modules.dispatch.models import DECLINE_REASON_MAX_LENGTH, OfferStatus

DeclineReason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=DECLINE_REASON_MAX_LENGTH),
]


class CourierShiftOut(BaseModel):
    status: CourierStatus
    is_online: bool
    last_location_at: datetime | None
    dispatchable: bool = Field(
        description="Online with a location from the last 2 minutes: new offers can reach them."
    )
    active_order_id: uuid.UUID | None = Field(description="The delivery the courier is on, if any.")


class LocationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lat: float = Field(ge=-90, le=90, allow_inf_nan=False, examples=[8.5414])
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False, examples=[39.2689])
    accuracy_m: float = Field(ge=0, allow_inf_nan=False, description="GPS accuracy radius, metres.")
    recorded_at: AwareDatetime = Field(
        description="When the phone took the fix. A time in the future counts as now."
    )


class LocationIgnoredReason(StrEnum):
    # Not newer than the last stored point.
    STALE = "STALE"
    # accuracy_m above 100.
    INACCURATE = "INACCURATE"


class LocationOut(BaseModel):
    accepted: bool
    ignored_reason: LocationIgnoredReason | None
    last_location_at: datetime | None = Field(description="The stored point's time.")


class OfferMerchantOut(BaseModel):
    id: uuid.UUID
    name: str
    address_text: str
    latitude: float
    longitude: float


class OfferDropOffOut(BaseModel):
    """Where the order goes: the point only. The address and the customer's
    instructions are shown once the courier has the order."""

    latitude: float
    longitude: float


class OfferOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    short_code: str = Field(examples=["AD-7K3Q9"])
    status: OfferStatus
    expires_at: datetime
    seconds_left: int = Field(description="Seconds until the offer expires, by the server's clock.")
    merchant: OfferMerchantOut
    drop_off: OfferDropOffOut
    distance_to_merchant_m: int = Field(description="From the courier when the offer was made.")
    delivery_distance_m: int = Field(description="Road distance merchant to drop-off.")
    courier_earning_santim: int
    item_count: int


class CurrentOfferOut(BaseModel):
    offer: OfferOut | None = Field(description="Null when no offer is waiting for this courier.")


class DeclineIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: DeclineReason


class ReassignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    courier_id: uuid.UUID | None = Field(
        description="Assign this approved, online, free courier; null to search automatically."
    )
