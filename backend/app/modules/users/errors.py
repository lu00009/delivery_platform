from app.core.errors import Conflict, Forbidden


class EmailInUse(Conflict):
    default_code = "EMAIL_IN_USE"
    default_message = "This email address belongs to another account."


class AdminEmailChangeNotAllowed(Forbidden):
    default_code = "ADMIN_EMAIL_CHANGE_NOT_ALLOWED"
    default_message = "Admins sign in with their email; it is changed with the admin CLI."
