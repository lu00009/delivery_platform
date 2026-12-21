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
