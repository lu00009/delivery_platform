from app.core.errors import Conflict, NotFound, ValidationFailed


class MerchantNotFound(NotFound):
    # Also the answer for another owner's merchant.
    default_code = "MERCHANT_NOT_FOUND"
    default_message = "Merchant not found."


class InvalidMerchantStatus(Conflict):
    default_code = "INVALID_MERCHANT_STATUS"
    default_message = "This action is not allowed in the merchant's current status."


class CategoryLocked(Conflict):
    default_code = "CATEGORY_LOCKED"
    default_message = "The category cannot change after approval."


class MerchantIncomplete(ValidationFailed):
    default_code = "MERCHANT_INCOMPLETE"
    default_message = "Fill in the missing details before submitting."


class LicenseDocumentRequired(ValidationFailed):
    default_code = "LICENSE_DOCUMENT_REQUIRED"
    default_message = "Attach the required licence documents before submitting."


class DocumentAlreadyAttached(Conflict):
    default_code = "DOCUMENT_ALREADY_ATTACHED"
    default_message = "This file is already attached as a document."


class MerchantIdRequired(ValidationFailed):
    # details: merchant_ids (the merchants the caller works for)
    default_code = "MERCHANT_ID_REQUIRED"
    default_message = "You work for several merchants: pass merchant_id."


class StaffNotFound(NotFound):
    # Also the answer for another merchant's staff member.
    default_code = "STAFF_NOT_FOUND"
    default_message = "Staff member not found."


class StaffAlreadyAdded(Conflict):
    default_code = "STAFF_ALREADY_ADDED"
    default_message = "This phone number is already on the staff."


class PhoneNotInvitable(Conflict):
    # The phone belongs to a customer, courier, owner or admin account.
    default_code = "PHONE_NOT_INVITABLE"
    default_message = "This phone number belongs to another kind of account."


class StaffLimitReached(Conflict):
    # details: limit
    default_code = "STAFF_LIMIT_REACHED"
    default_message = "The merchant has the most staff members allowed."


class CannotRemoveOwner(Conflict):
    default_code = "CANNOT_REMOVE_OWNER"
    default_message = "The owner cannot be removed from the staff."


class MerchantCategoryDisabled(ValidationFailed):
    # details: category
    default_code = "MERCHANT_CATEGORY_DISABLED"
    default_message = "AdamaGo does not take new stores of this kind at the moment."
