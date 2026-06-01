from __future__ import annotations

import itertools
import time

import redis.asyncio as aioredis

from app.core.logging import get_logger

logger = get_logger(__name__)

# Module-level counter guarantees a unique member per request within the process,
# preventing zadd score collisions when two requests arrive in the same microsecond.
_member_counter = itertools.count()

# Atomic Lua script: remove stale entries, record the current request, count,
# set TTL, then return {1, 0} (allowed) or {0, retry_after_seconds} (blocked).
# All six operations run inside one Redis round-trip with no race conditions.
_SLIDING_WINDOW_LUA = """
local key         = KEYS[1]
local limit       = tonumber(ARGV[1])
local window      = tonumber(ARGV[2])
local now         = tonumber(ARGV[3])
local member      = ARGV[4]
local window_start = now - window

redis.call('zremrangebyscore', key, '-inf', window_start)
redis.call('zadd', key, now, member)
local count = redis.call('zcard', key)
redis.call('expire', key, math.ceil(window) + 1)

if count > limit then
    local oldest       = redis.call('zrange', key, 0, 0, 'WITHSCORES')
    local oldest_score = tonumber(oldest[2])
    if oldest_score then
        local retry_after = math.ceil(oldest_score + window - now)
        return {0, math.max(retry_after, 1)}
    end
    return {0, window}
else
    return {1, 0}
end
"""


class SlidingWindowRateLimiter:
    """Redis sorted-set sliding window rate limiter.

    Accepts an externally managed Redis client so it can be used from both
    FastAPI request handlers and background workers without owning a connection.
    """

    def __init__(
        self,
        redis_client: aioredis.Redis,  # type: ignore[type-arg]
        requests: int,
        window_seconds: int,
    ) -> None:
        self._redis = redis_client
        self._requests = requests
        self._window = window_seconds

    async def is_allowed(self, key: str) -> tuple[bool, int]:
        """Record one request attempt and decide whether it is allowed.

        Returns (True, 0) when allowed, (False, retry_after_seconds) when blocked.
        """
        now = time.time()
        member = f"{now:.6f}-{next(_member_counter)}"

        result: list[int] = await self._redis.eval(  # type: ignore[attr-defined]
            _SLIDING_WINDOW_LUA,
            1,           # numkeys
            key,         # KEYS[1]
            str(self._requests),  # ARGV[1]
            str(self._window),    # ARGV[2]
            f"{now:.6f}",         # ARGV[3]
            member,               # ARGV[4]
        )

        allowed = bool(result[0])
        retry_after = int(result[1])

        if not allowed:
            logger.warning("rate_limit_exceeded", key=key, retry_after=retry_after)

        return allowed, retry_after

    async def get_remaining(self, key: str) -> int:
        """Return how many requests are still available in the current window."""
        now = time.time()
        window_start = now - self._window
        count: int = await self._redis.zcount(key, window_start, "+inf")  # type: ignore[assignment]
        return max(0, self._requests - count)
