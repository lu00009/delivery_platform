from app.core.errors import Conflict, NotFound, ValidationFailed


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
    default_message = "This action is not allowed in the payout's current status."


class PayoutAccountNotFound(NotFound):
    default_code = "PAYOUT_ACCOUNT_NOT_FOUND"
    default_message = "No payout account has been entered yet."


class PayoutDestinationUnsupported(ValidationFailed):
    # details: method
    default_code = "PAYOUT_DESTINATION_UNSUPPORTED"
    default_message = "Money cannot be sent to this bank. Choose one from the list."


class PayoutOtpRequired(Conflict):
    default_code = "PAYOUT_OTP_REQUIRED"
    default_message = "Enter the code sent to your phone to change the payout account."


class PayoutAccountUnverified(Conflict):
    # details: expected_name
    default_code = "PAYOUT_ACCOUNT_UNVERIFIED"
    default_message = "The payout account must be in your registered name, or accepted by support."


class WithdrawalsPaused(Conflict):
    # details: until
    default_code = "WITHDRAWALS_PAUSED"
    default_message = "Withdrawals are paused for 24 hours after the payout account changes."


class PayeeNotActive(Conflict):
    default_code = "PAYEE_NOT_ACTIVE"
    default_message = "Only approved couriers and merchants can withdraw. Contact support."


class WithdrawalBelowMinimum(ValidationFailed):
    # details: min_withdrawal_santim
    default_code = "WITHDRAWAL_BELOW_MINIMUM"
    default_message = "The amount is below the smallest withdrawal."


class WithdrawalLimitReached(Conflict):
    # details: max_withdrawals_per_day
    default_code = "WITHDRAWAL_LIMIT_REACHED"
    default_message = "You have made today's withdrawals. Try again tomorrow."


class AvailableBalanceTooLow(Conflict):
    # details: amount_santim, available_santim, pending_santim
    default_code = "AVAILABLE_BALANCE_TOO_LOW"
    default_message = "The amount is larger than your available balance."
