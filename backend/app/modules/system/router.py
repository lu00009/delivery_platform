from typing import Annotated

from fastapi import APIRouter, Depends
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.errors import ErrorResponse
from app.core.redis import get_redis
from app.db.session import get_engine
from app.modules.system import service
from app.modules.system.schemas import HealthResponse, ReadinessResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness: the process is up and serving. Checks no dependencies."""
    return HealthResponse(status="ok")


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ErrorResponse, "description": "A dependency is unavailable"}},
)
async def ready(
    engine: Annotated[AsyncEngine, Depends(get_engine)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> ReadinessResponse:
    """Readiness: the database answers SELECT 1 and Redis answers PING."""
    checks = await service.check_readiness(engine, redis)
    return ReadinessResponse(status="ready", checks=checks)
