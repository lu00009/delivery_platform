from geoalchemy2 import Geography
from sqlalchemy import Index, String, func
from sqlalchemy.orm import Mapped, column_property, mapped_column

from app.db.base import Base, IdTimestampMixin

WGS84_SRID = 4326
ZONE_NAME_MAX_LENGTH = 100


class DeliveryZone(IdTimestampMixin, Base):
    """An area the platform delivers to. Checkout needs the drop-off inside an active zone."""

    __tablename__ = "delivery_zones"
    __table_args__ = (Index("ix_delivery_zones_polygon", "polygon", postgresql_using="gist"),)

    name: Mapped[str] = mapped_column(String(ZONE_NAME_MAX_LENGTH), unique=True)
    polygon: Mapped[object] = mapped_column(
        Geography(geometry_type="POLYGON", srid=WGS84_SRID, spatial_index=False)
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true")

    # Read-only GeoJSON text computed by PostGIS. Reload it with session.refresh().
    polygon_geojson: Mapped[str] = column_property(func.ST_AsGeoJSON(polygon), deferred=False)
