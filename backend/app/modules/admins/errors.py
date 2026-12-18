from app.core.errors import Conflict, NotFound, ValidationFailed


class AdminNotFound(NotFound):
    default_code = "ADMIN_NOT_FOUND"
    default_message = "Admin not found."


class AdminRoleNotFound(ValidationFailed):
    default_code = "ADMIN_ROLE_NOT_FOUND"
    default_message = "This admin role does not exist."


class SelfChangeNotAllowed(Conflict):
    default_code = "SELF_CHANGE_NOT_ALLOWED"
    default_message = "You cannot change your own role or deactivate yourself."


class LastSuperAdmin(Conflict):
    default_code = "LAST_SUPER_ADMIN"
    default_message = "At least one active super admin must remain."


class InvalidAdminStatus(Conflict):
    default_code = "INVALID_ADMIN_STATUS"
    default_message = "This action is not allowed in the admin's current status."
