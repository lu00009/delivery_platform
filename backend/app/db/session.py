from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

POOL_SIZE = 10
MAX_OVERFLOW = 20
POOL_RECYCLE_SECONDS = 1800


@lru_cache
def get_engine() -> AsyncEngine:
    """Process-wide async engine. Creating it does not open a connection."""
    return create_async_engine(
        get_settings().database_url,
        pool_size=POOL_SIZE,
        max_overflow=MAX_OVERFLOW,
        pool_pre_ping=True,
        pool_recycle=POOL_RECYCLE_SECONDS,
    )


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: objects stay readable after commit without a
    # lazy reload, which async sessions cannot do implicitly.
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session(
    sessionmaker: Annotated[async_sessionmaker[AsyncSession], Depends(get_sessionmaker)],
) -> AsyncIterator[AsyncSession]:
    """One session (one transaction) per request.

    Commits if the endpoint returns, rolls back if it raises anything. Use it
    through ``SessionDep`` so the commit happens before the response is sent:
    a failed commit then becomes an error response instead of a 2xx for data
    that was never saved.
    """
    async with sessionmaker() as session:
        try:
            yield session
        except BaseException:
            await session.rollback()
            raise
        await session.commit()


SessionDep = Annotated[AsyncSession, Depends(get_session, scope="function")]
