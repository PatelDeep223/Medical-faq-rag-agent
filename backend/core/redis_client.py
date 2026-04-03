"""
Redis connection management
Provides async Redis client with graceful fallback
"""

import os
from typing import Optional
from core.logging_config import get_logger

logger = get_logger(__name__)

_redis_client = None
_redis_available = False


async def init_redis() -> bool:
    """Initialize Redis connection. Returns True if successful."""
    global _redis_client, _redis_available

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    try:
        import redis.asyncio as aioredis

        _redis_client = aioredis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=3,
            retry_on_timeout=True,
        )
        # Test connection
        await _redis_client.ping()
        _redis_available = True
        logger.info("Redis connection established", extra={"url": redis_url.split("@")[-1]})
        return True
    except Exception as e:
        logger.warning("Redis not available, using in-memory fallback", extra={"error": str(e)})
        _redis_client = None
        _redis_available = False
        return False


async def get_redis():
    """Get the Redis client instance. Returns None if not available."""
    return _redis_client if _redis_available else None


async def close_redis():
    """Close Redis connection."""
    global _redis_client, _redis_available
    if _redis_client:
        await _redis_client.close()
        _redis_client = None
        _redis_available = False
        logger.info("Redis connection closed")


def is_redis_available() -> bool:
    """Check if Redis is available."""
    return _redis_available
