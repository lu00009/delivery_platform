from app.core.errors import Conflict, NotFound


class PayoutNotFound(NotFound):
    default_code = "PAYOUT_NOT_FOUND"
    default_message = "Payout not found."


class PayoutExceedsBalance(Conflict):
    # details: amount_santim, balance_santim, requested_santim, available_santim
    default_code = "PAYOUT_EXCEEDS_BALANCE"
    default_message = "The payout is larger than what the party is owed."


class InvalidPayoutStatus(Conflict):
    # details: status
    default_code = "INVALID_PAYOUT_STATUS"
    default_message = "Only a requested payout can be paid or cancelled."


class PayoutAccountNotFound(NotFound):
    default_code = "PAYOUT_ACCOUNT_NOT_FOUND"
    default_message = "No payout account has been entered yet."
