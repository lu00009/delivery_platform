"""Audit trail for admin actions. Every admin endpoint that changes data calls
``record_admin_action`` in the same transaction as the change, so the change
and its audit row are committed (or rolled back) together.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import Page, PageParams
from app.modules.audit import repository
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.errors import InvalidDateRange
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import AuditActorOut, AuditLogOut

# Same as app.modules.browse.service.LOCAL_TIMEZONE (not imported: browse imports
# modules that record audit rows).
LOCAL_TIMEZONE = ZoneInfo("Africa/Addis_Ababa")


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


# ---------------------------------------------------------------------------
# Reading the trail


class AuditSort(StrEnum):
    CREATED_AT = "created_at"
    CREATED_AT_DESC = "-created_at"


@dataclass(frozen=True)
class AuditFilters:
    actor_user_id: uuid.UUID | None = None
    actor: str | None = None
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    action: str | None = None
    from_date: date | None = None
    to_date: date | None = None


def _local_midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=LOCAL_TIMEZONE)


async def list_entries(
    session: AsyncSession, filters: AuditFilters, sort: AuditSort, page: PageParams
) -> Page[AuditLogOut]:
    """Audit rows, newest first by default.

    ``from_date`` / ``to_date`` are local days, inclusive.
    """
    if filters.from_date and filters.to_date and filters.from_date > filters.to_date:
        raise InvalidDateRange()
    rows = await repository.list_entries(
        session,
        actor_user_id=filters.actor_user_id,
        actor_q=filters.actor,
        entity_type=filters.entity_type,
        entity_id=filters.entity_id,
        action=filters.action,
        start=_local_midnight(filters.from_date) if filters.from_date else None,
        end=_local_midnight(filters.to_date + timedelta(days=1)) if filters.to_date else None,
        newest_first=sort is AuditSort.CREATED_AT_DESC,
        limit=page.fetch_limit,
        offset=page.offset,
    )
    return page.build(
        [
            AuditLogOut(
                id=entry.id,
                actor=AuditActorOut(id=user.id, full_name=user.full_name, email=user.email),
                action=entry.action,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                before=entry.before,
                after=entry.after,
                ip=str(entry.ip) if entry.ip is not None else None,
                created_at=entry.created_at,
            )
            for entry, user in rows
        ]
    )


async def entity_types(session: AsyncSession) -> list[str]:
    return await repository.entity_types(session)
