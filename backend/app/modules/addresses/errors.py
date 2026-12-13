from app.core.errors import AppError, Conflict, NotFound


class AddressNotFound(NotFound):
    # Also the answer for another user's address, so its existence is not revealed.
    default_code = "ADDRESS_NOT_FOUND"
    default_message = "Address not found."


class AddressLimitReached(Conflict):
    default_code = "ADDRESS_LIMIT_REACHED"
    default_message = "You have saved the maximum number of addresses. Delete one first."


class OutOfRange(AppError):
    default_code = "OUT_OF_RANGE"
    default_message = "The location is outside the area we serve."
    default_http_status = 422
