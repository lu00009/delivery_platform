import uuid
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

FCM_TOKEN_MAX_LENGTH = 1024


class DevicePlatform(StrEnum):
    ANDROID = "android"
    IOS = "ios"
    WEB = "web"


class DeviceApp(StrEnum):
    CUSTOMER = "customer"
    COURIER = "courier"
    MERCHANT = "merchant"


def _pg_enum(enum_cls: type[StrEnum], name: str) -> Enum:
    return Enum(enum_cls, name=name, values_callable=lambda members: [m.value for m in members])


class Device(IdTimestampMixin, Base):
    """A push (FCM) token registered by a signed-in app install.

    A token identifies one app install, so it belongs to at most one user: when
    another user signs in on the same install, registering moves the row to them.
    ``updated_at`` is the last time the token was registered.
    """

    __tablename__ = "devices"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    fcm_token: Mapped[str] = mapped_column(String(FCM_TOKEN_MAX_LENGTH), unique=True)
    platform: Mapped[DevicePlatform] = mapped_column(_pg_enum(DevicePlatform, "device_platform"))
    app: Mapped[DeviceApp] = mapped_column(_pg_enum(DeviceApp, "device_app"))
