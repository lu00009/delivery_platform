from app.core.errors import AppError, Conflict, Forbidden, NotFound, Unauthorized


class AccountSuspended(Forbidden):
    default_code = "ACCOUNT_SUSPENDED"
    default_message = "This account is suspended. Contact support."


class AdminOtpLoginNotAllowed(Forbidden):
    default_code = "ADMIN_OTP_LOGIN_NOT_ALLOWED"
    default_message = "Admins sign in with email and password."


class AdminGoogleLoginNotAllowed(Forbidden):
    default_code = "ADMIN_GOOGLE_LOGIN_NOT_ALLOWED"
    default_message = "Admins sign in with email and password."


class PhoneRequired(Forbidden):
    default_code = "PHONE_REQUIRED"
    default_message = "Verify your phone number to continue."


class PhoneInUse(Conflict):
    default_code = "PHONE_IN_USE"
    default_message = "This phone number belongs to another account."


class PhoneAlreadyVerified(Conflict):
    default_code = "PHONE_ALREADY_VERIFIED"
    default_message = "This account already has a verified phone number."


class GoogleAccountInUse(Conflict):
    default_code = "GOOGLE_ACCOUNT_IN_USE"
    default_message = "This Google account is linked to another account."


class GoogleAlreadyLinked(Conflict):
    default_code = "GOOGLE_ALREADY_LINKED"
    default_message = "A different Google account is already linked. Unlink it first."


class IdentityNotFound(NotFound):
    default_code = "IDENTITY_NOT_FOUND"
    default_message = "No Google account is linked."


class LastLoginMethod(Conflict):
    default_code = "LAST_LOGIN_METHOD"
    default_message = "This is your only way to sign in. Verify a phone number first."


class OtpInvalid(Unauthorized):
    default_code = "OTP_INVALID"
    default_message = "The code is incorrect."


class OtpExpired(Unauthorized):
    default_code = "OTP_EXPIRED"
    default_message = "The code has expired or was already used. Request a new one."


class OtpAttemptsExceeded(AppError):
    default_code = "OTP_ATTEMPTS_EXCEEDED"
    default_message = "Too many wrong codes. Request a new one."
    default_http_status = 429


class InvalidRefreshToken(Unauthorized):
    default_code = "INVALID_REFRESH_TOKEN"
    default_message = "The refresh token is invalid."


class RefreshTokenExpired(Unauthorized):
    default_code = "REFRESH_TOKEN_EXPIRED"
    default_message = "The refresh token has expired. Sign in again."


class RefreshTokenReused(Unauthorized):
    default_code = "REFRESH_TOKEN_REUSED"
    default_message = "This session was ended for security reasons. Sign in again."


class InvalidCredentials(Unauthorized):
    default_code = "INVALID_CREDENTIALS"
    default_message = "The email or password is incorrect."


class AccountLocked(AppError):
    default_code = "ACCOUNT_LOCKED"
    default_message = "Too many failed sign-in attempts. Try again later."
    default_http_status = 429
