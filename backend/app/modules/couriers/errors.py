from app.core.errors import Conflict, NotFound, ValidationFailed


class CourierNotFound(NotFound):
    default_code = "COURIER_NOT_FOUND"
    default_message = "Courier not found."


class CourierAlreadyExists(Conflict):
    default_code = "COURIER_ALREADY_EXISTS"
    default_message = "You already have a courier profile."


class InvalidCourierStatus(Conflict):
    default_code = "INVALID_COURIER_STATUS"
    default_message = "This action is not allowed in the courier's current status."


class PlateNumberNotAllowed(ValidationFailed):
    default_code = "PLATE_NUMBER_NOT_ALLOWED"
    default_message = "Only motorbikes, bajajs and cars have a plate number."


class InsuranceNotAllowed(ValidationFailed):
    default_code = "INSURANCE_NOT_ALLOWED"
    default_message = "Only motorbikes, bajajs and cars have vehicle insurance."


class InsuranceExpired(ValidationFailed):
    default_code = "INSURANCE_EXPIRED"
    default_message = "The vehicle insurance has expired. Renew it before submitting."


class CourierIncomplete(ValidationFailed):
    default_code = "COURIER_INCOMPLETE"
    default_message = "Fill in the missing details before submitting."


class CourierDocumentsRequired(ValidationFailed):
    default_code = "COURIER_DOCUMENTS_REQUIRED"
    default_message = "Attach the required documents before submitting."


class DocumentAlreadyAttached(Conflict):
    default_code = "DOCUMENT_ALREADY_ATTACHED"
    default_message = "This file is already attached as a document."
