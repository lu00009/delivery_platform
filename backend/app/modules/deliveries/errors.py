from app.core.errors import Conflict, ValidationFailed


class InvalidDeliveryStep(Conflict):
    # details: current_status
    default_code = "INVALID_DELIVERY_STEP"
    default_message = "This delivery step is not possible in the order's current status."


class OrderNotReady(Conflict):
    # details: current_status
    default_code = "ORDER_NOT_READY"
    default_message = "The merchant has not marked the order ready for pickup yet."


class InvalidDeliveryOtp(ValidationFailed):
    # details: attempts_left
    default_code = "INVALID_DELIVERY_OTP"
    default_message = "The delivery code is wrong."


class DeliveryOtpLocked(Conflict):
    default_code = "DELIVERY_OTP_LOCKED"
    default_message = "Too many wrong delivery codes. Contact support to complete this delivery."
