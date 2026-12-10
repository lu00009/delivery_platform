from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    """Process-wide async engine. Creating it does not open a connection."""
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)
