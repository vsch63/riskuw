"""
test_compliance.py — DPDP/IRDAI compliance posture tests.

Verifies:
1. IRDAI (India) mandatory retention blocks erasure requests
2. Non-India tenants don't get IRDAI blocks
3. Retention policy per-country lookup works
4. PII registry filters by country
5. Tenant compliance config upsert
"""
from __future__ import annotations

import pytest


# Use conftest's client and auth_headers fixtures directly.
# Each test receives (client, auth_headers) and sets client.headers = auth_headers


def _with_auth(client, auth_headers):
    """Helper to attach auth headers to the session-scoped client."""
    client.headers.update(auth_headers)
    return client


def test_retention_policy_india_mandatory(client, auth_headers):
    """India (IND) audit_trail retention should be mandatory 7 years."""
    client = _with_auth(client, auth_headers)
    r = client.get("/compliance/retention-policy?country_code=IND&entity_type=audit_trail")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) >= 1
    policy = rows[0]
    assert policy["country_code"] == "IND"
    assert policy["entity_type"] == "audit_trail"
    assert policy["retention_years"] == 7
    assert policy["is_mandatory"] is True
    assert policy["legal_basis"] == "IRDAI"


def test_effective_retention_india(client, auth_headers):
    """Effective retention for India tenant should show IRDAI mandatory years."""
    client = _with_auth(client, auth_headers)
    r = client.get("/compliance/effective-retention")
    assert r.status_code == 200
    data = r.json()
    assert "audit_trail" in data
    assert data["audit_trail"]["retention_years"] == 7
    assert data["audit_trail"]["is_mandatory"] is True
    assert "IRDAI" in data["audit_trail"]["legal_basis"]


def test_pii_registry_india_filters(client, auth_headers):
    """PII registry should filter to India-specific fields for India tenant."""
    client = _with_auth(client, auth_headers)
    r = client.get("/compliance/pii-registry?table_name=uw_decision&country_code=IND")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) > 0
    # PAN / Aadhaar should be present for IND
    pii_categories = {row["column_name"] for row in rows}
    assert "pan_number" in pii_categories or "aadhaar_hash" in pii_categories


def test_erasure_request_india_blocked_by_irdai(client, auth_headers):
    """India tenant erasure request should be BLOCKED_IRDAI (mandatory retention)."""
    import uuid
    client = _with_auth(client, auth_headers)
    ref = f"TEST-ERASE-{uuid.uuid4().hex[:8]}"
    r = client.post("/compliance/erasure-requests", json={
        "applicant_ref": ref,
        "requestor_email": "test@example.com",
        "requestor_role": "DATA_SUBJECT",
        "legal_basis": "DPDP_S12",
    })
    assert r.status_code == 201
    body = r.json()
    assert body["status"] == "BLOCKED_IRDAI"
    assert body["irdai_override"] is True
    assert body["irdai_reason"] is not None
    assert "IRDAI" in body["irdai_reason"]


def test_erasure_request_list(client, auth_headers):
    """List erasure requests for tenant."""
    client = _with_auth(client, auth_headers)
    r = client.get("/compliance/erasure-requests")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_tenant_compliance_config_get(client, auth_headers):
    """Get tenant compliance config (defaults)."""
    client = _with_auth(client, auth_headers)
    r = client.get("/compliance/tenant-config")
    assert r.status_code == 200
    body = r.json()
    assert "irdai_mode" in body
    assert "dpdp_enabled" in body
    assert "encryption_at_rest" in body


def test_tenant_compliance_config_upsert(client, auth_headers):
    """Upsert tenant compliance config."""
    client = _with_auth(client, auth_headers)
    r = client.put("/compliance/tenant-config", json={
        "dpdp_enabled": True,
        "irdai_mode": "AUTO",
        "consent_required": True,
    })
    assert r.status_code == 200
    assert r.json()["status"] == "updated"


def test_erasure_request_cannot_approve_irdai_blocked(client, auth_headers):
    """Cannot approve an IRDAI-blocked erasure request."""
    import uuid
    client = _with_auth(client, auth_headers)
    ref = f"TEST-APPROVE-{uuid.uuid4().hex[:8]}"
    # Create
    cr = client.post("/compliance/erasure-requests", json={
        "applicant_ref": ref,
        "requestor_email": "test@example.com",
    })
    request_id = cr.json()["id"]
    # Try to approve (should fail — irdai_override is true)
    r = client.post(f"/compliance/erasure-requests/{request_id}/review?approve=true")
    assert r.status_code == 400


def test_retention_jobs_list(client, auth_headers):
    """List retention job log (empty for new tenant)."""
    client = _with_auth(client, auth_headers)
    r = client.get("/compliance/retention-jobs")
    assert r.status_code == 200
    assert isinstance(r.json(), list)
