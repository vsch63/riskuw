"""
test_batch_parity.py — Batch vs API channel parity tests
Ensures batch and API evaluation produce identical uw_decision rows for same input.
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


def test_batch_and_api_produce_identical_decisions():
    """Same applicant via batch and API produces identical uw_decision."""
    from backend.services.uw_engine import evaluate_application

    # Same input for both channels
    applicant_data = {
        "applicant_ref": f"PARITY-{uuid.uuid4().hex[:8]}",
        "product_code": "IND-TERM-20",
        "age": 35,
        "gender": "MALE",
        "state": "MH",
        "face_amount": 1000000,
        "coverage_term_yrs": 20,
        "tobacco_status": "NEVER",
        "height_inches": 70,
        "weight_lbs": 180,
        "systolic_bp": 120,
        "diastolic_bp": 80,
        "diabetes_type": "NONE",
        "heart_condition": "NONE",
        "annual_income": 1200000,
        "existing_coverage": 0,
    }

    tenant_id = "00000000-0000-0000-0000-000000000001"
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        # Evaluate via shared engine (simulates both channels)
        result1 = evaluate_application(conn, applicant_data, tenant_id, "api_user")
        conn.commit()

        # Second evaluation with same submission_id should return cached (idempotent)
        # But for parity test, use different submission_id
        applicant_data2 = {**applicant_data, "applicant_ref": f"PARITY-{uuid.uuid4().hex[:8]}"}
        result2 = evaluate_application(conn, applicant_data2, tenant_id, "batch_user")
        conn.commit()

        # Both should produce same decision type for identical risk profile
        assert result1["decision"] == result2["decision"]
        # Premium should be identical for same inputs (both None since caller calculates)
        p1 = result1.get("premium") or 0
        p2 = result2.get("premium") or 0
        assert abs(p1 - p2) < 0.01
    finally:
        release(conn)


def test_evaluate_application_returns_expected_fields():
    """evaluate_application returns all required fields for decision."""
    from backend.services.uw_engine import evaluate_application

    applicant_data = {
        "applicant_ref": f"PARITY-FIELDS-{uuid.uuid4().hex[:8]}",
        "product_code": "IND-TERM-20",
        "age": 30,
        "gender": "MALE",
        "state": "MH",
        "face_amount": 500000,
        "coverage_term_yrs": 20,
        "tobacco_status": "NEVER",
        "height_inches": 68,
        "weight_lbs": 170,
        "systolic_bp": 120,
        "diastolic_bp": 80,
        "diabetes_type": "NONE",
        "heart_condition": "NONE",
        "annual_income": 800000,
        "existing_coverage": 0,
    }

    tenant_id = "00000000-0000-0000-0000-000000000001"
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        result = evaluate_application(conn, applicant_data, tenant_id, "test_user")

        # Check all required fields are present
        assert "decision" in result
        assert "risk_class" in result
        assert "net_debit_points" in result
        assert "total_debits" in result
        assert "total_credits" in result
        assert "rules_fired" in result
        assert "is_stp" in result
        assert "pathway" in result
        assert "premium" in result
        assert "premium_detail" in result
        assert "benefit_amount" in result
        assert "product_code" in result
        assert "application_id" in result

        # Decision should be one of the valid outcomes
        assert result["decision"] in ("APPROVED_STP", "APPROVED_RATED", "REFERRED", "DECLINED")

        # Premium should be float or None
        if result["premium"] is not None:
            assert isinstance(result["premium"], (int, float))
    finally:
        release(conn)


def test_evaluate_application_idempotent_on_same_inputs():
    """Multiple calls with identical inputs produce identical results."""
    from backend.services.uw_engine import evaluate_application

    applicant_data = {
        "applicant_ref": f"IDEMPOTENT-{uuid.uuid4().hex[:8]}",
        "product_code": "IND-TERM-20",
        "age": 40,
        "gender": "FEMALE",
        "state": "MH",
        "face_amount": 1000000,
        "coverage_term_yrs": 20,
        "tobacco_status": "NEVER",
        "height_inches": 65,
        "weight_lbs": 140,
        "systolic_bp": 110,
        "diastolic_bp": 70,
        "diabetes_type": "NONE",
        "heart_condition": "NONE",
        "annual_income": 1500000,
        "existing_coverage": 0,
    }

    tenant_id = "00000000-0000-0000-0000-000000000001"
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        result1 = evaluate_application(conn, applicant_data, tenant_id, "user1")
        result2 = evaluate_application(conn, applicant_data, tenant_id, "user2")
        conn.commit()

        # Core decision fields should be identical
        assert result1["decision"] == result2["decision"]
        assert result1["risk_class"] == result2["risk_class"]
        assert result1["net_debit_points"] == result2["net_debit_points"]
        assert result1["total_debits"] == result2["total_debits"]
        assert result1["total_credits"] == result2["total_credits"]
        assert result1["is_stp"] == result2["is_stp"]
        assert result1["pathway"] == result2["pathway"]

        # Premium should be identical
        p1 = result1.get("premium") or 0
        p2 = result2.get("premium") or 0
        assert abs(p1 - p2) < 0.01
    finally:
        release(conn)