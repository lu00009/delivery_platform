from app.core.errors import Conflict, ExternalServiceError, NotFound, Unauthorized


class CheckoutGroupNotFound(NotFound):
    # Also the answer for another customer's checkout group.
    default_code = "CHECKOUT_GROUP_NOT_FOUND"
    default_message = "Checkout not found."


class PaymentNotFound(NotFound):
    # Also the answer for another customer's payment.
    default_code = "PAYMENT_NOT_FOUND"
    default_message = "Payment not found."


class OrdersNotPayable(Conflict):
    # details: order_statuses {order_id: status}
    default_code = "ORDERS_NOT_PAYABLE"
    default_message = "These orders are no longer waiting for payment."


class PaymentAlreadyClosed(Conflict):
    # details: status. The checkout's payment was refunded or is held for review.
    default_code = "PAYMENT_ALREADY_CLOSED"
    default_message = "This checkout's payment is already closed."


class PaymentStillPending(Conflict):
    # details: payment_id. The provider has not settled the last attempt yet:
    # starting another could charge the customer twice. Try again shortly.
    default_code = "PAYMENT_STILL_PENDING"
    default_message = "The last payment attempt is still being processed."


class NothingToPay(Conflict):
    default_code = "NOTHING_TO_PAY"
    default_message = "This checkout has nothing to pay."


class InvalidWebhookSignature(Unauthorized):
    default_code = "INVALID_WEBHOOK_SIGNATURE"
    default_message = "The webhook signature is missing or invalid."


class PaymentNotRefundable(Conflict):
    # details: status
    default_code = "PAYMENT_NOT_REFUNDABLE"
    default_message = "Only a succeeded payment can be refunded."


class RefundExceedsPayment(Conflict):
    # details: amount_santim, refundable_santim
    default_code = "REFUND_EXCEEDS_PAYMENT"
    default_message = "The refund is more than what is left of the payment."


class PaymentProviderError(ExternalServiceError):
    default_code = "PAYMENT_PROVIDER_ERROR"
    default_message = "The payment provider could not be reached. Try again."


class RefundNotFound(NotFound):
    default_code = "REFUND_NOT_FOUND"
    default_message = "The refund does not exist."


class InvalidRefundStatus(Conflict):
    # details: status
    default_code = "INVALID_REFUND_STATUS"
    default_message = "Only a refund to do by hand, or one that failed, can be marked refunded."
