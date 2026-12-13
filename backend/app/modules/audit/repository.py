from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog


async def add(session: AsyncSession, entry: AuditLog) -> AuditLog:
    session.add(entry)
    await session.flush()
    return entry
