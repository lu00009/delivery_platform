import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.users.models import Language, UserStatus

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class CustomerSummaryOut(BaseModel):
    id: uuid.UUID
    phone: str | None
    full_name: str | None
    email: str | None
    status: UserStatus
    order_count: int
    last_login_at: datetime | None
    created_at: datetime


class CustomerDetailOut(CustomerSummaryOut):
    preferred_language: Language
    phone_verified: bool
    delivered_count: int
    cancelled_count: int
    spent_santim: int = Field(description="Total paid for delivered orders.")
    last_order_at: datetime | None
    updated_at: datetime


class CustomerSuspendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Reason = Field(description="Kept in the audit log; not shown to the customer.")
