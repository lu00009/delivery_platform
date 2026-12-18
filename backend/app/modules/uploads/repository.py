import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.uploads.models import Upload


async def add(session: AsyncSession, upload: Upload) -> Upload:
    session.add(upload)
    await session.flush()
    return upload


async def get_for_owner(
    session: AsyncSession, owner_user_id: uuid.UUID, object_key: str, *, for_update: bool = False
) -> Upload | None:
    """The upload only if ``owner_user_id`` made it."""
    statement = select(Upload).where(
        Upload.object_key == object_key, Upload.owner_user_id == owner_user_id
    )
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return await session.scalar(statement)


async def save(session: AsyncSession, upload: Upload) -> Upload:
    await session.flush()
    return upload


async def content_types(session: AsyncSession, object_keys: list[str]) -> dict[str, str]:
    """``object_key -> content_type`` for the uploads among ``object_keys``."""
    if not object_keys:
        return {}
    rows = await session.execute(
        select(Upload.object_key, Upload.content_type).where(Upload.object_key.in_(object_keys))
    )
    return {key: content_type for key, content_type in rows}
