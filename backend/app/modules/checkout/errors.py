from app.core.errors import Conflict, ValidationFailed


class CartEmpty(Conflict):
    default_code = "CART_EMPTY"
    default_message = "The cart is empty."


class CartHasProblems(Conflict):
    # details.items: [{item_id, product_id, problems: [code, ...], available_qty?}]
    default_code = "CART_HAS_PROBLEMS"
    default_message = "Some cart lines cannot be ordered as they are. Review the cart."


class MerchantClosed(Conflict):
    # details.merchant_ids
    default_code = "MERCHANT_CLOSED"
    default_message = "A merchant in the cart is closed right now."


class AddressNotServed(ValidationFailed):
    default_code = "ADDRESS_NOT_SERVED"
    default_message = "We do not deliver to this address yet."


class DeliveryTooFar(ValidationFailed):
    # details: merchant_id, distance_m, max_distance_m
    default_code = "DELIVERY_TOO_FAR"
    default_message = "The address is too far from a merchant in the cart."


class BelowMinimumOrder(ValidationFailed):
    # details: merchant_id, subtotal_santim, min_order_santim
    default_code = "BELOW_MIN_ORDER"
    default_message = "The subtotal for a merchant is below the minimum order."


class QuoteExpired(Conflict):
    # Also the answer for an unknown quote or another customer's.
    default_code = "QUOTE_EXPIRED"
    default_message = "The quote has expired. Request a new quote."


class QuoteChanged(Conflict):
    default_code = "QUOTE_CHANGED"
    default_message = "Prices, fees or the cart changed since the quote. Request a new quote."
