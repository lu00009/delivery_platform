import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.addresses.models import AddressLabel

# Any finite number is accepted here; the service area check (OUT_OF_RANGE) is in the service.
Latitude = Annotated[float, Field(allow_inf_nan=False, examples=[8.5414])]
Longitude = Annotated[float, Field(allow_inf_nan=False, examples=[39.2689])]
AddressText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Landmark = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Instructions = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]


class AddressCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: AddressLabel
    latitude: Latitude
    longitude: Longitude
    address_text: AddressText
    landmark: Landmark | None = None
    instructions: Instructions | None = Field(default=None, description="Notes for the courier.")
    is_default: bool = Field(
        default=False, description="True makes this the default and unsets the previous one."
    )


class AddressUpdateIn(BaseModel):
    """Only the fields sent change. ``latitude`` and ``longitude`` are sent together."""

    model_config = ConfigDict(extra="forbid")

    label: AddressLabel | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    address_text: AddressText | None = None
    landmark: Landmark | None = Field(default=None, description="Send null to remove it.")
    instructions: Instructions | None = Field(default=None, description="Send null to remove it.")
    is_default: bool | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        sent = self.model_fields_set
        for name in ("label", "latitude", "longitude", "address_text", "is_default"):
            if name in sent and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        if ("latitude" in sent) != ("longitude" in sent):
            raise ValueError("latitude and longitude must be sent together")
        return self


class AddressOut(BaseModel):
    id: uuid.UUID
    label: AddressLabel
    latitude: float
    longitude: float
    address_text: str
    landmark: str | None
    instructions: str | None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class AddressListOut(BaseModel):
    items: list[AddressOut] = Field(description="The default address first, then oldest first.")
