"""
test_idempotency.py — Idempotency enforcement tests
Ensures duplicate submissions return existing case without re-evaluation.
"""
import pytest
import os
import sys
import uuid
import json

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

# Add project root to path so 'backend' package is importable
sys.path.insert(0, '/opt/riskuw')

from backend.database import get_conn, release_conn


class TokenData:
    """Mock token data for testing."""
    def __init__(self, username, role, tenant_id):
        self.username = username
        self.role = role
        self.tenant_id = tenant_id


def test_canonical_case_idempotent_replay():
    """Same idempotency key with same request returns cached response."""
    from backend.services.canonical_case import persist_canonical_case, IdempotencyConflict

    tenant_id = "00000000-0000-0000-0000-000000000001"
    current = TokenData(username="admin", role="admin", tenant_id=tenant_id)
    idempotency_key = f"IDEMPOTENCY-TEST-{uuid.uuid4().hex[:8]}"

    body = {
        "applicant_ref": f"APP-{uuid.uuid4().hex[:8]}",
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

    result = {
        "decision": "APPROVED_STP",
        "outcome": "APPROVED_STP",
        "risk_class": "PREFERRED",
        "net_debit_points": 0,
        "total_debit_points": 0,
        "total_credit_points": 0,
        "rules_fired": [],
        "is_stp": True,
        "pathway": "STRAIGHT_THROUGH",
        "premium": 5000.0,
        "premium_detail": {},
        "benefit_amount": 1000000,
        "product_code": "IND-TERM-20",
        "application_id": str(uuid.uuid4()),
        "primary_reason": "Clean risk",
    }

    # First submission
    result1 = persist_canonical_case(body, result, current, idempotency_key=idempotency_key, source="ONLINE")

    # Second submission with same key and same payload
    result2 = persist_canonical_case(body, result, current, idempotency_key=idempotency_key, source="ONLINE")

    # Should return same case_id
    assert result2["case_id"] == result1["case_id"]
    # Should indicate it was a replay
    assert result2.get("idempotent_replay") is True


def test_canonical_case_idempotency_conflict():
    """Reusing idempotency key with different payload raises conflict."""
    from backend.services.canonical_case import persist_canonical_case, IdempotencyConflict

    tenant_id = "00000000-0000-0000-0000-000000000001"
    current = TokenData(username="admin", role="admin", tenant_id=tenant_id)
    idempotency_key = f"IDEMPOTENCY-CONFLICT-{uuid.uuid4().hex[:8]}"

    body1 = {
        "applicant_ref": f"APP-{uuid.uuid4().hex[:8]}",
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

    body2 = {
        **body1,
        "face_amount": 500000,  # Different face amount
    }

    result = {
        "decision": "APPROVED_STP",
        "outcome": "APPROVED_STP",
        "risk_class": "PREFERRED",
        "net_debit_points": 0,
        "total_debit_points": 0,
        "total_credit_points": 0,
        "rules_fired": [],
        "is_stp": True,
        "pathway": "STRAIGHT_THROUGH",
        "premium": 5000.0,
        "premium_detail": {},
        "benefit_amount": 1000000,
        "product_code": "IND-TERM-20",
        "application_id": str(uuid.uuid4()),
        "primary_reason": "Clean risk",
    }

    # First submission
    persist_canonical_case(body1, result, current, idempotency_key=idempotency_key, source="ONLINE")

    # Second submission with different payload should raise conflict
    try:
        persist_canonical_case(body2, result, current, idempotency_key=idempotency_key, source="ONLINE")
        assert False, "Should have raised IdempotencyConflict"
    except IdempotencyConflict:
        pass  # Expected


def test_batch_job_record_deduplication():
    """Batch job records should handle duplicate applicant_ref gracefully."""
    from backend.routers.batch import _fallback_process, _jobs_db
    import io
    import csv

    tenant_id = "00000000-0000-0000-0000-000000000001"
    username = "batch_user"

    submission_id = f"BATCH-IDEMPOTENT-{uuid.uuid4().hex[:8]}"

    # Create CSV with duplicate applicant_ref
    rows = [
        {
            "applicant_ref": submission_id,
            "product_code": "IND-TERM-20",
            "age": "35",
            "gender": "MALE",
            "state": "MH",
            "face_amount": "1000000",
            "coverage_term_yrs": "20",
            "tobacco_status": "NEVER",
            "height_inches": "70",
            "weight_lbs": "180",
            "systolic_bp": "120",
            "diastolic_bp": "80",
            "diabetes_type": "NONE",
            "heart_condition": "NONE",
            "annual_income": "1200000",
            "existing_coverage": "0",
        },
        {
            "applicant_ref": submission_id,  # Duplicate
            "product_code": "IND-TERM-20",
            "age": "35",
            "gender": "MALE",
            "state": "MH",
            "face_amount": "1000000",
            "coverage_term_yrs": "20",
            "tobacco_status": "NEVER",
            "height_inches": "70",
            "weight_lbs": "180",
            "systolic_bp": "120",
            "diastolic_bp": "80",
            "diabetes_type": "NONE",
            "heart_condition": "NONE",
            "annual_income": "1200000",
            "existing_coverage": "0",
        },
    ]

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)
    file_bytes = output.getvalue().encode('utf-8')

    job_id = str(uuid.uuid4())

    # First, create a batch_jobs record
    conn, release = _jobs_db()
    try:
        cur = conn.cursor()
        # Get next job_number
        cur.execute("SELECT COALESCE(MAX(CAST(job_number AS INTEGER)), 0) + 1 AS next_num FROM batch_jobs WHERE job_number ~ '^[0-9]+$'")
        next_row = cur.fetchone()
        job_number = str((next_row["next_num"] if next_row else 1) or 1).zfill(6)
        cur.execute("""
            INSERT INTO batch_jobs (id, job_number, job_name, status, total_records, dry_run, skip_product_errors, input_filename, submitted_by, tenant_id)
            VALUES (%s, %s, %s, 'QUEUED', %s, %s, %s, %s, %s, %s::uuid)
        """, (job_id, job_number, "test-job", 2, False, False, "test.csv", username, tenant_id))
        conn.commit()
        cur.close()
    finally:
        release(conn)

    # Process the batch
    _fallback_process(job_id, file_bytes, "test.csv", dry_run=False, skip_product_errors=False, username=username, ai_engine="rules_only", tenant_id=tenant_id)

    # Verify only one record was created (second should be skipped as duplicate)
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
            cur.execute("SELECT COUNT(*) as cnt FROM batch_job_records WHERE job_id = %s", (job_id,))
            count = cur.fetchone()['cnt']
            # With idempotency, only 1 record should be created
            print(f"Batch records count: {count}")
            assert count == 1
    finally:
        release(conn)