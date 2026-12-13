from app.core.errors import Conflict, NotFound, ValidationFailed


class PromoCodeNotFound(NotFound):
    default_code = "PROMO_CODE_NOT_FOUND"
    default_message = "Promo code not found."


class PromoCodeTaken(Conflict):
    default_code = "PROMO_CODE_TAKEN"
    default_message = "Another promo code already uses this code."


class PromoCodeInUse(Conflict):
    default_code = "PROMO_CODE_IN_USE"
    default_message = "This promo code has been used at checkout. Deactivate it instead."


class PromoCodeInvalid(ValidationFailed):
    # details.reason: not_found | inactive | not_started | expired
    default_code = "PROMO_CODE_INVALID"
    default_message = "This promo code is not valid."


class PromoMinSubtotalNotMet(ValidationFailed):
    default_code = "PROMO_MIN_SUBTOTAL_NOT_MET"
    default_message = "The order subtotal is below this promo code's minimum."


class PromoUsageLimitReached(Conflict):
    default_code = "PROMO_USAGE_LIMIT_REACHED"
    default_message = "This promo code has been used the maximum number of times."


class PromoPerUserLimitReached(Conflict):
    default_code = "PROMO_PER_USER_LIMIT_REACHED"
    default_message = "You have already used this promo code the maximum number of times."
