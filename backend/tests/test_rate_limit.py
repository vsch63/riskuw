"""
backend/tests/test_rate_limit.py
──────────────────────────────────
Tests for Tier1 rate limiting middleware.

Verifies:
1. Sliding-window per subject (121st request → 429 when limit=120)
2. Per-tenant daily quota enforcement
3. Tenant quota resets on day change (mock time.strftime)
4. Rate limit headers are emitted on success
"""
from __future__ import annotations

import time
from collections import defaultdict, deque
from unittest import mock

import pytest
from fastapi.testclient import TestClient

from main import app
from backend.config import cfg
from backend.middleware import rate_limit as rl


@pytest.fixture(autouse=True)
def _reset_state():
    """Clear in-memory buckets before/after each test to avoid cross-contamination."""
    rl._buckets.clear()
    rl._tenant_usage.clear()
    rl._tenant_day.clear()
    rl._bucket_locks.clear()
    yield
    rl._buckets.clear()
    rl._tenant_usage.clear()
    rl._tenant_day.clear()
    rl._bucket_locks.clear()


@pytest.fixture
def limit_client(monkeypatch):
    """TestClient with rate limit forced low for fast tests."""
    # Enable rate limiting for this test and set low limits
    monkeypatch.setattr(cfg, "rate_per_minute", 5)
    monkeypatch.setattr(cfg, "rate_window_seconds", 60)
    monkeypatch.setattr(cfg, "rate_tenant_daily_quota", 0)
    monkeypatch.setattr(cfg, "rate_limit_enabled", True)
    # Also ensure Redis is not used - use object.__setattr__ for pydantic model
    object.__setattr__(cfg, "redis_url", "")
    # Reset redis unavailable flag
    rl._redis = None
    rl._redis_unavailable = True
    rl._buckets.clear()
    rl._tenant_usage.clear()
    rl._tenant_day.clear()
    rl._bucket_locks.clear()

    with TestClient(app) as c:
        yield c


def _send(client, n, auth=None):
    codes = []
    for _ in range(n):
        headers = auth or {}
        r = client.get("/health", headers=headers)
        codes.append(r.status_code)
    return codes


def test_sliding_window_allows_limit_then_429(limit_client):
    codes = _send(limit_client, 6)
    assert codes[:5] == [200, 200, 200, 200, 200]
    assert codes[5] == 429


def test_rate_limit_headers_on_success(limit_client):
    r = limit_client.get("/health")
    assert r.status_code == 200
    assert r.headers.get("X-RateLimit-Limit") == "5"
    assert r.headers.get("X-RateLimit-Remaining") in ("4", "3", "2", "1", "0")


def test_retry_after_header_on_429(limit_client):
    codes = _send(limit_client, 6)
    assert codes[5] == 429
    r = limit_client.get("/health")
    # Last response is the 429
    assert "Retry-After" in r.headers


def test_tenant_daily_quota_enforced(monkeypatch):
    """When quota is low, tenant hits 429 after exceeding daily ceiling."""
    monkeypatch.setattr(cfg, "rate_per_minute", 1000)           # no per-second limit hit
    monkeypatch.setattr(cfg, "rate_window_seconds", 60)
    monkeypatch.setattr(cfg, "rate_tenant_daily_quota", 3)       # tenant ceiling
    monkeypatch.setattr(cfg, "rate_limit_enabled", True)
    object.__setattr__(cfg, "redis_url", "")
    rl._redis = None
    rl._redis_unavailable = True

    with TestClient(app) as c:
        # Without auth the tenant is "anon"; quota 3 means 3 ok then 429
        codes = [c.get("/health").status_code for _ in range(5)]
        assert codes[0] == 200
        assert codes.count(429) >= 1


def test_tenant_quota_resets_on_new_day(monkeypatch):
    """Daily quota counter resets when the calendar day changes."""
    monkeypatch.setattr(cfg, "rate_per_minute", 1000)
    monkeypatch.setattr(cfg, "rate_window_seconds", 60)
    monkeypatch.setattr(cfg, "rate_tenant_daily_quota", 2)
    monkeypatch.setattr(cfg, "rate_limit_enabled", True)
    object.__setattr__(cfg, "redis_url", "")
    rl._redis = None
    rl._redis_unavailable = True

    calls = {"day": "2026-01-01"}

    def fake_strftime(fmt):
        return calls["day"]

    with mock.patch.object(time, "strftime", fake_strftime):
        with TestClient(app) as c:
            # Day 1: 2 ok then 429
            c1 = [c.get("/health").status_code for _ in range(3)]
            assert c1 == [200, 200, 429]
            # Flip to next day → quota resets
            calls["day"] = "2026-01-02"
            c2 = [c.get("/health").status_code for _ in range(3)]
            assert c2 == [200, 200, 429]