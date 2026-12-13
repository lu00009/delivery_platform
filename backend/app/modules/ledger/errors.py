from app.core.errors import ValidationFailed


class InvalidDateRange(ValidationFailed):
    # details: from, to, max_days
    default_code = "INVALID_DATE_RANGE"
    default_message = "'from' must not be after 'to', and the range is at most 366 days."
