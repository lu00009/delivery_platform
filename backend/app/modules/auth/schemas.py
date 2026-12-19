import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.modules.auth.models import IdentityProvider
from app.modules.users.models import UserRole, UserStatus

# Roles a phone or Google user may sign up as. Admins are created with the CLI; merchant
# staff are invited by their merchant (not part of auth).
RoleHint = Literal["customer", "courier", "merchant_owner"]

Phone = Annotated[str, Field(min_length=1, max_length=32, examples=["0911234567"])]
DeviceId = Annotated[str, Field(min_length=1, max_length=128)]
OpaqueRefreshToken = Annotated[str, Field(min_length=1, max_length=256)]
GoogleIdToken = Annotated[
    str, Field(min_length=1, max_length=4096, description="ID token from Google Sign-In.")
]
OtpCode = Annotated[str, Field(pattern=r"^[0-9]{6}$")]


class OtpRequestIn(BaseModel):
    phone: Phone
    purpose: Literal["login"]


class OtpRequestOut(BaseModel):
    expires_in: int = Field(description="Seconds until the code expires.")
    resend_after: int = Field(description="Seconds before another code can be requested.")
    test_code: OtpCode | None = Field(
        default=None,
        description=(
            "The code itself, for testing: set only when the server runs with "
            "OTP_SHOW_CODE=true (never in production). Apps show it on screen."
        ),
    )


class OtpVerifyIn(BaseModel):
    phone: Phone
    code: OtpCode
    role_hint: RoleHint = Field(description="Role given to the user if this phone is new.")
    device_id: DeviceId | None = None


class AuthUserOut(BaseModel):
    id: uuid.UUID
    phone: str | None = Field(description="Null until a Google sign-up verifies a phone.")
    phone_verified: bool = Field(
        description="False blocks checkout and courier/merchant submission (PHONE_REQUIRED)."
    )
    role: UserRole
    status: UserStatus
    full_name: str | None


class TokenPairOut(BaseModel):
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 (OAuth token type, not a secret)
    access_token: str
    access_token_expires_in: int = Field(description="Seconds.")
    refresh_token: str
    refresh_token_expires_in: int = Field(description="Seconds.")
    user: AuthUserOut


class OtpVerifyOut(TokenPairOut):
    is_new_user: bool


class RefreshIn(BaseModel):
    refresh_token: OpaqueRefreshToken


class LogoutIn(BaseModel):
    refresh_token: OpaqueRefreshToken


class AdminLoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=1, max_length=1024)
    device_id: DeviceId | None = None


class GoogleLoginIn(BaseModel):
    id_token: GoogleIdToken
    role_hint: RoleHint = Field(description="Role given to the user if this Google account is new.")
    device_id: DeviceId | None = None


class GoogleLoginOut(TokenPairOut):
    is_new_user: bool


class PhoneOtpRequestIn(BaseModel):
    phone: Phone


class PhoneOtpVerifyIn(BaseModel):
    phone: Phone
    code: OtpCode


class LinkGoogleIn(BaseModel):
    id_token: GoogleIdToken


class IdentityOut(BaseModel):
    provider: IdentityProvider
    email: str | None
    email_verified: bool
    created_at: datetime
