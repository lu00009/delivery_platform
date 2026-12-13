import pytest
from redis.asyncio import Redis

from app.core.errors import RateLimited
from app.core.rate_limit import Limit, hit


async def test_allows_up_to_the_limit_then_refuses(redis: Redis) -> None:
    limit = Limit("rl:test:a", 3, 60)
    for _ in range(3):
        await hit(redis, limit)

    with pytest.raises(RateLimited) as excinfo:
        await hit(redis, limit)

    assert 0 < excinfo.value.details["retry_after"] <= 60
    assert await redis.get("rl:test:a") == b"3"
    assert 0 < await redis.ttl("rl:test:a") <= 60


async def test_refused_request_counts_against_no_limit(redis: Redis) -> None:
    full = Limit("rl:test:full", 1, 60)
    other = Limit("rl:test:other", 10, 3600)
    await hit(redis, full)

    with pytest.raises(RateLimited):
        await hit(redis, other, full)

    assert await redis.get("rl:test:other") is None


async def test_retry_after_is_the_longest_blocking_window(redis: Redis) -> None:
    short = Limit("rl:test:short", 1, 60)
    long = Limit("rl:test:long", 1, 3600)
    await hit(redis, short, long)

    with pytest.raises(RateLimited) as excinfo:
        await hit(redis, short, long)

    assert excinfo.value.details["retry_after"] > 60
