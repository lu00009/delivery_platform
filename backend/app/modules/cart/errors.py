from app.core.errors import Conflict, NotFound, ValidationFailed


class CartItemNotFound(NotFound):
    # Also the answer for another user's cart item.
    default_code = "CART_ITEM_NOT_FOUND"
    default_message = "Cart item not found."


class ProductUnavailable(Conflict):
    default_code = "PRODUCT_UNAVAILABLE"
    default_message = "This product is not available right now."


class OutOfStock(Conflict):
    default_code = "OUT_OF_STOCK"
    default_message = "There is not enough stock for this quantity."


class OptionInvalid(ValidationFailed):
    default_code = "OPTION_INVALID"
    default_message = "One or more options do not exist for this product or are unavailable."


class OptionSelectionInvalid(ValidationFailed):
    default_code = "OPTION_SELECTION_INVALID"
    default_message = "The number of options chosen in a group is outside its limits."


class QuantityLimitExceeded(ValidationFailed):
    default_code = "QUANTITY_LIMIT_EXCEEDED"
    default_message = "A cart line cannot hold more than the maximum quantity."


class CartMerchantLimitReached(Conflict):
    default_code = "CART_MERCHANT_LIMIT_REACHED"
    default_message = "The cart already holds items from the maximum number of merchants."
