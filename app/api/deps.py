from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

import redis.asyncio as aioredis
from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import RateLimitExceededError
from app.core.rate_limiter import SlidingWindowRateLimiter
from app.models.db import get_session

# redis-py's type stubs treat Redis as generic, but the class is not
# subscriptable at runtime — alias it so `Redis[bytes]` only appears to the
# type checker while runtime sees the plain class.
if TYPE_CHECKING:
    RedisClient = aioredis.Redis[bytes]
else:
    RedisClient = aioredis.Redis

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

get_db = get_session


# ---------------------------------------------------------------------------
# Redis
# ---------------------------------------------------------------------------


async def get_redis(request: Request) -> RedisClient:
    return request.app.state.redis  # type: ignore[no-any-return]


# ---------------------------------------------------------------------------
# Rate limiter
# ---------------------------------------------------------------------------


async def get_rate_limiter(
    redis_client: Annotated[RedisClient, Depends(get_redis)],
) -> SlidingWindowRateLimiter:
    return SlidingWindowRateLimiter(
        redis_client,
        requests=settings.rate_limit_requests,
        window_seconds=settings.rate_limit_window,
    )


async def _enforce_rate_limit(
    request: Request,
    limiter: Annotated[SlidingWindowRateLimiter, Depends(get_rate_limiter)],
) -> None:
    client_ip = request.client.host if request.client else "unknown"
    allowed, retry_after = await limiter.is_allowed(f"acoustid:{client_ip}")
    if not allowed:
        raise RateLimitExceededError(retry_after_seconds=retry_after)


# Typed dependency alias — routes declare it as `_: RateLimitDep` with no boilerplate.
RateLimitDep = Annotated[None, Depends(_enforce_rate_limit)]


# ---------------------------------------------------------------------------
# Typed shorthands for common injections
# ---------------------------------------------------------------------------

DbDep = Annotated[AsyncSession, Depends(get_db)]
RedisDep = Annotated[RedisClient, Depends(get_redis)]
