"""Audit trail for admin actions. Every admin endpoint that changes data calls
``record_admin_action`` in the same transaction as the change, so the change
and its audit row are committed (or rolled back) together.
"""

import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit import repository
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.models import AuditLog


async def record_admin_action(
    session: AsyncSession,
    actor: AdminActor,
    *,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID,
    before: Mapping[str, Any] | None,
    after: Mapping[str, Any] | None,
) -> AuditLog:
    """Insert one audit row. ``before`` / ``after`` must be JSON-serialisable.

    Keep them to the fields the action changes, and never put secrets or
    full phone numbers in them.
    """
    return await repository.add(
        session,
        AuditLog(
            actor_user_id=actor.user.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before=dict(before) if before is not None else None,
            after=dict(after) if after is not None else None,
            ip=actor.ip,
        ),
    )
