"""
backend/routers/rate_limits.py
──────────────────────────────
Rate limiting with per-tenant quotas (Tier1: security & trust).

Uses Redis-backed token bucket (sliding window) with configurable
per-tenant limits. Integrated via FastAPI dependency injection.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from deps import CurrentUser, get_current_user
from database import get_conn, release_conn
import redis.asyncio as redis

router = APIRouter(prefix="/rate-limits", tags=["rate-limits"])

# ── Redis client (lazy init) ──────────────────────────────────────────────────
_redis: Optional[redis.Redis] = None


async def get_redis() -> redis.Redis:
    global _redis
    if _redis is None:
        from backend.config import cfg
        _redis = redis.from_url(cfg.redis_url, encoding="utf-8", decode_responses=True)
    return _redis


# ── Models ────────────────────────────────────────────────────────────────────
@dataclass
class RateLimitConfig:
    """Per-endpoint rate limit configuration."""
    requests: int          # max requests
    window_seconds: int    # sliding window
    scope: str             # "tenant" | "user" | "ip" | "global"


# Default rate limits (can be overridden per-tenant via DB)
DEFAULT_LIMITS: dict[str, RateLimitConfig] = {
    "/auth/login": RateLimitConfig(requests=5, window_seconds=60, scope="ip"),
    "/auth/verify-mfa": RateLimitConfig(requests=5, window_seconds=60, scope="ip"),
    "/auth/mfa/setup": RateLimitConfig(requests=3, window_seconds=300, scope="user"),
    "/underwriting/evaluate": RateLimitConfig(requests=30, window_seconds=60, scope="tenant"),
    "/underwriting/evaluate-proposal": RateLimitConfig(requests=20, window_seconds=60, scope="tenant"),
    "/queue/decide": RateLimitConfig(requests=50, window_seconds=60, scope="tenant"),
    "/queue/aps/request": RateLimitConfig(requests=20, window_seconds=60, scope="tenant"),
    "/batch/jobs": RateLimitConfig(requests=10, window_seconds=60, scope="tenant"),
    "/sar-config/benefits": RateLimitConfig(requests=30, window_seconds=60, scope="tenant"),
    "/consent/requests": RateLimitConfig(requests=50, window_seconds=60, scope="tenant"),
    "/erasure/requests": RateLimitConfig(requests=10, window_seconds=300, scope="tenant"),
    "/retention/run": RateLimitConfig(requests=2, window_seconds=3600, scope="tenant"),
    "/siem/export": RateLimitConfig(requests=5, window_seconds=300, scope="tenant"),
    "default": RateLimitConfig(requests=100, window_seconds=60, scope="tenant"),
}


class TenantQuotaCreate(BaseModel):
    """Create/update tenant quota override."""
    endpoint: str = Field(..., description="API endpoint path (e.g., /underwriting/evaluate)")
    requests: int = Field(..., ge=1, le=10000, description="Max requests allowed")
    window_seconds: int = Field(..., ge=1, le=86400, description="Sliding window in seconds")


class TenantQuotaResponse(BaseModel):
    """Tenant quota response."""
    id: int
    tenant_id: str
    endpoint: str
    requests: int
    window_seconds: int
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


class RateLimitStatus(BaseModel):
    """Current rate limit status for a key."""
    key: str
    limit: int
    remaining: int
    reset_at: float
    scoped_to: str  # tenant_id, user_id, ip, or global


# ── Core rate limiting logic ──────────────────────────────────────────────────
async def check_rate_limit(
    request: Request,
    current: CurrentUser,
    redis_client: redis.Redis = Depends(get_redis),
) -> None:
    """
    FastAPI dependency to enforce rate limits.
    Raises 429 if limit exceeded.
    """
    path = request.url.path
    config = DEFAULT_LIMITS.get(path, DEFAULT_LIMITS["default"])

    # Determine scope key
    if config.scope == "tenant":
        scope_key = f"tenant:{current.tenant_id}"
    elif config.scope == "user":
        scope_key = f"user:{current.username}"
    elif config.scope == "ip":
        scope_key = f"ip:{request.client.host if request.client else 'unknown'}"
    else:
        scope_key = "global"

    # Redis key: rate_limit:{endpoint}:{scope_key}
    redis_key = f"rate_limit:{path}:{scope_key}"
    now = time.time()
    window_start = now - config.window_seconds

    # Sliding window: remove expired entries, count current
    pipe = redis_client.pipeline()
    pipe.zremrangebyscore(redis_key, 0, window_start)
    pipe.zcard(redis_key)
    pipe.zadd(redis_key, {str(now): now})
    pipe.expire(redis_key, config.window_seconds + 1)
    results = await pipe.execute()

    current_count = results[1]

    if current_count >= config.requests:
        # Get oldest entry to calculate reset time
        oldest = await redis_client.zrange(redis_key, 0, 0, withscores=True)
        reset_at = oldest[0][1] + config.window_seconds if oldest else now + config.window_seconds
        retry_after = int(reset_at - now) + 1

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for {path}. Limit: {config.requests} req/{config.window_seconds}s",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Limit": str(config.requests),
                     "X-RateLimit-Remaining": "0", "X-RateLimit-Reset": str(int(reset_at))},
        )

    # Add rate limit headers to response (via middleware or manually)
    request.state.rate_limit = RateLimitStatus(
        key=redis_key,
        limit=config.requests,
        remaining=config.requests - current_count - 1,
        reset_at=now + config.window_seconds,
        scoped_to=scope_key,
    )


def get_rate_limit_status(request: Request) -> Optional[RateLimitStatus]:
    """Get rate limit status from request state."""
    return getattr(request.state, "rate_limit", None)


# ── Admin endpoints for tenant quota management ───────────────────────────────
@router.get("/quotas", response_model=list[TenantQuotaResponse])
async def list_tenant_quotas(
    current: CurrentUser,
):
    """List all quota overrides for current tenant (admin only)."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin required")

    conn, release = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, tenant_id, endpoint, requests, window_seconds,
                   to_char(created_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') as created_at,
                   to_char(updated_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') as updated_at
            FROM tenant_rate_limit_quota
            WHERE tenant_id = %s
            ORDER BY endpoint
        """, (str(current.tenant_id),))
        rows = cur.fetchall()
        cur.close()
        return [TenantQuotaResponse(**dict(r)) for r in rows]
    finally:
        release(conn)


@router.post("/quotas", response_model=TenantQuotaResponse, status_code=201)
async def create_tenant_quota(
    payload: TenantQuotaCreate,
    current: CurrentUser,
):
    """Create or update a tenant quota override (admin only)."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin required")

    conn, release = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO tenant_rate_limit_quota (tenant_id, endpoint, requests, window_seconds)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (tenant_id, endpoint) DO UPDATE SET
                requests = EXCLUDED.requests,
                window_seconds = EXCLUDED.window_seconds,
                updated_at = NOW()
            RETURNING id, tenant_id, endpoint, requests, window_seconds,
                      to_char(created_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') as created_at,
                      to_char(updated_at, 'YYYY-MM-DD"T"HH24:MI:SS"Z"') as updated_at
        """, (str(current.tenant_id), payload.endpoint, payload.requests, payload.window_seconds))
        row = cur.fetchone()
        conn.commit()
        cur.close()
        return TenantQuotaResponse(**dict(row))
    finally:
        release(conn)


@router.delete("/quotas/{endpoint:path}")
async def delete_tenant_quota(
    endpoint: str,
    current: CurrentUser,
):
    """Delete a tenant quota override (admin only)."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin required")

    conn, release = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            DELETE FROM tenant_rate_limit_quota
            WHERE tenant_id = %s AND endpoint = %s
        """, (str(current.tenant_id), endpoint))
        deleted = cur.rowcount
        conn.commit()
        cur.close()
        if deleted == 0:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Quota not found")
        return {"deleted": True}
    finally:
        release(conn)


@router.get("/status")
async def get_rate_limit_status_endpoint(
    request: Request,
    current: CurrentUser,
):
    """Get current rate limit status for the requesting tenant/user."""
    status = get_rate_limit_status(request)
    if status:
        return status.dict()
    return {"message": "No rate limit info available for this request"}


# ── Migration helper ──────────────────────────────────────────────────────────
MIGRATION_SQL = """
-- Tenant rate limit quota overrides
CREATE TABLE IF NOT EXISTS tenant_rate_limit_quota (
    id                  SERIAL PRIMARY KEY,
    tenant_id           UUID NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    endpoint            VARCHAR(200) NOT NULL,
    requests            INTEGER NOT NULL CHECK (requests > 0),
    window_seconds      INTEGER NOT NULL CHECK (window_seconds > 0),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, endpoint)
);
CREATE INDEX IF NOT EXISTS idx_tenant_rate_limit_quota_tenant ON tenant_rate_limit_quota(tenant_id);
"""