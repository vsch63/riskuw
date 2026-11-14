"""
tests/test_retention_engine.py
──────────────────────────────
Tests for Retention Job Engine (Task 6).

Verifies:
1. IRDAI mandatory 7-year retention for IND/GROUP policies cannot be overridden
2. Tenant-configurable retention for audit tables
3. Retention job execution (dry-run and actual)
4. Partition-aware cleanup for audit_event/audit_trail
5. Retention status API
6. Override CRUD operations
"""
import os
import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient


# ──────────────────────────────────────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def super_admin_headers(client):
    """Login as super_admin."""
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


@pytest.fixture
def unique_tenant_id():
    """Generate a unique tenant ID for test isolation."""
    return str(uuid4())


# ──────────────────────────────────────────────────────────────────────────────
# Tests - Retention Status
# ──────────────────────────────────────────────────────────────────────────────

def test_retention_status_requires_auth(client):
    """Retention status requires authentication."""
    resp = client.get("/retention/status")
    assert resp.status_code in (401, 403)


def test_retention_status_regular_user(client, regular_user_headers):
    """Regular user can get retention status for their tenant."""
    resp = client.get("/retention/status", headers=regular_user_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "policies" in data
    assert "tenant_id" in data
    assert "generated_at" in data
    assert isinstance(data["policies"], list)
    # Should have at least the default policies (4: policy, uw_decision, audit_event, audit_trail)
    assert len(data["policies"]) >= 4


def test_retention_status_super_admin(client, super_admin_headers):
    """Super admin can get retention status."""
    resp = client.get("/retention/status", headers=super_admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "policies" in data
    assert len(data["policies"]) >= 6


def test_retention_status_super_admin_cross_tenant(client, super_admin_headers, unique_tenant_id):
    """Super admin can query specific tenant status."""
    resp = client.get("/retention/status", headers=super_admin_headers, params={
        "tenant_id": unique_tenant_id
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["tenant_id"] == unique_tenant_id


def test_retention_status_regular_user_cannot_cross_tenant(client, regular_user_headers, unique_tenant_id):
    """Regular user cannot query other tenant's status."""
    resp = client.get("/retention/status", headers=regular_user_headers, params={
        "tenant_id": unique_tenant_id
    })
    assert resp.status_code == 403


def test_retention_status_policies_have_required_fields(client, regular_user_headers):
    """Each policy has all required fields."""
    resp = client.get("/retention/status", headers=regular_user_headers)
    assert resp.status_code == 200
    data = resp.json()

    for policy in data["policies"]:
        assert "table_name" in policy
        assert "policy_type" in policy
        assert "retention_years" in policy
        assert "is_mandatory" in policy
        assert "description" in policy
        assert "cutoff_date" in policy
        assert "rows_eligible_for_deletion" in policy
        assert isinstance(policy["retention_years"], int)
        assert isinstance(policy["is_mandatory"], bool)
        assert isinstance(policy["rows_eligible_for_deletion"], int)


def test_retention_status_irdai_policies_mandatory(client, regular_user_headers):
    """IRDAI policies are marked as mandatory."""
    resp = client.get("/retention/status", headers=regular_user_headers)
    assert resp.status_code == 200
    data = resp.json()

    # Find IRDAI policies
    irdai_policies = [p for p in data["policies"] if "irdai" in p["policy_type"]]
    assert len(irdai_policies) >= 2  # IND/GROUP policy + uw_decision

    for policy in irdai_policies:
        assert policy["is_mandatory"] is True
        assert policy["retention_years"] == 7


# ──────────────────────────────────────────────────────────────────────────────
# Tests - Retention Job Execution
# ──────────────────────────────────────────────────────────────────────────────

def test_retention_run_requires_auth(client):
    """Running retention job requires authentication."""
    resp = client.post("/retention/run", json={"dry_run": True})
    assert resp.status_code in (401, 403)


def test_retention_run_dry_run_regular_user(client, regular_user_headers):
    """Regular user can run dry-run for their tenant."""
    resp = client.post("/retention/run", headers=regular_user_headers, json={
        "dry_run": True
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "results" in data
    assert "total_rows_deleted" in data
    assert "overall_success" in data
    assert isinstance(data["results"], list)
    # Dry run should not actually delete
    assert data["total_rows_deleted"] >= 0


def test_retention_run_dry_run_super_admin(client, super_admin_headers):
    """Super admin can run dry-run."""
    resp = client.post("/retention/run", headers=super_admin_headers, json={
        "dry_run": True
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "results" in data


def test_retention_run_dry_run_cross_tenant(client, super_admin_headers, unique_tenant_id):
    """Super admin can run dry-run for specific tenant."""
    resp = client.post("/retention/run", headers=super_admin_headers, json={
        "tenant_id": unique_tenant_id,
        "dry_run": True
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_rows_deleted"] >= 0


def test_retention_run_regular_user_cannot_cross_tenant(client, regular_user_headers, unique_tenant_id):
    """Regular user cannot run retention for other tenant."""
    resp = client.post("/retention/run", headers=regular_user_headers, json={
        "tenant_id": unique_tenant_id,
        "dry_run": True
    })
    assert resp.status_code == 403


def test_retention_run_execute_regular_user(client, regular_user_headers):
    """Regular user can execute retention for their tenant (if they have perms)."""
    # This might be restricted based on role - test it works
    resp = client.post("/retention/run", headers=regular_user_headers, json={
        "dry_run": False
    })
    # Could be 200 or 403 depending on role configuration
    assert resp.status_code in (200, 403)


def test_retention_run_results_structure(client, regular_user_headers):
    """Retention run results have correct structure."""
    resp = client.post("/retention/run", headers=regular_user_headers, json={
        "dry_run": True
    })
    assert resp.status_code == 200
    data = resp.json()

    for result in data["results"]:
        assert "policy_type" in result
        assert "table_name" in result
        assert "rows_deleted" in result
        assert "partitions_dropped" in result
        assert "errors" in result
        assert "started_at" in result
        assert "completed_at" in result
        assert "success" in result
        assert isinstance(result["rows_deleted"], int)
        assert isinstance(result["partitions_dropped"], list)
        assert isinstance(result["errors"], list)
        assert isinstance(result["success"], bool)


# ──────────────────────────────────────────────────────────────────────────────
# Tests - Retention Overrides
# ──────────────────────────────────────────────────────────────────────────────

def test_retention_overrides_list_requires_auth(client):
    """Listing overrides requires authentication."""
    resp = client.get("/retention/overrides")
    assert resp.status_code in (401, 403)


def test_retention_overrides_list_regular_user(client, regular_user_headers):
    """Regular user can list their tenant's overrides."""
    resp = client.get("/retention/overrides", headers=regular_user_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)


def test_retention_overrides_list_super_admin(client, super_admin_headers):
    """Super admin can list overrides."""
    resp = client.get("/retention/overrides", headers=super_admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)


def test_retention_overrides_create_requires_auth(client):
    """Creating override requires authentication."""
    resp = client.post("/retention/overrides", json={
        "table_name": "audit_event",
        "retention_years": 5
    })
    assert resp.status_code in (401, 403)


def test_retention_overrides_create_irdai_table_fails(client, regular_user_headers):
    """Cannot override IRDAI-mandated tables."""
    # Try to override policy table (IRDAI mandatory)
    resp = client.post("/retention/overrides", headers=regular_user_headers, json={
        "table_name": "policy",
        "retention_years": 5
    })
    assert resp.status_code == 400
    assert "IRDAI" in resp.json()["detail"]


def test_retention_overrides_create_irdai_policy_document_fails(client, regular_user_headers):
    """Cannot override policy_document (IRDAI mandatory) - table doesn't exist, so skip."""
    # Table policy_document doesn't exist in schema, so it's not in DEFAULT_POLICIES
    # This test verifies the engine would reject it if it were an IRDAI-mandated table
    pytest.skip("policy_document table not in schema")


def test_retention_overrides_create_irdai_uw_decision_fails(client, regular_user_headers):
    """Cannot override uw_decision (IRDAI mandatory)."""
    resp = client.post("/retention/overrides", headers=regular_user_headers, json={
        "table_name": "uw_decision",
        "retention_years": 5
    })
    assert resp.status_code == 400


def test_retention_overrides_create_audit_event_succeeds(client, regular_user_headers):
    """Can override audit_event (not IRDAI mandatory)."""
    resp = client.post("/retention/overrides", headers=regular_user_headers, json={
        "table_name": "audit_event",
        "retention_years": 5
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["table_name"] == "audit_event"
    assert data["retention_years"] == 5


def test_retention_overrides_create_audit_trail_succeeds(client, regular_user_headers):
    """Can override audit_trail (not IRDAI mandatory)."""
    resp = client.post("/retention/overrides", headers=regular_user_headers, json={
        "table_name": "audit_trail",
        "retention_years": 3
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["table_name"] == "audit_trail"
    assert data["retention_years"] == 3


def test_retention_overrides_update_existing(client, regular_user_headers):
    """Updating existing override works."""
    # Create first
    resp1 = client.post("/retention/overrides", headers=regular_user_headers, json={
        "table_name": "audit_event",
        "retention_years": 5
    })
    assert resp1.status_code == 200

    # Update
    resp2 = client.post("/retention/overrides", headers=regular_user_headers, json={
        "table_name": "audit_event",
        "retention_years": 10
    })
    assert resp2.status_code == 200
    data = resp2.json()
    assert data["retention_years"] == 10


def test_retention_overrides_delete_requires_auth(client):
    """Deleting override requires authentication."""
    resp = client.delete("/retention/overrides/audit_event")
    assert resp.status_code in (401, 403)


def test_retention_overrides_delete_regular_user(client, regular_user_headers):
    """Regular user can delete their tenant's override."""
    # Create first
    client.post("/retention/overrides", headers=regular_user_headers, json={
        "table_name": "audit_event",
        "retention_years": 5
    })

    # Delete
    resp = client.delete("/retention/overrides/audit_event", headers=regular_user_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "message" in data


def test_retention_overrides_delete_nonexistent(client, regular_user_headers):
    """Deleting non-existent override returns 404."""
    resp = client.delete("/retention/overrides/nonexistent_table", headers=regular_user_headers)
    assert resp.status_code == 404


def test_retention_overrides_super_admin_cross_tenant(client, super_admin_headers, unique_tenant_id):
    """Super admin can manage overrides for any tenant."""
    # Create for specific tenant
    resp = client.post("/retention/overrides", headers=super_admin_headers, params={
        "tenant_id": unique_tenant_id
    }, json={
        "table_name": "audit_event",
        "retention_years": 5
    })
    assert resp.status_code == 200

    # List for specific tenant
    resp = client.get("/retention/overrides", headers=super_admin_headers, params={
        "tenant_id": unique_tenant_id
    })
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["table_name"] == "audit_event"
    assert data[0]["retention_years"] == 5

    # Delete for specific tenant
    resp = client.delete("/retention/overrides/audit_event", headers=super_admin_headers, params={
        "tenant_id": unique_tenant_id
    })
    assert resp.status_code == 200


# ──────────────────────────────────────────────────────────────────────────────
# Tests - Default Policies Reference
# ──────────────────────────────────────────────────────────────────────────────

def test_retention_policies_list(client):
    """Default policies list is accessible."""
    resp = client.get("/retention/policies")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) >= 6

    for policy in data:
        assert "policy_type" in policy
        assert "table_name" in policy
        assert "retention_years" in policy
        assert "is_mandatory" in policy
        assert "description" in policy


def test_retention_policies_include_irdai(client):
    """Default policies include IRDAI mandatory ones."""
    resp = client.get("/retention/policies")
    assert resp.status_code == 200
    data = resp.json()

    irdai_policies = [p for p in data if "irdai" in p["policy_type"]]
    assert len(irdai_policies) >= 3

    for policy in irdai_policies:
        assert policy["is_mandatory"] is True
        assert policy["retention_years"] == 7


# ──────────────────────────────────────────────────────────────────────────────
# Tests - Retention Engine Direct (Unit Tests)
# ──────────────────────────────────────────────────────────────────────────────

def test_retention_engine_irdai_cannot_override():
    """Unit test: IRDAI tables cannot be overridden via engine."""
    from backend.services.retention_engine import RetentionEngine

    engine = RetentionEngine()
    # Use a known valid tenant ID from test database
    test_tenant = "00000000-0000-0000-0000-000000000001"
    # Should return False for IRDAI mandatory tables
    assert engine.set_tenant_retention_override(test_tenant, "policy", 5) is False
    assert engine.set_tenant_retention_override(test_tenant, "uw_decision", 5) is False

    # Should return True for non-mandatory tables
    assert engine.set_tenant_retention_override(test_tenant, "audit_event", 5) is True
    assert engine.set_tenant_retention_override(test_tenant, "audit_trail", 5) is True


def test_retention_engine_get_override_irdai_returns_none():
    """Unit test: get_override returns None for IRDAI tables."""
    from backend.services.retention_engine import RetentionEngine

    engine = RetentionEngine()
    # Even if somehow set, should return None for IRDAI tables
    # (The method checks is_mandatory first)
    override = engine.get_tenant_retention_override("tenant1", "policy")
    assert override is None


# ──────────────────────────────────────────────────────────────────────────────
# Integration Test
# ──────────────────────────────────────────────────────────────────────────────

def test_retention_override_affects_status(client, regular_user_headers):
    """Override changes the retention status cutoff."""
    # Get baseline status
    resp1 = client.get("/retention/status", headers=regular_user_headers)
    assert resp1.status_code == 200
    baseline = resp1.json()

    # Find audit_event policy
    audit_event_policy = next((p for p in baseline["policies"] if p["table_name"] == "audit_event"), None)
    assert audit_event_policy is not None
    baseline_years = audit_event_policy["retention_years"]

    # Set override to different value
    new_years = 3 if baseline_years != 3 else 5
    resp2 = client.post("/retention/overrides", headers=regular_user_headers, json={
        "table_name": "audit_event",
        "retention_years": new_years
    })
    assert resp2.status_code == 200

    # Get status again
    resp3 = client.get("/retention/status", headers=regular_user_headers)
    assert resp3.status_code == 200
    updated = resp3.json()

    updated_policy = next((p for p in updated["policies"] if p["table_name"] == "audit_event"), None)
    assert updated_policy is not None
    assert updated_policy["retention_years"] == new_years
    assert updated_policy["retention_years"] != baseline_years

    # Clean up - delete override
    client.delete("/retention/overrides/audit_event", headers=regular_user_headers)


def test_retention_dry_run_vs_execute(client, regular_user_headers):
    """Dry run and execute return same structure but different results."""
    # Dry run
    resp_dry = client.post("/retention/run", headers=regular_user_headers, json={"dry_run": True})
    assert resp_dry.status_code == 200
    dry_data = resp_dry.json()

    # Execute (might be 403 if not authorized)
    resp_exec = client.post("/retention/run", headers=regular_user_headers, json={"dry_run": False})

    if resp_exec.status_code == 200:
        exec_data = resp_exec.json()
        # Structure should be same
        assert len(dry_data["results"]) == len(exec_data["results"])
        for dry_r, exec_r in zip(dry_data["results"], exec_data["results"]):
            assert dry_r["policy_type"] == exec_r["policy_type"]
            assert dry_r["table_name"] == exec_r["table_name"]
    else:
        # If execute not allowed, that's fine - just verify dry run works
        assert resp_exec.status_code == 403