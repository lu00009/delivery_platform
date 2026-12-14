import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.ids import uuid7
from app.modules.idempotency.models import IdempotencyKey


async def claim(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    scope: str,
    key: str,
    request_hash: str,
    now: datetime,
    expires_at: datetime,
) -> uuid.UUID | None:
    """Insert the key, or take over an expired one; the row id, or None if the key is live.

    A concurrent request with the same key waits here, on the unique index,
    until the first one's transaction ends: if it committed, this returns
    None and the caller reads its stored response; if it rolled back, this
    inserts and proceeds.
    """
    statement = insert(IdempotencyKey).values(
        id=uuid7(),
        user_id=user_id,
        scope=scope,
        key=key,
        request_hash=request_hash,
        expires_at=expires_at,
    )
    upsert = statement.on_conflict_do_update(
        index_elements=[IdempotencyKey.user_id, IdempotencyKey.scope, IdempotencyKey.key],
        set_={
            "request_hash": statement.excluded.request_hash,
            "response_status": None,
            "response_body": None,
            "expires_at": statement.excluded.expires_at,
            "created_at": now,
            "updated_at": now,
        },
        where=IdempotencyKey.expires_at <= now,
    ).returning(IdempotencyKey.id)
    result = await session.execute(upsert)
    return result.scalar_one_or_none()


async def get(
    session: AsyncSession, *, user_id: uuid.UUID, scope: str, key: str
) -> IdempotencyKey | None:
    return await session.scalar(
        select(IdempotencyKey)
        .where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.scope == scope,
            IdempotencyKey.key == key,
        )
        .execution_options(populate_existing=True)
    )


async def store_response(
    session: AsyncSession, key_id: uuid.UUID, *, status: int, body: dict[str, Any]
) -> None:
    await session.execute(
        update(IdempotencyKey)
        .where(IdempotencyKey.id == key_id)
        .values(response_status=status, response_body=body)
        .execution_options(synchronize_session=False)
    )


async def delete_expired(session: AsyncSession, now: datetime, limit: int) -> int:
    """Delete up to ``limit`` keys past ``expires_at``, skipping rows another transaction holds."""
    batch = (
        select(IdempotencyKey.id)
        .where(IdempotencyKey.expires_at < now)
        .order_by(IdempotencyKey.expires_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    result = await session.execute(
        delete(IdempotencyKey)
        .where(IdempotencyKey.id.in_(batch))
        .execution_options(synchronize_session=False)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]
