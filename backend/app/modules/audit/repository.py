import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog
from app.modules.users.models import User


async def add(session: AsyncSession, entry: AuditLog) -> AuditLog:
    session.add(entry)
    await session.flush()
    return entry


async def list_entries(
    session: AsyncSession,
    *,
    actor_user_id: uuid.UUID | None,
    actor_q: str | None,
    entity_type: str | None,
    entity_id: uuid.UUID | None,
    action: str | None,
    start: datetime | None,
    end: datetime | None,
    newest_first: bool,
    limit: int,
    offset: int,
) -> list[tuple[AuditLog, User]]:
    """Audit rows with their actor, filtered; ``[start, end)`` on ``created_at``."""
    statement = select(AuditLog, User).join(User, User.id == AuditLog.actor_user_id)
    if actor_user_id is not None:
        statement = statement.where(AuditLog.actor_user_id == actor_user_id)
    if actor_q:
        statement = statement.where(
            or_(
                User.email.icontains(actor_q, autoescape=True),
                User.full_name.icontains(actor_q, autoescape=True),
            )
        )
    if entity_type is not None:
        statement = statement.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        statement = statement.where(AuditLog.entity_id == entity_id)
    if action is not None:
        statement = statement.where(AuditLog.action == action)
    if start is not None:
        statement = statement.where(AuditLog.created_at >= start)
    if end is not None:
        statement = statement.where(AuditLog.created_at < end)
    order = (
        (AuditLog.created_at.desc(), AuditLog.id.desc())
        if newest_first
        else (AuditLog.created_at.asc(), AuditLog.id.asc())
    )
    result = await session.execute(statement.order_by(*order).limit(limit).offset(offset))
    return [(entry, user) for entry, user in result]


async def entity_types(session: AsyncSession) -> list[str]:
    result = await session.scalars(
        select(AuditLog.entity_type).distinct().order_by(AuditLog.entity_type)
    )
    return list(result)
