from app.core.errors import ValidationFailed


class InvalidCursor(ValidationFailed):
    # The cursor was not returned by this endpoint (or was changed).
    default_code = "INVALID_CURSOR"
    default_message = "The cursor is not valid."
