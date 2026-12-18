"""The admin overview: platform totals and today's activity, cached for 30 s.

"Today" is the current Africa/Addis_Ababa day. Orders count by the time they
were placed; deliveries and cancellations by the time the order moved to
``delivered`` / ``cancelled``. The cache is an optimisation only: a Redis
error is logged and the numbers are computed from the database.
"""

from datetime import datetime, time, timedelta

import structlog
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.browse.service import LOCAL_TIMEZONE
from app.modules.orders.models import OrderStatus
from app.modules.stats import repository
from app.modules.stats.schemas import OverviewOut, StatusCount

logger = structlog.get_logger(__name__)

CACHE_KEY = "admin:stats:overview"
CACHE_TTL_SECONDS = 30


async def overview(session: AsyncSession, redis: Redis, now: datetime) -> OverviewOut:
    cached = await _read_cache(redis)
    if cached is not None and cached.day == now.astimezone(LOCAL_TIMEZONE).date():
        return cached
    result = await compute_overview(session, now)
    await _write_cache(redis, result)
    return result


async def compute_overview(session: AsyncSession, now: datetime) -> OverviewOut:
    day = now.astimezone(LOCAL_TIMEZONE).date()
    start = datetime.combine(day, time.min, tzinfo=LOCAL_TIMEZONE)
    end = start + timedelta(days=1)

    by_status = await repository.orders_by_status(session, start, end)
    approved, online = await repository.count_couriers(session)
    delivered, sales = await repository.transitions(session, OrderStatus.DELIVERED, start, end)
    cancelled, _ = await repository.transitions(session, OrderStatus.CANCELLED, start, end)
    return OverviewOut(
        generated_at=now,
        day=day,
        customers_total=await repository.count_customers(session),
        merchants_approved=await repository.count_approved_merchants(session),
        couriers_approved=approved,
        couriers_online=online,
        orders_today=sum(by_status.values()),
        orders_today_by_status=[
            StatusCount(status=status, count=by_status.get(status, 0)) for status in OrderStatus
        ],
        deliveries_completed_today=delivered,
        orders_cancelled_today=cancelled,
        sales_today_santim=sales,
        platform_earnings_today_santim=await repository.platform_ledger_change(session, start, end),
        orders_needing_attention=await repository.count_needing_attention(session),
    )


async def _read_cache(redis: Redis) -> OverviewOut | None:
    try:
        raw = await redis.get(CACHE_KEY)
    except RedisError as exc:
        logger.warning("admin_overview_cache_read_failed", error=type(exc).__name__)
        return None
    if raw is None:
        return None
    try:
        return OverviewOut.model_validate_json(raw)
    except ValidationError:
        logger.warning("admin_overview_cache_entry_invalid")
        return None


async def _write_cache(redis: Redis, value: OverviewOut) -> None:
    try:
        await redis.set(CACHE_KEY, value.model_dump_json(), ex=CACHE_TTL_SECONDS)
    except RedisError as exc:
        logger.warning("admin_overview_cache_write_failed", error=type(exc).__name__)
