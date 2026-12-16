from sqlalchemy import String
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdTimestampMixin

ROLE_NAME_MAX_LENGTH = 50
PERMISSION_MAX_LENGTH = 50


class AdminRole(IdTimestampMixin, Base):
    """A named set of admin permissions (``app.modules.admins.permissions``).

    ``is_system`` roles are seeded by migration and cannot be removed.
    """

    __tablename__ = "admin_roles"

    name: Mapped[str] = mapped_column(String(ROLE_NAME_MAX_LENGTH), unique=True)
    description: Mapped[str] = mapped_column(String(200), default="", server_default="")
    permissions: Mapped[list[str]] = mapped_column(
        ARRAY(String(PERMISSION_MAX_LENGTH)), default=list, server_default="{}"
    )
    is_system: Mapped[bool] = mapped_column(default=False, server_default="false")
