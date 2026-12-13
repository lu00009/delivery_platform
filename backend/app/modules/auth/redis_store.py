"""Auth state that lives in Redis: OTP codes and admin login failures.

Keys:
    auth:otp:{purpose}:{phone}          hash {hash, attempts}, TTL = OTP lifetime
    auth:admin_fail:{email}             failed admin logins in the current window
    auth:admin_lock:{email}             present while the admin account is locked
"""

from enum import IntEnum

from redis.asyncio import Redis

OTP_TTL_SECONDS = 5 * 60
OTP_MAX_ATTEMPTS = 5

ADMIN_MAX_FAILURES = 10
ADMIN_LOCK_SECONDS = 15 * 60
ADMIN_FAILURE_WINDOW_SECONDS = 15 * 60


def otp_key(purpose: str, phone: str) -> str:
    return f"auth:otp:{purpose}:{phone}"


def admin_fail_key(email: str) -> str:
    return f"auth:admin_fail:{email.lower()}"


def admin_lock_key(email: str) -> str:
    return f"auth:admin_lock:{email.lower()}"


# ---------------------------------------------------------------------------
# OTP


class OtpCheck(IntEnum):
    MATCH = 1
    MISMATCH = 0
    MISSING = -1  # never requested, expired, used, or invalidated
    EXHAUSTED = -2  # this wrong attempt was the last one; the code is now gone


# KEYS[1]: otp key. ARGV[1]: hash of the submitted code, ARGV[2]: max attempts.
# Returns {OtpCheck, attempts_remaining}. A match deletes the code (single use).
_CHECK_OTP_SCRIPT = """
local stored = redis.call('HGET', KEYS[1], 'hash')
if not stored then
  return {-1, 0}
end
if stored == ARGV[1] then
  redis.call('DEL', KEYS[1])
  return {1, 0}
end
local attempts = redis.call('HINCRBY', KEYS[1], 'attempts', 1)
local remaining = tonumber(ARGV[2]) - attempts
if remaining <= 0 then
  redis.call('DEL', KEYS[1])
  return {-2, 0}
end
return {0, remaining}
"""


async def store_otp(redis: Redis, *, purpose: str, phone: str, code_hash: str) -> None:
    """Store a new code, replacing any earlier one and its attempt count."""
    key = otp_key(purpose, phone)
    async with redis.pipeline(transaction=True) as pipe:
        pipe.delete(key)
        pipe.hset(key, mapping={"hash": code_hash, "attempts": 0})
        pipe.expire(key, OTP_TTL_SECONDS)
        await pipe.execute()


async def check_otp(
    redis: Redis, *, purpose: str, phone: str, code_hash: str
) -> tuple[OtpCheck, int]:
    """Atomically compare and count the attempt. Returns ``(result, attempts_remaining)``."""
    result, remaining = await redis.eval(
        _CHECK_OTP_SCRIPT, 1, otp_key(purpose, phone), code_hash, OTP_MAX_ATTEMPTS
    )
    return OtpCheck(int(result)), int(remaining)


async def delete_otp(redis: Redis, *, purpose: str, phone: str) -> None:
    await redis.delete(otp_key(purpose, phone))


# ---------------------------------------------------------------------------
# Admin login lockout

# KEYS[1]: failure counter, KEYS[2]: lock key.
# ARGV: max failures, failure window seconds, lock seconds.
# Returns the lock TTL in seconds if this failure locked the account, else 0.
_RECORD_FAILURE_SCRIPT = """
local failures = redis.call('INCR', KEYS[1])
if failures == 1 then
  redis.call('EXPIRE', KEYS[1], tonumber(ARGV[2]))
end
if failures >= tonumber(ARGV[1]) then
  redis.call('SET', KEYS[2], '1', 'EX', tonumber(ARGV[3]))
  redis.call('DEL', KEYS[1])
  return tonumber(ARGV[3])
end
return 0
"""


async def admin_lock_remaining(redis: Redis, email: str) -> int:
    """Seconds until the admin account unlocks; 0 if it is not locked."""
    ttl = int(await redis.ttl(admin_lock_key(email)))
    return max(ttl, 0)


async def record_admin_failure(redis: Redis, email: str) -> int:
    """Count a failed login. Returns the lock duration if it locked the account, else 0."""
    return int(
        await redis.eval(
            _RECORD_FAILURE_SCRIPT,
            2,
            admin_fail_key(email),
            admin_lock_key(email),
            ADMIN_MAX_FAILURES,
            ADMIN_FAILURE_WINDOW_SECONDS,
            ADMIN_LOCK_SECONDS,
        )
    )


async def clear_admin_failures(redis: Redis, email: str) -> None:
    await redis.delete(admin_fail_key(email))
