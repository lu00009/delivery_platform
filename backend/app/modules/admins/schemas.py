import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.admins.permissions import Permission
from app.modules.users.models import UserStatus
from app.modules.users.schemas import Email, FullName

Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
PhoneIn = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class AdminRoleRef(BaseModel):
    id: uuid.UUID
    name: str


class AdminRoleOut(BaseModel):
    id: uuid.UUID
    name: str = Field(examples=["operations"])
    description: str
    permissions: list[Permission]
    is_system: bool = Field(description="Seeded with the platform; cannot be removed.")
    admin_count: int = Field(description="Admins holding this role, active or not.")


class AdminMeOut(BaseModel):
    """The signed-in admin and what they may do; the admin app hides actions they lack."""

    id: uuid.UUID
    email: str | None
    full_name: str | None
    role: AdminRoleRef | None = Field(description="Null: the admin holds no permissions.")
    permissions: list[Permission]


class AdminUserOut(BaseModel):
    id: uuid.UUID
    email: str | None
    phone: str | None
    full_name: str | None
    status: UserStatus = Field(description="``suspended``: deactivated, cannot sign in.")
    role: AdminRoleRef | None
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AdminCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email = Field(description="The new admin signs in with it.")
    phone: PhoneIn = Field(description="Ethiopian mobile number.")
    full_name: FullName
    password: Password = Field(description="Initial password, at least 12 characters.")
    role_id: uuid.UUID


class AdminRoleAssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_id: uuid.UUID
