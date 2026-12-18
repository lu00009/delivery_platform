from typing import Annotated, Any

from fastapi import APIRouter, Depends
from redis.asyncio import Redis

from app.core.errors import ErrorResponse
from app.core.redis import get_redis
from app.db.session import SessionDep
from app.modules.admins.dependencies import OverviewView
from app.modules.browse.router import NowDep
from app.modules.stats import service
from app.modules.stats.schemas import OverviewOut

admin_router = APIRouter(prefix="/admin/stats", tags=["admin: stats"])

RedisDep = Annotated[Redis, Depends(get_redis)]


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {code: {"model": ErrorResponse} for code in statuses}


@admin_router.get("/overview", response_model=OverviewOut, responses=_errors(401, 403))
async def get_overview(
    _: OverviewView, session: SessionDep, redis: RedisDep, now: NowDep
) -> OverviewOut:
    """Totals and today's activity for the admin dashboard. Cached for 30 s
    (``generated_at`` says when the numbers were computed)."""
    return await service.overview(session, redis, now)
