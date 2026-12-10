"""Fixed-window rate limits in Redis.

``hit`` checks several limits and counts the request against all of them in
one atomic step (a Lua script): either every counter is incremented, or the
request is refused and none is. So a request refused by one limit (say, per
IP) does not use up another (say, per phone).
"""

from dataclasses import dataclass

from redis.asyncio import Redis

from app.core.errors import RateLimited

# KEYS: counter keys. ARGV: limit_1, window_1, limit_2, window_2, ...
# Returns 0 if allowed (all counters incremented), else seconds until the
# longest-blocking window resets.
_HIT_SCRIPT = """
local retry_after = 0
for i, key in ipairs(KEYS) do
  local limit = tonumber(ARGV[2 * i - 1])
  local count = tonumber(redis.call('GET', key) or '0')
  if count >= limit then
    local ttl = redis.call('TTL', key)
    if ttl < 1 then ttl = 1 end
    if ttl > retry_after then retry_after = ttl end
  end
end
if retry_after > 0 then
  return retry_after
end
for i, key in ipairs(KEYS) do
  if redis.call('INCR', key) == 1 then
    redis.call('EXPIRE', key, tonumber(ARGV[2 * i]))
  end
end
return 0
"""


@dataclass(frozen=True)
class Limit:
    key: str
    max_requests: int
    window_seconds: int


async def hit(redis: Redis, *limits: Limit) -> None:
    """Count one request against every limit, or raise ``RateLimited`` if any is full.

    ``RateLimited.details["retry_after"]`` is the number of seconds to wait.
    """
    args: list[int] = []
    for limit in limits:
        args += [limit.max_requests, limit.window_seconds]
    retry_after = int(
        await redis.eval(_HIT_SCRIPT, len(limits), *(limit.key for limit in limits), *args)
    )
    if retry_after > 0:
        raise RateLimited(details={"retry_after": retry_after})
