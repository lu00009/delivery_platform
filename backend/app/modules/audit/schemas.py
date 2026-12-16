import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AuditActorOut(BaseModel):
    id: uuid.UUID
    full_name: str | None
    email: str | None


class AuditLogOut(BaseModel):
    id: uuid.UUID
    actor: AuditActorOut
    action: str = Field(examples=["merchant.approve"])
    entity_type: str = Field(examples=["merchant"])
    entity_id: uuid.UUID
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    ip: str | None
    created_at: datetime
