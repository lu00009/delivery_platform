import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.complaints.models import (
    DESCRIPTION_MAX_LENGTH,
    RESOLUTION_NOTE_MAX_LENGTH,
    ComplaintCategory,
    ComplaintEventType,
    ComplaintPartyRole,
    ComplaintStatus,
)

DescriptionText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=DESCRIPTION_MAX_LENGTH)
]
NoteText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=RESOLUTION_NOTE_MAX_LENGTH),
]


class ComplaintCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: uuid.UUID | None = Field(
        default=None, description="An order the caller is party to (customer, merchant, courier)."
    )
    category: ComplaintCategory
    description: DescriptionText


class ComplaintAssignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    admin_id: uuid.UUID | None = Field(
        default=None, description="The admin to assign; omitted, the caller takes it."
    )


class ComplaintStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ComplaintStatus
    resolution_note: NoteText | None = Field(
        default=None, description="Required for resolved and rejected; shown to the filer."
    )


class ComplaintEventOut(BaseModel):
    event_type: ComplaintEventType
    actor_role: ComplaintPartyRole
    from_status: ComplaintStatus | None
    to_status: ComplaintStatus | None
    assigned_admin_id: uuid.UUID | None
    note: str | None
    created_at: datetime


class ComplaintOut(BaseModel):
    id: uuid.UUID
    created_by_user_id: uuid.UUID
    created_by_role: ComplaintPartyRole
    order_id: uuid.UUID | None
    category: ComplaintCategory
    description: str
    status: ComplaintStatus
    assigned_admin_id: uuid.UUID | None
    resolution_note: str | None
    closed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ComplaintDetailOut(ComplaintOut):
    events: list[ComplaintEventOut] = Field(description="Oldest first.")
