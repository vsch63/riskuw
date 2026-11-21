"""
test_authority_limits.py — Authority limits enforcement tests
Ensures agents cannot submit cases exceeding their authority limit.
"""
import pytest
import os
import sys
import uuid

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

# Add project root to path so 'backend' package is importable
sys.path.insert(0, '/opt/riskuw')

from backend.database import get_conn, release_conn
from backend.routers.underwriting import EvaluateRequest


class TokenData:
    """Mock token data for testing."""
    def __init__(self, username, role, tenant_id):
        self.username = username
        self.role = role
        self.tenant_id = tenant_id


def _create_test_user(conn, tenant_id, username, email, role, authority_limit=None):
    """Helper to create a test user."""
    with conn.cursor() as cur:
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
        cur.execute("""
            INSERT INTO uw_user (id, tenant_id, username, email, hashed_password, full_name, role, is_active, authority_limit, created_by, updated_by, version, is_deleted)
            VALUES (gen_random_uuid(), %s::uuid, %s, %s, 'hash', %s, %s, true, %s, 'test', 'test', 1, false)
            ON CONFLICT ON CONSTRAINT uq_user_username DO UPDATE SET
                authority_limit = EXCLUDED.authority_limit,
                role = EXCLUDED.role,
                is_active = EXCLUDED.is_active
        """, (tenant_id, username, email, username.replace('_', ' ').title(), role, authority_limit))
    conn.commit()


def test_agent_cannot_submit_above_authority():
    """Agent with $1M limit cannot submit $5M case."""
    from backend.routers.underwriting import evaluate
    from fastapi import HTTPException

    # Create agent with $1M authority limit
    tenant_id = "00000000-0000-0000-0000-000000000001"
    conn, release = get_conn(), release_conn
    try:
        _create_test_user(conn, tenant_id, 'limited_agent', 'limited@test.com', 'agent', 1000000)
    finally:
        release(conn)

    current = TokenData(username="limited_agent", role="agent", tenant_id=tenant_id)
    payload = EvaluateRequest(
        applicant_ref="AUTH-TEST-001",
        product_code="IND-TERM-20",
        age=35,
        gender="MALE",
        state="MH",
        face_amount=5000000,  # Exceeds $1M limit
        coverage_term_yrs=20,
        tobacco_status="NEVER",
        height_inches=70,
        weight_lbs=180,
        systolic_bp=120,
        diastolic_bp=80,
        diabetes_type="NONE",
        heart_condition="NONE",
        annual_income=1200000,
        existing_coverage=0,
    )

    try:
        result = evaluate(payload, current)
        assert False, "Should have raised HTTPException"
    except HTTPException as e:
        assert e.status_code == 403
        assert "authority" in str(e.detail).lower()


def test_agent_can_submit_within_authority():
    """Agent with $1M limit CAN submit $500k case."""
    from backend.routers.underwriting import evaluate

    tenant_id = "00000000-0000-0000-0000-000000000001"
    current = TokenData(username="limited_agent", role="agent", tenant_id=tenant_id)
    payload = EvaluateRequest(
        applicant_ref=f"AUTH-TEST-WITHIN-{uuid.uuid4().hex[:8]}",
        product_code="IND-TERM-20",
        age=35,
        gender="MALE",
        state="MH",
        face_amount=500000,  # Within $1M limit
        coverage_term_yrs=20,
        tobacco_status="NEVER",
        height_inches=70,
        weight_lbs=180,
        systolic_bp=120,
        diastolic_bp=80,
        diabetes_type="NONE",
        heart_condition="NONE",
        annual_income=1200000,
        existing_coverage=0,
    )

    # Should not raise an exception for authority limit
    result = evaluate(payload, current, idempotency_key=None)
    # Should get a valid decision (not authority error)
    assert "case_id" in result
    assert result.get("decision") in ("APPROVED_STP", "APPROVED_RATED", "REFERRED", "DECLINED", "DUPLICATE")


def test_underwriter_not_subject_to_authority_limit():
    """Underwriter role should not be subject to agent authority limits."""
    from backend.routers.underwriting import evaluate

    tenant_id = "00000000-0000-0000-0000-000000000001"
    conn, release = get_conn(), release_conn
    try:
        _create_test_user(conn, tenant_id, 'underwriter_user', 'uw@test.com', 'underwriter')
    finally:
        release(conn)

    current = TokenData(username="underwriter_user", role="underwriter", tenant_id=tenant_id)
    payload = EvaluateRequest(
        applicant_ref=f"AUTH-TEST-UW-{uuid.uuid4().hex[:8]}",
        product_code="IND-TERM-20",
        age=35,
        gender="MALE",
        state="MH",
        face_amount=10000000,  # Very high amount
        coverage_term_yrs=20,
        tobacco_status="NEVER",
        height_inches=70,
        weight_lbs=180,
        systolic_bp=120,
        diastolic_bp=80,
        diabetes_type="NONE",
        heart_condition="NONE",
        annual_income=1200000,
        existing_coverage=0,
    )

    # Should not raise authority limit error for underwriter
    result = evaluate(payload, current, idempotency_key=None)
    assert "case_id" in result


def test_admin_not_subject_to_authority_limit():
    """Admin role should not be subject to agent authority limits."""
    from backend.routers.underwriting import evaluate

    tenant_id = "00000000-0000-0000-0000-000000000001"
    conn, release = get_conn(), release_conn
    try:
        _create_test_user(conn, tenant_id, 'admin_user', 'admin@test.com', 'admin')
    finally:
        release(conn)

    current = TokenData(username="admin_user", role="admin", tenant_id=tenant_id)
    payload = EvaluateRequest(
        applicant_ref=f"AUTH-TEST-ADMIN-{uuid.uuid4().hex[:8]}",
        product_code="IND-TERM-20",
        age=35,
        gender="MALE",
        state="MH",
        face_amount=10000000,  # Very high amount
        coverage_term_yrs=20,
        tobacco_status="NEVER",
        height_inches=70,
        weight_lbs=180,
        systolic_bp=120,
        diastolic_bp=80,
        diabetes_type="NONE",
        heart_condition="NONE",
        annual_income=1200000,
        existing_coverage=0,
    )

    # Should not raise authority limit error for admin
    result = evaluate(payload, current, idempotency_key=None)
    assert "case_id" in result


def test_agent_without_authority_limit():
    """Agent without authority_limit set should not be restricted."""
    from backend.routers.underwriting import evaluate

    # Create agent without authority_limit
    tenant_id = "00000000-0000-0000-0000-000000000001"
    conn, release = get_conn(), release_conn
    try:
        _create_test_user(conn, tenant_id, 'unlimited_agent', 'unlimited@test.com', 'agent', None)
    finally:
        release(conn)

    current = TokenData(username="unlimited_agent", role="agent", tenant_id=tenant_id)
    payload = EvaluateRequest(
        applicant_ref=f"AUTH-TEST-UNLIMITED-{uuid.uuid4().hex[:8]}",
        product_code="IND-TERM-20",
        age=35,
        gender="MALE",
        state="MH",
        face_amount=10000000,  # Very high amount
        coverage_term_yrs=20,
        tobacco_status="NEVER",
        height_inches=70,
        weight_lbs=180,
        systolic_bp=120,
        diastolic_bp=80,
        diabetes_type="NONE",
        heart_condition="NONE",
        annual_income=1200000,
        existing_coverage=0,
    )

    # Should not raise authority limit error for agent with no limit
    result = evaluate(payload, current, idempotency_key=None)
    assert "case_id" in result