import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.zones.models import ZONE_NAME_MAX_LENGTH

MAX_RINGS = 20
MAX_RING_POSITIONS = 2_000

ZoneName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=ZONE_NAME_MAX_LENGTH),
]
Coordinate = Annotated[float, Field(allow_inf_nan=False)]
# GeoJSON order: longitude first, then latitude. Altitude is not accepted.
Position = tuple[Coordinate, Coordinate]
Ring = Annotated[list[Position], Field(min_length=4, max_length=MAX_RING_POSITIONS)]


class GeoJsonPolygon(BaseModel):
    """A GeoJSON Polygon geometry (RFC 7946): the outer ring first, then any holes.

    Each ring is closed (first position = last). Positions are ``[longitude, latitude]``.
    """

    model_config = ConfigDict(extra="forbid")

    type: Literal["Polygon"]
    coordinates: Annotated[list[Ring], Field(min_length=1, max_length=MAX_RINGS)]

    @model_validator(mode="after")
    def _rings_closed(self) -> Self:
        for ring in self.coordinates:
            if ring[0] != ring[-1]:
                raise ValueError("each ring must end with its first position")
        return self


class GeoJsonPolygonOut(BaseModel):
    type: Literal["Polygon"]
    coordinates: list[list[list[float]]]


class ZoneCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ZoneName
    polygon: GeoJsonPolygon
    is_active: bool = True


class ZoneUpdateIn(BaseModel):
    """Only the fields sent change."""

    model_config = ConfigDict(extra="forbid")

    name: ZoneName | None = None
    polygon: GeoJsonPolygon | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_nulls(self) -> Self:
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class ZoneOut(BaseModel):
    id: uuid.UUID
    name: str
    polygon: GeoJsonPolygonOut
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ZoneCheckOut(BaseModel):
    inside: bool = Field(description="True when the point is inside an active delivery zone.")
