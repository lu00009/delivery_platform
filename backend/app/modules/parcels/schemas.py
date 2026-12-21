import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.addresses.service import LATITUDE_RANGE, LONGITUDE_RANGE
from app.modules.couriers.models import VehicleType
from app.modules.orders.models import ActorRole
from app.modules.parcels.models import (
    ADDRESS_TEXT_MAX_LENGTH,
    DESCRIPTION_MAX_LENGTH,
    INSTRUCTIONS_MAX_LENGTH,
    LANDMARK_MAX_LENGTH,
    MAX_PHOTOS,
    NAME_MAX_LENGTH,
    ParcelSize,
    ParcelStatus,
)
from app.modules.platform_settings.models import MAX_DECLARED_VALUE_SANTIM
from app.modules.uploads.models import OBJECT_KEY_MAX_LENGTH

AddressText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=ADDRESS_TEXT_MAX_LENGTH)
]
Landmark = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LANDMARK_MAX_LENGTH)
]
Instructions = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=INSTRUCTIONS_MAX_LENGTH)
]
PersonName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_MAX_LENGTH)
]
Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=DESCRIPTION_MAX_LENGTH)
]
# Checked by the service (normalised to E.164, else 422 INVALID_PHONE).
PhoneText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
ObjectKey = Annotated[str, StringConstraints(min_length=1, max_length=OBJECT_KEY_MAX_LENGTH)]

# ---------------------------------------------------------------------------
# Quote


class ParcelPointIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    latitude: float = Field(
        ge=LATITUDE_RANGE[0], le=LATITUDE_RANGE[1], allow_inf_nan=False, examples=[8.5414]
    )
    longitude: float = Field(
        ge=LONGITUDE_RANGE[0], le=LONGITUDE_RANGE[1], allow_inf_nan=False, examples=[39.2689]
    )


class ParcelQuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pickup: ParcelPointIn
    dropoff: ParcelPointIn
    size: ParcelSize


class ParcelQuoteOut(BaseModel):
    quote_id: uuid.UUID
    expires_at: datetime = Field(description="Create the parcel before this, or quote again.")
    size: ParcelSize
    distance_m: int = Field(description="Road distance (straight line x 1.3) the fee is based on.")
    base_fee_santim: int
    distance_fee_santim: int = Field(description="Beyond the size's base distance, capped.")
    total_santim: int = Field(description="base_fee + distance_fee: what the sender pays.")
    settings_version: int
    eligible_vehicle_types: list[VehicleType] = Field(
        description="Courier vehicles that may carry this parcel this far."
    )


# ---------------------------------------------------------------------------
# Create


class PickupDetailsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address_text: AddressText
    landmark: Landmark | None = None
    instructions: Instructions | None = None
    contact_name: PersonName = Field(description="Who hands the parcel to the courier.")
    contact_phone: PhoneText = Field(examples=["0911234567"])


class DropoffDetailsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address_text: AddressText
    landmark: Landmark | None = None
    instructions: Instructions | None = None
    recipient_name: PersonName
    recipient_phone: PhoneText = Field(
        examples=["0911234567"], description="An Ethiopian mobile number, not the sender's own."
    )
    contact_name: PersonName | None = Field(
        default=None, description="Who meets the courier, if not the recipient."
    )
    contact_phone: PhoneText | None = Field(
        default=None, description="Required with contact_name; defaults to the recipient's."
    )


class ParcelCreateIn(BaseModel):
    """No amounts are accepted: the parcel is priced exactly as quoted."""

    model_config = ConfigDict(extra="forbid")

    quote_id: uuid.UUID
    pickup: PickupDetailsIn
    dropoff: DropoffDetailsIn
    description: Description = Field(description="What is inside, e.g. 'Two books'.")
    declared_value_santim: int = Field(
        ge=0,
        le=MAX_DECLARED_VALUE_SANTIM,
        description="At most the max_declared_value_santim setting in force.",
    )
    photo_keys: list[ObjectKey] = Field(
        default_factory=list,
        max_length=MAX_PHOTOS,
        description="Object keys of the sender's confirmed parcel_photo uploads.",
    )
    prohibited_items_confirmed: bool = Field(
        description="Must be true: the sender confirms the parcel holds no prohibited items."
    )


# ---------------------------------------------------------------------------
# Parcels


class ParcelLocationOut(BaseModel):
    latitude: float
    longitude: float
    address_text: str
    landmark: str | None
    instructions: str | None
    contact_name: str
    contact_phone: str


class ParcelDropoffOut(ParcelLocationOut):
    recipient_name: str
    recipient_phone: str


class ParcelStatusChangeOut(BaseModel):
    from_status: ParcelStatus | None
    to_status: ParcelStatus
    actor_role: ActorRole
    reason: str | None
    created_at: datetime


class ParcelSummaryOut(BaseModel):
    id: uuid.UUID
    short_code: str = Field(examples=["AS-4F7KQ"])
    status: ParcelStatus
    size: ParcelSize
    pickup_address_text: str
    dropoff_address_text: str
    recipient_name: str
    total_santim: int
    created_at: datetime


class ParcelOut(BaseModel):
    id: uuid.UUID
    short_code: str = Field(examples=["AS-4F7KQ"])
    status: ParcelStatus
    size: ParcelSize
    pickup: ParcelLocationOut
    dropoff: ParcelDropoffOut
    description: str
    declared_value_santim: int
    photo_keys: list[str]
    prohibited_items_confirmed_at: datetime
    distance_m: int
    base_fee_santim: int
    distance_fee_santim: int
    total_santim: int
    settings_version: int
    cancel_reason: str | None
    created_at: datetime
    updated_at: datetime


class ParcelDetailOut(ParcelOut):
    history: list[ParcelStatusChangeOut] = Field(description="Status changes, oldest first.")


# ---------------------------------------------------------------------------
# Admin


class AdminParcelSummaryOut(ParcelSummaryOut):
    sender_user_id: uuid.UUID
    recipient_user_id: uuid.UUID | None
    recipient_phone: str
    distance_m: int
    courier_earning_santim: int
    commission_santim: int
    settings_version: int
