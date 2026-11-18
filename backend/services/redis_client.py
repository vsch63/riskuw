"""
backend/services/redis_client.py
Redis client for caching and rate limiting.
"""
import redis.asyncio as redis
from backend.config import cfg

_redis: redis.Redis | None = None


async def get_redis() -> redis.Redis:
    """Get or create the Redis client."""
    global _redis
    if _redis is None:
        _redis = redis.from_url(
            cfg.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis