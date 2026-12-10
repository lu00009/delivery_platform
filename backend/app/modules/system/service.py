import asyncio

import structlog
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.errors import AppError
from app.modules.system.schemas import CheckStatus, ReadinessChecks

logger = structlog.get_logger(__name__)

# Each dependency check gives up after this long, so /ready answers quickly
# even when a dependency hangs instead of refusing connections.
CHECK_TIMEOUT_SECONDS = 2.0


class NotReady(AppError):
    default_code = "NOT_READY"
    default_message = "The service is not ready to handle requests."
    default_http_status = 503


async def _check_database(engine: AsyncEngine) -> CheckStatus:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS), engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception as exc:
        # The exception type only: messages can include connection details.
        logger.warning("readiness_check_failed", check="database", error=type(exc).__name__)
        return "error"
    return "ok"


async def _check_redis(redis: Redis) -> CheckStatus:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await redis.ping()
    except Exception as exc:
        logger.warning("readiness_check_failed", check="redis", error=type(exc).__name__)
        return "error"
    return "ok"


async def check_readiness(engine: AsyncEngine, redis: Redis) -> ReadinessChecks:
    """Check every dependency; raise ``NotReady`` (503) if any of them fails."""
    database, redis_status = await asyncio.gather(_check_database(engine), _check_redis(redis))
    checks = ReadinessChecks(database=database, redis=redis_status)
    if "error" in (checks.database, checks.redis):
        raise NotReady(details={"checks": checks.model_dump()})
    return checks
