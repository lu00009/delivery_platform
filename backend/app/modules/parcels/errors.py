from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed


class ParcelsDisabled(Forbidden):
    # The parcels_enabled platform setting is off.
    default_code = "PARCELS_DISABLED"
    default_message = "Parcel delivery is not available right now."


class ParcelNotFound(NotFound):
    # Also the answer for another sender's parcel.
    default_code = "PARCEL_NOT_FOUND"
    default_message = "Parcel not found."


class PickupNotServed(ValidationFailed):
    default_code = "PICKUP_NOT_SERVED"
    default_message = "We do not pick up parcels at this location yet."


class DropoffNotServed(ValidationFailed):
    default_code = "DROPOFF_NOT_SERVED"
    default_message = "We do not deliver parcels to this location yet."


class ParcelTooFar(ValidationFailed):
    # details: distance_m, max_distance_m
    default_code = "PARCEL_TOO_FAR"
    default_message = "The drop-off is too far from the pickup."


class QuoteExpired(Conflict):
    # Also the answer for an unknown quote, another sender's, one already used,
    # or one priced with settings that changed since.
    default_code = "QUOTE_EXPIRED"
    default_message = "The quote has expired. Request a new quote."


class RecipientIsSender(ValidationFailed):
    default_code = "RECIPIENT_IS_SENDER"
    default_message = "The recipient's phone number cannot be your own."


class DeclaredValueTooHigh(ValidationFailed):
    # details: declared_value_santim, max_declared_value_santim
    default_code = "DECLARED_VALUE_TOO_HIGH"
    default_message = "The declared value is above the maximum we carry."


class ProhibitedItemsNotConfirmed(ValidationFailed):
    default_code = "PROHIBITED_ITEMS_NOT_CONFIRMED"
    default_message = "Confirm that the parcel holds no prohibited items."


class InvalidParcelTransition(Conflict):
    # details: current_status, requested_status, allowed_next_statuses
    default_code = "INVALID_PARCEL_TRANSITION"
    default_message = "The parcel cannot move to that status now."


class ParcelNotCancellable(Conflict):
    # details: current_status. A parcel cannot be cancelled once picked up.
    default_code = "PARCEL_NOT_CANCELLABLE"
    default_message = "This parcel can no longer be cancelled."


class InvalidParcelCode(ValidationFailed):
    # details: code (pickup or delivery), attempts_left
    default_code = "INVALID_PARCEL_CODE"
    default_message = "The code is wrong."


class ParcelCodeLocked(Conflict):
    # details: code (pickup or delivery)
    default_code = "PARCEL_CODE_LOCKED"
    default_message = "Too many wrong codes. Contact support to continue with this parcel."


class ParcelCodeNotLocked(Conflict):
    # details: pickup_code_attempts, delivery_code_attempts
    default_code = "PARCEL_CODE_NOT_LOCKED"
    default_message = "No code of this parcel is locked."


class ParcelReturnNotAllowed(Conflict):
    # details: current_status. Only a parcel the courier carries can be sent back.
    default_code = "PARCEL_RETURN_NOT_ALLOWED"
    default_message = "This parcel cannot be sent back now."


class ParcelSettlementRequired(ValidationFailed):
    # details: unrefunded_santim
    default_code = "SETTLEMENT_REQUIRED"
    default_message = (
        "The sender paid for this parcel and not all of it is refunded: "
        "choose where the rest goes (settlement)."
    )


class SettlementNeedsCourier(ValidationFailed):
    # compensate_courier for a parcel that never had a courier.
    default_code = "SETTLEMENT_NEEDS_COURIER"
    default_message = "Only a parcel with a courier can compensate the courier."


class ParcelNotRefundable(Conflict):
    # details: refundable_santim. Nothing paid is left to refund.
    default_code = "PARCEL_NOT_REFUNDABLE"
    default_message = "Nothing paid for this parcel is left to refund."


class ParcelNotFlagged(Conflict):
    default_code = "PARCEL_NOT_FLAGGED"
    default_message = "This parcel is not flagged for attention."
