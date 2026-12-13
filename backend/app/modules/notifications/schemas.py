import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.notifications.models import NotificationKind
from app.modules.users.models import Language


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: NotificationKind
    title: str
    body: str
    language: Language
    order_id: uuid.UUID | None
    data: dict[str, str] = Field(
        description="What the push carried: type, event_id, order_id, short_code, and for "
        "new_offer offer_id and expires_at."
    )
    pushed: bool = Field(description="True once at least one of the user's devices took the push.")
    created_at: datetime
