import uuid
from enum import StrEnum

from geoalchemy2 import Geography
from sqlalchemy import Enum, Float, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.db.base import Base, IdTimestampMixin

# SRID of longitude/latitude on WGS 84, what phones report.
WGS84_SRID = 4326


class AddressLabel(StrEnum):
    HOME = "home"
    WORK = "work"
    OTHER = "other"


class Address(IdTimestampMixin, Base):
    """A customer's saved delivery address. At most one per user is the default."""

    __tablename__ = "addresses"
    __table_args__ = (
        Index("ix_addresses_user_id", "user_id"),
        # Only one default per user; non-default rows are not in the index at all.
        Index(
            "uq_addresses_user_id_default",
            "user_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    label: Mapped[AddressLabel] = mapped_column(
        Enum(
            AddressLabel,
            name="address_label",
            values_callable=lambda members: [m.value for m in members],
        )
    )
    # Addresses are only ever looked up by user, so no spatial index (yet).
    location: Mapped[object] = mapped_column(
        Geography(geometry_type="POINT", srid=WGS84_SRID, spatial_index=False)
    )
    address_text: Mapped[str] = mapped_column(String(500))
    landmark: Mapped[str | None] = mapped_column(String(200))
    instructions: Mapped[str | None] = mapped_column(String(500))
    is_default: Mapped[bool] = mapped_column(default=False, server_default="false")

    # Read-only coordinates computed by PostGIS. Reload them with session.refresh().
    latitude: Mapped[float] = column_property(
        func.ST_Y(func.geometry(location), type_=Float), deferred=False
    )
    longitude: Mapped[float] = column_property(
        func.ST_X(func.geometry(location), type_=Float), deferred=False
    )
