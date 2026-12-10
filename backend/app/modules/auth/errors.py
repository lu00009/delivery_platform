from app.core.errors import AppError, Forbidden, Unauthorized


class AccountSuspended(Forbidden):
    default_code = "ACCOUNT_SUSPENDED"
    default_message = "This account is suspended. Contact support."


class AdminOtpLoginNotAllowed(Forbidden):
    default_code = "ADMIN_OTP_LOGIN_NOT_ALLOWED"
    default_message = "Admins sign in with email and password."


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
