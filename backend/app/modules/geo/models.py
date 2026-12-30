from enum import StrEnum

from geoalchemy2 import Geography
from sqlalchemy import Enum, Float, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.db.base import Base, IdTimestampMixin

WGS84_SRID = 4326
LANDMARK_NAME_MAX_LENGTH = 120


class LandmarkCategory(StrEnum):
    UNIVERSITY = "university"
    SCHOOL = "school"
    HOSPITAL = "hospital"
    BUS_STATION = "bus_station"
    TRAIN_STATION = "train_station"
    HOTEL = "hotel"
    MARKET = "market"
    GOVERNMENT_OFFICE = "government_office"
    BANK = "bank"
    PLACE_OF_WORSHIP = "place_of_worship"
    AREA = "area"
    OTHER = "other"


class Landmark(IdTimestampMixin, Base):
    """A well-known place, kept by admins, that people search for and name pins after."""

    __tablename__ = "landmarks"
    __table_args__ = (
        Index("ix_landmarks_location", "location", postgresql_using="gist"),
        # Typo-tolerant search (pg_trgm) over every name and alias.
        Index(
            "ix_landmarks_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
    )

    name_en: Mapped[str] = mapped_column(String(LANDMARK_NAME_MAX_LENGTH))
    # Shown instead of name_en in that language; name_en until someone fills them in.
    name_am: Mapped[str | None] = mapped_column(String(LANDMARK_NAME_MAX_LENGTH))
    name_om: Mapped[str | None] = mapped_column(String(LANDMARK_NAME_MAX_LENGTH))
    # Other names people type ("ASTU", "Nazret bus station").
    aliases: Mapped[list[str]] = mapped_column(
        ARRAY(String(LANDMARK_NAME_MAX_LENGTH)), default=list, server_default=text("'{}'")
    )
    # Every name and alias, one per line; written by the repository on each save.
    search_text: Mapped[str] = mapped_column(Text)
    category: Mapped[LandmarkCategory] = mapped_column(
        Enum(
            LandmarkCategory,
            name="landmark_category",
            values_callable=lambda members: [m.value for m in members],
        )
    )
    location: Mapped[object] = mapped_column(
        Geography(geometry_type="POINT", srid=WGS84_SRID, spatial_index=False)
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")
    # "To verify": the names or the point have not been checked by a person yet.
    needs_verification: Mapped[bool] = mapped_column(default=False, server_default="false")

    # Read-only coordinates computed by PostGIS. Reload them with session.refresh().
    latitude: Mapped[float] = column_property(
        func.ST_Y(func.geometry(location), type_=Float), deferred=False
    )
    longitude: Mapped[float] = column_property(
        func.ST_X(func.geometry(location), type_=Float), deferred=False
    )
