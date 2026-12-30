import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.geo.models import LANDMARK_NAME_MAX_LENGTH, LandmarkCategory

MAX_ALIASES = 20
MAX_PLACES = 8

LandmarkName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=LANDMARK_NAME_MAX_LENGTH),
]
Aliases = Annotated[list[LandmarkName], Field(max_length=MAX_ALIASES)]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]


class PlaceSource(StrEnum):
    LANDMARK = "landmark"
    SAVED_ADDRESS = "saved_address"
    # Where the user recently had an order or parcel delivered.
    RECENT = "recent"
    GEOCODER = "geocoder"


class FoundPlaceOut(BaseModel):
    name: str
    area: str | None = Field(description="Where it is, e.g. the zone or neighbourhood.")
    lat: float
    lng: float
    source: PlaceSource
    category: LandmarkCategory | None = Field(description="Landmarks only.")
    in_zone: bool = Field(description="False: outside every active delivery zone.")


class PlaceSearchOut(BaseModel):
    items: list[FoundPlaceOut] = Field(
        description=f"At most {MAX_PLACES}; the places we deliver to first."
    )
    attribution: str | None = Field(
        description="Credit to show under the results when some come from an outside provider."
    )


class ReverseSource(StrEnum):
    # ``name`` is a landmark nearby: "Near {name}".
    LANDMARK = "landmark"
    # ``name`` is the delivery zone the point is in.
    AREA = "area"


class ReverseOut(BaseModel):
    """``name`` and ``source`` are null when nothing is known about the point."""

    name: str | None
    source: ReverseSource | None
    distance_m: int | None = Field(description="To the landmark; null for an area.")


class LandmarkCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name_en: LandmarkName
    name_am: LandmarkName | None = None
    name_om: LandmarkName | None = None
    aliases: Aliases = []
    category: LandmarkCategory
    latitude: Latitude
    longitude: Longitude
    is_active: bool = True
    needs_verification: bool = False


class LandmarkUpdateIn(BaseModel):
    """Only the fields sent change. Null clears ``name_am`` and ``name_om``."""

    model_config = ConfigDict(extra="forbid")

    name_en: LandmarkName | None = None
    name_am: LandmarkName | None = None
    name_om: LandmarkName | None = None
    aliases: Aliases | None = None
    category: LandmarkCategory | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    is_active: bool | None = None
    needs_verification: bool | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        for name in self.model_fields_set - {"name_am", "name_om"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude change together")
        return self


class LandmarkOut(BaseModel):
    id: uuid.UUID
    name_en: str
    name_am: str | None
    name_om: str | None
    aliases: list[str]
    category: LandmarkCategory
    latitude: float
    longitude: float
    is_active: bool
    needs_verification: bool
    created_at: datetime
    updated_at: datetime
