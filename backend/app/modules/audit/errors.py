from app.core.errors import ValidationFailed


class InvalidDateRange(ValidationFailed):
    default_code = "INVALID_DATE_RANGE"
    default_message = "The start date must not be after the end date."
