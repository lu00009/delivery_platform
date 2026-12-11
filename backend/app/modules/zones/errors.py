from app.core.errors import Conflict, NotFound, ValidationFailed


class ZoneNotFound(NotFound):
    default_code = "ZONE_NOT_FOUND"
    default_message = "Delivery zone not found."


class ZoneNameTaken(Conflict):
    default_code = "ZONE_NAME_TAKEN"
    default_message = "Another delivery zone already uses this name."


class InvalidPolygon(ValidationFailed):
    default_code = "INVALID_POLYGON"
    default_message = "The polygon is not valid."


class ZoneOutsideEthiopia(ValidationFailed):
    default_code = "ZONE_OUTSIDE_ETHIOPIA"
    default_message = "Every position must be inside Ethiopia. Positions are [longitude, latitude]."
