"""
Rate limiting for API endpoints
Redis-backed with in-memory fallback
"""

import os
import time
from typing import Optional
from collections import defaultdict

from fastapi import HTTPException, Request, status

from core.logging_config import get_logger
from core.redis_client import get_redis, is_redis_available

logger = get_logger(__name__)


class RateLimiter:
    """
    Sliding window rate limiter.
    Uses Redis when available, falls back to in-memory.
    """

    def __init__(self, max_requests: int = 0, window_seconds: int = 60):
        # 0 means use env default
        self.max_requests = max_requests or int(os.getenv("RATE_LIMIT_CHAT_RPM", "30"))
        self.window_seconds = window_seconds
        # In-memory fallback: {identifier: [timestamps]}
        self._memory: dict = defaultdict(list)

    def _get_identifier(self, request: Request, user: Optional[dict] = None) -> str:
        """Get rate limit identifier from JWT user or client IP."""
        if user and user.get("sub"):
            return f"user:{user['sub']}"
        # Fallback to IP
        client_ip = request.client.host if request.client else "unknown"
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            client_ip = forwarded.split(",")[0].strip()
        return f"ip:{client_ip}"

    async def __call__(self, request: Request):
        """FastAPI dependency - check rate limit."""
        identifier = self._get_identifier(request)
        allowed = await self._check_rate_limit(identifier)

        if not allowed:
            logger.warning("Rate limit exceeded", extra={"identifier": identifier})
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(self.window_seconds)},
            )

    async def _check_rate_limit(self, identifier: str) -> bool:
        """Check if request is within rate limit."""
        redis = await get_redis()

        if redis:
            return await self._check_redis(redis, identifier)
        return self._check_memory(identifier)

    async def _check_redis(self, redis, identifier: str) -> bool:
        """Redis-backed sliding window counter."""
        key = f"ratelimit:{identifier}"
        now = time.time()
        window_start = now - self.window_seconds

        pipe = redis.pipeline()
        # Remove old entries
        pipe.zremrangebyscore(key, 0, window_start)
        # Count current window
        pipe.zcard(key)
        # Add current request
        pipe.zadd(key, {str(now): now})
        # Set TTL
        pipe.expire(key, self.window_seconds)
        results = await pipe.execute()

        current_count = results[1]
        return current_count < self.max_requests

    def _check_memory(self, identifier: str) -> bool:
        """In-memory fallback rate limiter."""
        now = time.time()
        window_start = now - self.window_seconds

        # Clean old entries
        self._memory[identifier] = [
            ts for ts in self._memory[identifier] if ts > window_start
        ]

        if len(self._memory[identifier]) >= self.max_requests:
            return False

        self._memory[identifier].append(now)
        return True


# Pre-configured rate limiter for chat endpoint
chat_rate_limiter = RateLimiter()
