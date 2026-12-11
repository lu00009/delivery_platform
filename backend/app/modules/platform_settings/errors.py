from app.core.errors import AppError


class PlatformSettingsMissing(AppError):
    # The migration inserts version 1, so this means the database is broken.
    default_code = "PLATFORM_SETTINGS_MISSING"
    default_message = "Platform settings are not configured."
    default_http_status = 500
