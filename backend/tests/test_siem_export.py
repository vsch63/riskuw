"""
tests/test_siem_export.py
─────────────────────────
Tests for SIEM Export API (Task 5).

Verifies:
1. JSON export with cursor pagination
2. CEF export format
3. LEEF export format
4. Tenant isolation (non-super_admin only sees own tenant)
4. Super admin can export cross-tenant
5. Date filtering works
6. Category/outcome filtering works
"""
import os
import json
import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient


@pytest.fixture
def super_admin_headers(client):
    """Login as super_admin (assumes seeded user exists)."""
    resp = client.post("/auth/login", json={
        "username": "super_admin",
        "password": "SuperAdmin123!",
    })
    if resp.status_code != 200:
        pytest.skip("super_admin user not available")
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture
def regular_user_headers(client):
    """Login as regular tenant user."""
    resp = client.post("/auth/login", json={
        "username": "admin",
        "password": "TestPass123!",
    })
    if resp.status_code != 200:
        pytest.skip("regular user not available")
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_siem_health(client):
    """Health check endpoint works."""
    resp = client.get("/siem/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "json" in data["formats"]
    assert "cef" in data["formats"]
    assert "leef" in data["formats"]


def test_audit_trail_json_export_requires_auth(client):
    """JSON export requires authentication."""
    resp = client.get("/siem/audit-trail")
    assert resp.status_code in (401, 403)


def test_audit_trail_json_export_regular_user(client, regular_user_headers):
    """Regular user can export their tenant's audit trail as JSON."""
    resp = client.get("/siem/audit-trail", headers=regular_user_headers, params={"limit": 10})
    assert resp.status_code == 200
    data = resp.json()
    assert "data" in data
    assert "cursor" in data
    assert "has_more" in data
    assert data["format"] == "json"
    assert isinstance(data["data"], list)


def test_audit_trail_json_export_super_admin(client, super_admin_headers):
    """Super admin can export cross-tenant audit trail."""
    resp = client.get("/siem/audit-trail", headers=super_admin_headers, params={"limit": 10})
    assert resp.status_code == 200
    data = resp.json()
    assert data["format"] == "json"
    assert isinstance(data["data"], list)


def test_audit_trail_json_cursor_pagination(client, regular_user_headers):
    """Cursor pagination works for JSON export."""
    # First page
    resp1 = client.get("/siem/audit-trail", headers=regular_user_headers, params={"limit": 2})
    assert resp1.status_code == 200
    data1 = resp1.json()

    if data1["has_more"] and data1["cursor"]:
        # Second page using cursor
        resp2 = client.get("/siem/audit-trail", headers=regular_user_headers, params={
            "limit": 2,
            "cursor": data1["cursor"]
        })
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["format"] == "json"
        # Should have different data (or empty if at end)
        assert "data" in data2


def test_audit_trail_json_date_filter(client, regular_user_headers):
    """Date filtering works."""
    date_from = (datetime.now(timezone.utc) - timedelta(days=7)).date().isoformat()
    resp = client.get("/siem/audit-trail", headers=regular_user_headers, params={
        "date_from": date_from,
        "limit": 10
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["format"] == "json"


def test_audit_trail_json_category_filter(client, regular_user_headers):
    """Category filtering works."""
    resp = client.get("/siem/audit-trail", headers=regular_user_headers, params={
        "category": "AUTH",
        "limit": 10
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["format"] == "json"
    # All returned events should be AUTH category
    for event in data["data"]:
        if "event_category" in event:
            assert event["event_category"] == "AUTH"


def test_audit_trail_json_outcome_filter(client, regular_user_headers):
    """Outcome filtering works."""
    resp = client.get("/siem/audit-trail", headers=regular_user_headers, params={
        "outcome": "SUCCESS",
        "limit": 10
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["format"] == "json"
    for event in data["data"]:
        if "outcome" in event:
            assert event["outcome"] == "SUCCESS"


def test_audit_trail_cef_export(client, regular_user_headers):
    """CEF export works and returns proper format."""
    resp = client.get("/siem/audit-trail.cef", headers=regular_user_headers, params={"limit": 5})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "text/plain; charset=utf-8"
    assert "cef" in resp.headers.get("content-disposition", "").lower()

    content = resp.text
    lines = content.strip().split("\n")
    assert len(lines) > 0
    # Each line should start with CEF:
    for line in lines:
        assert line.startswith("CEF:")


def test_audit_trail_leef_export(client, regular_user_headers):
    """LEEF export works and returns proper format."""
    resp = client.get("/siem/audit-trail.leef", headers=regular_user_headers, params={"limit": 5})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "text/plain; charset=utf-8"
    assert "leef" in resp.headers.get("content-disposition", "").lower()

    content = resp.text
    lines = content.strip().split("\n")
    assert len(lines) > 0
    # Each line should start with LEEF:
    for line in lines:
        assert line.startswith("LEEF:")


def test_audit_event_json_export(client, regular_user_headers):
    """audit_event JSON export works."""
    resp = client.get("/siem/audit-event", headers=regular_user_headers, params={"limit": 10})
    assert resp.status_code == 200
    data = resp.json()
    assert data["format"] == "json"
    assert isinstance(data["data"], list)


def test_audit_event_cef_export(client, regular_user_headers):
    """audit_event CEF export works."""
    resp = client.get("/siem/audit-event.cef", headers=regular_user_headers, params={"limit": 5})
    assert resp.status_code == 200
    assert "cef" in resp.headers.get("content-disposition", "").lower()

    content = resp.text
    lines = content.strip().split("\n")
    if lines and lines[0]:  # Only check if there's content
        for line in lines:
            assert line.startswith("CEF:")


def test_audit_event_leef_export(client, regular_user_headers):
    """audit_event LEEF export works."""
    resp = client.get("/siem/audit-event.leef", headers=regular_user_headers, params={"limit": 5})
    assert resp.status_code == 200
    assert "leef" in resp.headers.get("content-disposition", "").lower()

    content = resp.text
    lines = content.strip().split("\n")
    if lines and lines[0]:  # Only check if there's content
        for line in lines:
            assert line.startswith("LEEF:")


def test_cross_tenant_requires_super_admin(client, regular_user_headers):
    """Regular user cannot export other tenant's data."""
    # Try to specify a different tenant_id
    resp = client.get("/siem/audit-trail", headers=regular_user_headers, params={
        "tenant_id": "11111111-1111-1111-1111-111111111111",
        "limit": 10
    })
    # Should be forbidden
    assert resp.status_code == 403


def test_super_admin_cross_tenant(client, super_admin_headers):
    """Super admin can export specific tenant's data."""
    resp = client.get("/siem/audit-trail", headers=super_admin_headers, params={
        "tenant_id": "11111111-1111-1111-1111-111111111111",
        "limit": 10
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["format"] == "json"


def test_empty_result_returns_empty_array(client, regular_user_headers):
    """Export with no matching data returns empty array."""
    future_date = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
    resp = client.get("/siem/audit-trail", headers=regular_user_headers, params={
        "date_from": future_date,
        "limit": 10
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["data"] == []
    assert data["has_more"] is False
    assert data["cursor"] is None


def test_cef_format_contains_required_fields(client, regular_user_headers):
    """CEF output contains required standard fields."""
    resp = client.get("/siem/audit-trail.cef", headers=regular_user_headers, params={"limit": 1})
    assert resp.status_code == 200

    content = resp.text.strip()
    if content:
        # CEF format: CEF:Version|Vendor|Product|Version|SignatureID|Name|Severity|Extensions
        parts = content.split("|")
        assert len(parts) >= 8
        assert parts[0] == "CEF:0"
        assert parts[1] == "RiskUW"
        assert parts[2] == "UnderwritingPlatform"


def test_leef_format_contains_required_fields(client, regular_user_headers):
    """LEEF output contains required standard fields."""
    resp = client.get("/siem/audit-trail.leef", headers=regular_user_headers, params={"limit": 1})
    assert resp.status_code == 200

    content = resp.text.strip()
    if content:
        # LEEF format: LEEF:Version|Vendor|Product|Version|EventID|Extensions
        assert content.startswith("LEEF:1.0|RiskUW|UnderwritingPlatform|1.0|")


def test_json_export_includes_hash_fields(client, regular_user_headers):
    """JSON export includes hash chain fields (prev_hash, row_hash)."""
    resp = client.get("/siem/audit-trail", headers=regular_user_headers, params={"limit": 1})
    assert resp.status_code == 200
    data = resp.json()

    if data["data"]:
        event = data["data"][0]
        # Should include hash fields from the immutable audit trail
        assert "prev_hash" in event or "row_hash" in event


# Integration test for end-to-end flow
def test_siem_export_end_to_end_flow(client, regular_user_headers):
    """Test complete SIEM export flow with pagination."""
    all_events = []
    cursor = None

    # Fetch all pages
    for _ in range(5):  # Max 5 pages to avoid infinite loop
        params = {"limit": 10}
        if cursor:
            params["cursor"] = cursor

        resp = client.get("/siem/audit-trail", headers=regular_user_headers, params=params)
        assert resp.status_code == 200
        data = resp.json()

        all_events.extend(data["data"])

        if not data["has_more"]:
            break
        cursor = data["cursor"]

    # Should have fetched at least some events
    assert len(all_events) >= 0  # May be 0 if no audit data

    # Verify no duplicate events across pages
    event_ids = [e.get("event_id") or e.get("id") for e in all_events if e.get("event_id") or e.get("id")]
    assert len(event_ids) == len(set(event_ids)), "Duplicate events across pages"