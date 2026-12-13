from app.core.errors import Conflict, NotFound


class OfferNotFound(NotFound):
    # Also the answer for another courier's offer.
    default_code = "OFFER_NOT_FOUND"
    default_message = "Offer not found."


class OfferExpired(Conflict):
    default_code = "OFFER_EXPIRED"
    default_message = "This offer has expired or was withdrawn."


class AlreadyAssigned(Conflict):
    default_code = "ALREADY_ASSIGNED"
    default_message = "Another courier has already taken this order."


class CourierBusy(Conflict):
    default_code = "COURIER_BUSY"
    default_message = "The courier already has an active delivery."


class CourierNotAvailable(Conflict):
    # details: status, is_online
    default_code = "COURIER_NOT_AVAILABLE"
    default_message = "The courier must be approved and online."


class ActiveDeliveryInProgress(Conflict):
    # details: order_id
    default_code = "ACTIVE_DELIVERY_IN_PROGRESS"
    default_message = "Finish your delivery, or have it marked failed, before going offline."


class ReassignNotAllowed(Conflict):
    # details: current_status
    default_code = "REASSIGN_NOT_ALLOWED"
    default_message = "The courier can only be changed before the order is picked up."
