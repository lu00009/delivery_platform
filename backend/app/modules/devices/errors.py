from app.core.errors import Forbidden


class AppRoleMismatch(Forbidden):
    default_code = "APP_ROLE_MISMATCH"
    default_message = "This app is not for your account type."
