import uuid
from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.modules.users.models import Language, UserRole, UserStatus

FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]


class ProfileOut(BaseModel):
    id: uuid.UUID
    phone: str | None = Field(description="Null until a Google sign-up verifies a phone.")
    phone_verified: bool
    role: UserRole
    status: UserStatus
    full_name: str | None
    email: str | None
    preferred_language: Language
    created_at: datetime
    updated_at: datetime


class ProfileUpdateIn(BaseModel):
    """Only the fields sent are changed. The phone cannot be changed here."""

    # Unknown fields (``phone`` included) are a 422, not silently ignored.
    model_config = ConfigDict(extra="forbid")

    full_name: FullName | None = None
    email: Email | None = Field(default=None, description="Send null to remove the email.")
    preferred_language: Language | None = None

    @model_validator(mode="after")
    def _not_null(self) -> Self:
        for name in ("full_name", "preferred_language"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self
