"""
rate_limit.py — Token-bucket rate limiting + per-tenant daily quotas (Tier1).

Redis-backed sliding window per subject (user/IP) + daily counter per tenant.
Falls back to in-memory if Redis is unavailable (degraded mode, logged as warning).

Production note: In-memory fallback is for single-process dev only.
Multi-worker production deployments MUST have Redis configured.
"""
import asyncio
import logging
import time
from collections import defaultdict, deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from backend.config import cfg

logger = logging.getLogger("uw_platform")

# Redis connection (lazy init)
_redis = None
_redis_unavailable = False

# Lua script for atomic sliding window check-and-add
# Returns (allowed: bool, count_after_add: int, retry_after: int)
_LUA_SLIDING_WINDOW = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local ttl = tonumber(ARGV[4])

-- Remove expired entries
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)

-- Count current entries
local count = redis.call('ZCARD', key)

if count >= limit then
    return {0, count, window + 1}
end

-- Add current request
redis.call('ZADD', key, now, tostring(now))
redis.call('EXPIRE', key, ttl)

return {1, count + 1, 0}
"""

# In-memory storage with per-key locks for thread safety
_buckets = defaultdict(deque)
_bucket_locks = defaultdict(asyncio.Lock)
_tenant_usage = defaultdict(int)
_tenant_day = {}
_tenant_lock = asyncio.Lock()


def _get_redis():
    global _redis, _redis_unavailable
    if _redis_unavailable:
        return None
    if _redis is not None:
        return _redis
    redis_url = cfg.redis_url
    if not redis_url:
        _redis_unavailable = True
        logger.warning("No REDIS_URL configured - using in-memory rate limiting (single-process only)")
        return None
    try:
        import redis as redis_lib
        _redis = redis_lib.from_url(redis_url, decode_responses=True,
                                     socket_connect_timeout=3, socket_timeout=3)
        _redis.ping()
        # Register Lua script
        _redis.script_load(_LUA_SLIDING_WINDOW)
        logger.info("Redis connected for rate limiting", extra={"url": redis_url})
        return _redis
    except Exception as exc:
        _redis_unavailable = True
        logger.warning("Redis unavailable - falling back to in-memory",
                        extra={"error": str(exc)})
        return None


def _get_client_ip(request: Request) -> str:
    """Extract real client IP, handling X-Forwarded-For when behind proxy."""
    # Check X-Forwarded-For header (set by nginx/proxy)
    # Format: "client, proxy1, proxy2" - we want the first (original client)
    xff = request.headers.get("X-Forwarded-For")
    if xff:
        # Take the first IP in the chain (original client)
        return xff.split(",")[0].strip()
    # Fallback to direct client host
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if not cfg.rate_limit_enabled:
            return await call_next(request)

        uid = getattr(request.state, "user_id", None)
        tid = getattr(request.state, "tenant_id", "") or "anon"
        # Use real client IP when behind proxy, not the proxy's IP
        subject = uid or _get_client_ip(request)
        key = f"{tid}:{subject}"
        now = time.time()
        window = cfg.rate_window_seconds
        limit = cfg.rate_per_minute
        today = time.strftime("%Y-%m-%d")
        r = _get_redis()

        # Per-tenant daily quota
        if cfg.rate_tenant_daily_quota:
            if r is not None:
                try:
                    tk = f"rl:tenant:{tid}:{today}"
                    count = r.incr(tk)
                    if count == 1:
                        r.expire(tk, 86400)
                    if count > cfg.rate_tenant_daily_quota:
                        return JSONResponse(status_code=429,
                            content={"detail": "Tenant daily quota exceeded"})
                except Exception as exc:
                    logger.error("Redis tenant quota error - failing closed",
                                 extra={"error": str(exc), "tenant": tid})
                    return JSONResponse(status_code=503,
                        content={"detail": "Rate limit service temporarily unavailable"})
            else:
                async with _tenant_lock:
                    if _tenant_day.get(tid) != today:
                        _tenant_usage[tid] = 0
                        _tenant_day[tid] = today
                    _tenant_usage[tid] += 1
                    if _tenant_usage[tid] > cfg.rate_tenant_daily_quota:
                        return JSONResponse(status_code=429,
                            content={"detail": "Tenant daily quota exceeded"})

        # Sliding window per subject
        if r is not None:
            return await self._redis_limit(request, r, key, now, window, limit, call_next)
        return await self._memory_limit(request, key, now, window, limit, call_next)

    async def _redis_limit(self, request, r, key, now, window, limit, call_next):
        rk = f"rl:win:{key}"
        try:
            # Execute atomic Lua script (script is cached in Redis after first load)
            result = r.evalsha(r.script_load(_LUA_SLIDING_WINDOW), 1, rk, now, window, limit, window + 10)
            allowed = bool(result[0])
            count = int(result[1])
            retry_after = int(result[2])

            if not allowed:
                return JSONResponse(status_code=429,
                    content={"detail": "Rate limit exceeded", "retry_after": retry_after},
                    headers={"Retry-After": str(retry_after)})

            resp = await call_next(request)
            resp.headers["X-RateLimit-Limit"] = str(limit)
            resp.headers["X-RateLimit-Remaining"] = str(max(0, limit - count))
            return resp
        except Exception as exc:
            # Fail closed: if Redis errors, reject request rather than allowing unlimited
            logger.error("Redis rate limit error - failing closed",
                          extra={"error": str(exc), "key": key})
            return JSONResponse(status_code=503,
                content={"detail": "Rate limit service temporarily unavailable"})

    async def _memory_limit(self, request, key, now, window, limit, call_next):
        # Use per-key lock to prevent race conditions in async context
        async with _bucket_locks[key]:
            bucket = _buckets[key]
            while bucket and bucket[0] < now - window:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = int(window - (now - bucket[0])) + 1
                return JSONResponse(status_code=429,
                    content={"detail": "Rate limit exceeded", "retry_after": retry_after},
                    headers={"Retry-After": str(retry_after)})
            bucket.append(now)
            resp = await call_next(request)
            resp.headers["X-RateLimit-Limit"] = str(limit)
            resp.headers["X-RateLimit-Remaining"] = str(max(0, limit - len(bucket)))
            return resp