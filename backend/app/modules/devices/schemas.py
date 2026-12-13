import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.modules.devices.models import FCM_TOKEN_MAX_LENGTH, DeviceApp, DevicePlatform

FcmToken = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=FCM_TOKEN_MAX_LENGTH),
]


class DeviceRegisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fcm_token: FcmToken
    platform: DevicePlatform
    app: DeviceApp


class DeviceUnregisterIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fcm_token: FcmToken


class DeviceOut(BaseModel):
    """The token itself is not echoed back."""

    id: uuid.UUID
    platform: DevicePlatform
    app: DeviceApp
    created_at: datetime
    updated_at: datetime
