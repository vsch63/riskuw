"""
rate_limit.py — Token-bucket rate limiting + per-tenant daily quotas (Tier1).

In-memory sliding window per subject (user/IP) + daily counter per tenant.
No external deps; multi-instance deployments need shared store (Redis) later.
"""
import time
from collections import defaultdict, deque
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from config import cfg


# In-memory stores (process-local). For multi-instance, replace with Redis.
_buckets: dict[str, deque] = defaultdict(deque)       # key -> timestamps
_tenant_usage: dict[str, int] = defaultdict(int)       # tenant_id -> count today
_tenant_day: dict[str, str] = {}                       # tenant_id -> date string


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Two-layer rate limiting:
    1. Per-tenant daily quota (configurable ceiling, 0 = unlimited)
    2. Per-subject sliding window (per user or per IP)
    """

    async def dispatch(self, request: Request, call_next):
        # 1. Identify subject: authenticated user_id > client IP
        uid = getattr(request.state, "user_id", None)
        tid = getattr(request.state, "tenant_id", "") or "anon"
        subject = uid or request.client.host
        key = f"{tid}:{subject}"

        # 2. Per-tenant daily quota check
        today = time.strftime("%Y-%m-%d")
        if _tenant_day.get(tid) != today:
            _tenant_usage[tid] = 0
            _tenant_day[tid] = today

        if cfg.rate_tenant_daily_quota and _tenant_usage[tid] >= cfg.rate_tenant_daily_quota:
            return JSONResponse(
                status_code=429,
                content={"detail": "Tenant daily quota exceeded"},
            )

        # 3. Sliding window per subject
        now = time.time()
        window = cfg.rate_window_seconds
        bucket = _buckets[key]

        # Evict timestamps outside the window
        while bucket and bucket[0] < now - window:
            bucket.popleft()

        limit = cfg.rate_per_minute
        if len(bucket) >= limit:
            retry_after = int(window - (now - bucket[0])) + 1
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded",
                    "retry_after": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )

        bucket.append(now)
        _tenant_usage[tid] += 1

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(0, limit - len(bucket)))
        return response