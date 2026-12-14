from app.core.errors import Conflict, NotFound, ValidationFailed


class OrderNotFound(NotFound):
    # Also the answer for another customer's order, so ids cannot be probed.
    default_code = "ORDER_NOT_FOUND"
    default_message = "Order not found."


class InvalidTransition(Conflict):
    # details: current_status, requested_status, allowed_next_statuses (for the caller's role)
    default_code = "INVALID_TRANSITION"
    default_message = "The order cannot move to that status now."


class ReasonRequired(ValidationFailed):
    # details: requested_status
    default_code = "REASON_REQUIRED"
    default_message = "A reason is required to cancel, reject or fail an order."


class CourierNotAssigned(Conflict):
    default_code = "COURIER_NOT_ASSIGNED"
    default_message = "No courier is assigned to this order."


class RefundAmountInvalid(ValidationFailed):
    # details: amount_santim, total_santim
    default_code = "REFUND_AMOUNT_INVALID"
    default_message = "A partial refund must be less than the order total."


class SettlementRequired(ValidationFailed):
    # details: unrefunded_santim
    default_code = "SETTLEMENT_REQUIRED"
    default_message = (
        "The customer paid for this order and not all of it is refunded: "
        "choose a settlement (retain_platform or compensate_merchant)."
    )


class DeliveryOtpNotLocked(Conflict):
    # details: current_status, otp_attempts
    default_code = "DELIVERY_OTP_NOT_LOCKED"
    default_message = "The delivery code of this order is not locked."
