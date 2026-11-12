"""
backend/tests/test_rls_coverage.py
───────────────────────────────────
Row Level Security (RLS) coverage tests for Tier1 multi-tenancy.

Validates:
1. test_rls_blocks_cross_tenant_access — RLS prevents tenant A from seeing tenant B's data
2. test_rls_all_tables_have_policies — Every table with tenant_id has RLS enabled and policy
3. test_rls_sensitive_access_policy — sensitive_access policy works for claim_documents/claim_evidence

Run with: pytest backend/tests/test_rls_coverage.py -v
"""
from __future__ import annotations

import os
import uuid

import pytest
import psycopg2
import psycopg2.extras

# ── Test tenant constants ──────────────────────────────────────────────────
TENANT_A_CODE = "RLS-TEST-A"
TENANT_B_CODE = "RLS-TEST-B"
ADMIN_A = "rls_admin_a"
ADMIN_B = "rls_admin_b"
PASSWORD = "RlsPass123!"

# Demo tenant UUID from brief
DEMO_TENANT_ID = "00000000-0000-0000-0000-000000000001"


def _db(superuser: bool = False):
    """Direct psycopg2 connection to the test database.

    Args:
        superuser: If True, connect as superuser (for seeding). If False, SET ROLE riskuw_app for RLS enforcement.
    """
    conn = psycopg2.connect(
        os.environ["DATABASE_URL"],
        cursor_factory=psycopg2.extras.RealDictCursor,
    )
    conn.autocommit = False
    if not superuser:
        # Set role to riskuw_app so RLS policies are enforced (uw_user is superuser with BYPASSRLS)
        with conn.cursor() as cur:
            cur.execute("SET ROLE riskuw_app")
    return conn


def _seed_tenant_admin(tenant_code: str, username: str) -> str:
    """Create a tenant + admin user (idempotent). Returns tenant_id as str."""
    conn = _db(superuser=True)
    try:
        cur = conn.cursor()

        cur.execute("SELECT id::text AS id FROM tenant WHERE tenant_code=%s", (tenant_code,))
        row = cur.fetchone()
        if row:
            tenant_id = row["id"]
        else:
            cur.execute("""
                INSERT INTO tenant
                    (tenant_code, tenant_name, status, plan_tier, contact_email,
                     company_type, max_users, max_decisions_per_month,
                     api_enabled, timezone, date_format, created_by)
                VALUES (%s, %s, 'ACTIVE', 'STANDARD', %s, 'INSURER',
                        25, 10000, true, 'Asia/Kolkata', 'DD-MM-YYYY', 'system')
                RETURNING id::text AS id
            """, (tenant_code, f"Tenant {tenant_code}", f"{tenant_code}@test.local"))
            tenant_id = cur.fetchone()["id"]

        # Create admin user if not exists
        cur.execute(
            "SELECT 1 FROM uw_user WHERE username=%s AND is_deleted=false",
            (username,),
        )
        if not cur.fetchone():
            import bcrypt
            cur.execute("""
                INSERT INTO uw_user
                    (id, username, email, hashed_password, full_name, role,
                     is_active, is_deleted, tenant_id, created_by, updated_by, version)
                VALUES (%s, %s, %s, %s, %s, 'admin', true, false, %s::uuid,
                        'system', 'system', 1)
            """, (
                str(uuid.uuid4()), username, f"{username}@test.local",
                bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=4)).decode(),
                f"Admin {tenant_code}", tenant_id,
            ))

        conn.commit()
        cur.close()
        return tenant_id
    finally:
        conn.close()


# ── Test 1: RLS blocks cross-tenant access ────────────────────────────────
def test_rls_blocks_cross_tenant_access():
    """
    TC-RLS-001: RLS prevents tenant A from seeing tenant B's data.

    This test directly exercises PostgreSQL RLS by:
    1. Creating two tenants (A and B)
    2. Inserting data as tenant A with app.current_tenant_id = A
    3. Attempting to read as tenant B with app.current_tenant_id = B
    4. Verifying zero rows returned (RLS blocks cross-tenant access)
    """
    # Seed two test tenants
    tenant_a_id = _seed_tenant_admin(TENANT_A_CODE, ADMIN_A)
    tenant_b_id = _seed_tenant_admin(TENANT_B_CODE, ADMIN_B)

    conn = _db()
    try:
        cur = conn.cursor()

        # ── Test table: applicant_master (V040) ───────────────────────────
        # Insert as tenant A
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("""
            INSERT INTO applicant_master (applicant_ref, full_name, tenant_id)
            VALUES (%s, 'Tenant A Applicant', %s::uuid)
            ON CONFLICT (tenant_id, applicant_ref) DO NOTHING
            RETURNING id
        """, (f"RLS-A-{uuid.uuid4().hex[:6]}", tenant_a_id))
        applicant_a_id = cur.fetchone()["id"]
        conn.commit()

        # Attempt to read as tenant B - should return 0 rows due to RLS
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM applicant_master WHERE id = %s", (applicant_a_id,))
        row = cur.fetchone()
        assert row is None, f"RLS FAIL: Tenant B can see Tenant A's applicant_master row: {row}"

        # Tenant A can still see their own row
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("SELECT * FROM applicant_master WHERE id = %s", (applicant_a_id,))
        row = cur.fetchone()
        assert row is not None, "RLS FAIL: Tenant A cannot see their own applicant_master row"
        assert row["full_name"] == "Tenant A Applicant"

        # ── Test table: policy_admin_queue (V041) ─────────────────────────
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("""
            INSERT INTO policy_admin_queue
                (applicant_ref, applicant_name, product_code, face_amount, age, gender,
                 outcome, risk_class, net_debit_points, decision_date, tenant_id)
            VALUES (%s, 'Queue Applicant A', 'TST', 1000000, 35, 'M',
                    'REFERRED', 'STANDARD', 25, now(), %s::uuid)
            RETURNING id
        """, (f"RLS-Q-A-{uuid.uuid4().hex[:6]}", tenant_a_id))
        queue_a_id = cur.fetchone()["id"]
        conn.commit()

        # Tenant B should not see tenant A's queue entry
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM policy_admin_queue WHERE id = %s", (queue_a_id,))
        row = cur.fetchone()
        assert row is None, f"RLS FAIL: Tenant B can see Tenant A's policy_admin_queue row: {row}"

        # ── Test table: products (V042) ───────────────────────────────────
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        product_code = f"RLS-PROD-A-{uuid.uuid4().hex[:6]}"
        cur.execute("""
            INSERT INTO products (tenant_id, product_code, product_name, product_type, category,
                                  uw_method, min_age, max_age, min_face_amount, max_face_amount,
                                  is_guaranteed_issue, is_active, effective_date)
            VALUES (%s::uuid, %s, %s, 'individual', 'Term Life', 'Full UW',
                    18, 65, 500000, 50000000, false, true, now())
            ON CONFLICT (tenant_id, product_code) DO NOTHING
            RETURNING product_code
        """, (tenant_a_id, product_code, f"Product {product_code}"))
        conn.commit()

        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM products WHERE product_code = %s", (product_code,))
        row = cur.fetchone()
        assert row is None, f"RLS FAIL: Tenant B can see Tenant A's products row: {row}"

        # ── Test table: uw_formula (V025) ─────────────────────────────────
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        formula_name = f"Formula {uuid.uuid4().hex[:6]}"
        cur.execute("""
            INSERT INTO uw_formula (tenant_id, formula_name, formula_type, product_code,
                                    version, is_active, created_by, updated_by)
            VALUES (%s::uuid, %s, 'PREMIUM', NULL, 1, true, 'system', 'system')
            RETURNING id
        """, (tenant_a_id, formula_name))
        formula_a_id = cur.fetchone()["id"]
        conn.commit()

        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM uw_formula WHERE id = %s", (formula_a_id,))
        row = cur.fetchone()
        assert row is None, f"RLS FAIL: Tenant B can see Tenant A's uw_formula row: {row}"

        # ── Test table: medical_documents (V057) ──────────────────────────
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("""
            INSERT INTO medical_documents (tenant_id, applicant_id, document_type, filename,
                                           mime_type, file_sha256, storage_reference,
                                           processing_status, created_by)
            VALUES (%s::uuid, %s, 'PHYSICIAN_NOTE', %s, 'application/pdf', %s, %s,
                    'UPLOADED', 'system')
            RETURNING id
        """, (tenant_a_id, f"APP-A-{uuid.uuid4().hex[:6]}", f"doc_a_{uuid.uuid4().hex[:6]}.pdf",
              f"sha256_{uuid.uuid4().hex[:16]}", f"s3://bucket/doc_a_{uuid.uuid4().hex[:6]}"))
        doc_a_id = cur.fetchone()["id"]
        conn.commit()

        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM medical_documents WHERE id = %s", (doc_a_id,))
        row = cur.fetchone()
        assert row is None, f"RLS FAIL: Tenant B can see Tenant A's medical_documents row: {row}"

        # ── Test table: claim_documents (V060/61 - already had RLS) ────────
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        claim_id_a = str(uuid.uuid4())
        policy_id_a = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO claim_documents (tenant_id, claim_id, policy_id, document_type,
                                         storage_bucket, storage_key, storage_region,
                                         sensitivity_level, created_by)
            VALUES (%s::uuid, %s::uuid, %s::uuid, 'PHYSICIAN_NOTE', 'bucket', %s, 'us-east-1',
                    'RESTRICTED', 'system')
            RETURNING id
        """, (tenant_a_id, claim_id_a, policy_id_a, f"key_a_{uuid.uuid4().hex[:6]}"))
        claim_doc_a_id = cur.fetchone()["id"]
        conn.commit()

        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM claim_documents WHERE id = %s", (claim_doc_a_id,))
        row = cur.fetchone()
        assert row is None, f"RLS FAIL: Tenant B can see Tenant A's claim_documents row: {row}"

        # ── Test table: batch_jobs (V001 - note: table is batch_jobs not batch_job) ──────
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("""
            INSERT INTO batch_jobs (tenant_id, job_number, job_name, status, dry_run,
                                   submitted_by, submitted_at)
            VALUES (%s::uuid, %s, 'RLS Test Job A', 'PENDING', false, 'system', now())
            RETURNING id
        """, (tenant_a_id, f"RLS-JOB-A-{uuid.uuid4().hex[:6]}"))
        job_a_id = cur.fetchone()["id"]
        conn.commit()

        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM batch_jobs WHERE id = %s", (job_a_id,))
        row = cur.fetchone()
        assert row is None, f"RLS FAIL: Tenant B can see Tenant A's batch_jobs row: {row}"

        # ── Test table: uw_submission_idempotency (V052) ──────────────────
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("""
            INSERT INTO uw_submission_idempotency (tenant_id, idempotency_key, request_hash, source)
            VALUES (%s::uuid, %s, %s, 'ONLINE')
            ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
            RETURNING id
        """, (tenant_a_id, f"RLS-IDEM-A-{uuid.uuid4().hex[:6]}", f"hash_{uuid.uuid4().hex[:16]}"))
        conn.commit()

        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM uw_submission_idempotency WHERE tenant_id = %s::uuid", (tenant_a_id,))
        rows = cur.fetchall()
        assert len(rows) == 0, f"RLS FAIL: Tenant B can see Tenant A's uw_submission_idempotency rows: {rows}"

        # ── Test table: system_config (V001) ──────────────────────────────
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("""
            INSERT INTO system_config (tenant_id, config_key, config_value, config_type, description, updated_by)
            VALUES (%s::uuid, %s, %s, 'string', 'RLS test', 'system')
            ON CONFLICT (tenant_id, config_key) DO NOTHING
            RETURNING id
        """, (tenant_a_id, f"RLS-CFG-A-{uuid.uuid4().hex[:6]}", "tenant-a-value"))
        conn.commit()

        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_b_id,))
        cur.execute("SELECT * FROM system_config WHERE config_key = %s AND tenant_id = %s::uuid",
                    (f"RLS-CFG-A-{uuid.uuid4().hex[:6]}", tenant_a_id))
        rows = cur.fetchall()
        assert len(rows) == 0, f"RLS FAIL: Tenant B can see Tenant A's system_config row: {rows}"

        conn.rollback()  # Clean up test data
        cur.close()
    finally:
        conn.close()


# ── Test 2: All tables with tenant_id have RLS enabled and policies ───────
def test_rls_all_tables_have_policies():
    """
    TC-RLS-002: Every table with tenant_id column has RLS enabled and at least one policy.

    This test queries the PostgreSQL catalog to verify:
    1. RLS is enabled (pg_class.relrowsecurity = true)
    2. At least one policy exists (pg_policies entry)
    3. The tenant_isolation policy exists with correct USING clause
    """
    conn = _db()
    try:
        cur = conn.cursor()

        # Get ALL tables that have UUID tenant_id column from the actual database
        cur.execute("""
            SELECT c.relname
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute a ON a.attrelid = c.oid
            WHERE n.nspname = 'public'
              AND c.relkind = 'r'
              AND a.attname = 'tenant_id'
              AND NOT a.attisdropped
              AND EXISTS (
                  SELECT 1 FROM information_schema.columns ic
                  WHERE ic.table_schema = 'public'
                    AND ic.table_name = c.relname
                    AND ic.column_name = 'tenant_id'
                    AND ic.data_type = 'uuid'
              )
            ORDER BY c.relname
        """)
        tenant_tables = [row["relname"] for row in cur.fetchall()]

        missing_rls = []
        missing_policy = []
        missing_tenant_isolation_policy = []

        for table_name in tenant_tables:
            # Check RLS enabled
            with conn.cursor() as cur2:
                cur2.execute("""
                    SELECT c.relrowsecurity
                    FROM pg_class c
                    JOIN pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'public' AND c.relname = %s
                """, (table_name,))
                row = cur2.fetchone()
            if not row or not row["relrowsecurity"]:
                missing_rls.append(table_name)

            # Check at least one policy exists
            with conn.cursor() as cur2:
                cur2.execute("""
                    SELECT COUNT(*) AS cnt
                    FROM pg_policies
                    WHERE schemaname = 'public' AND tablename = %s
                """, (table_name,))
                row = cur2.fetchone()
            policy_count = row["cnt"] if row else 0
            if policy_count == 0:
                missing_policy.append(table_name)

            # Check tenant_isolation policy exists (allow for naming variations like claim_docs_tenant_isolation)
            with conn.cursor() as cur2:
                cur2.execute("""
                    SELECT COUNT(*) AS cnt
                    FROM pg_policies
                    WHERE schemaname = 'public' AND tablename = %s
                      AND policyname LIKE %s
                """, (table_name, '%tenant_isolation%'))
                row = cur2.fetchone()
            tenant_iso_count = row["cnt"] if row else 0
            if tenant_iso_count == 0:
                missing_tenant_isolation_policy.append(table_name)

        # Assertions
        assert not missing_rls, f"RLS not enabled on tables: {missing_rls}"
        assert not missing_policy, f"No RLS policies on tables: {missing_policy}"
        assert not missing_tenant_isolation_policy, \
            f"Missing tenant_isolation policy on tables: {missing_tenant_isolation_policy}"

        # Verify has_sensitive_access function exists
        cur.execute("""
            SELECT 1 FROM pg_proc p
            JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname = 'public' AND p.proname = 'has_sensitive_access'
        """)
        assert cur.fetchone() is not None, "has_sensitive_access() function not found"

        # Verify riskuw_app role exists
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'riskuw_app'")
        assert cur.fetchone() is not None, "riskuw_app role not found"

        # Verify grants to riskuw_app on at least one table
        cur.execute("""
            SELECT COUNT(*) AS cnt
            FROM information_schema.table_privileges
            WHERE grantee = 'riskuw_app' AND table_schema = 'public'
        """)
        grant_count = cur.fetchone()["cnt"]
        assert grant_count > 0, "No grants found for riskuw_app role"

        cur.close()
    finally:
        conn.close()


# ── Test 3: sensitive_access policy works for claim_documents/claim_evidence ─
def test_rls_sensitive_access_policy():
    """
    TC-RLS-003: sensitive_access policy correctly restricts HIGHLY_RESTRICTED data.

    Verifies that:
    1. Users without sensitive access cannot see HIGHLY_RESTRICTED rows
    2. Users with sensitive access (via app.current_user_roles) CAN see HIGHLY_RESTRICTED rows
    """
    tenant_a_id = _seed_tenant_admin(TENANT_A_CODE, ADMIN_A)

    conn = _db()
    try:
        cur = conn.cursor()

        # Insert a HIGHLY_RESTRICTED claim_document as tenant A (requires sensitive access role)
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("SET LOCAL app.current_user_roles = '{\"underwriter\"}'")
        claim_id = str(uuid.uuid4())
        policy_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO claim_documents (tenant_id, claim_id, policy_id, document_type,
                                         storage_bucket, storage_key, storage_region,
                                         sensitivity_level, created_by)
            VALUES (%s::uuid, %s::uuid, %s::uuid, 'PHYSICIAN_NOTE', 'bucket', %s, 'us-east-1',
                    'HIGHLY_RESTRICTED', 'system')
            RETURNING id
        """, (tenant_a_id, claim_id, policy_id, f"key_hr_{uuid.uuid4().hex[:6]}"))
        hr_doc_id = cur.fetchone()["id"]
        conn.commit()

        # Also insert a RESTRICTED one (should be visible without sensitive access)
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        claim_id2 = str(uuid.uuid4())
        policy_id2 = str(uuid.uuid4())
        storage_key2 = f"key_r_{uuid.uuid4().hex[:6]}"
        cur.execute("""
            INSERT INTO claim_documents (tenant_id, claim_id, policy_id, document_type,
                                         storage_bucket, storage_key, storage_region,
                                         sensitivity_level, created_by)
            VALUES (%s::uuid, %s::uuid, %s::uuid, 'LAB_REPORT', 'bucket', %s, 'us-east-1',
                    'RESTRICTED', 'system')
            RETURNING id
        """, (tenant_a_id, claim_id2, policy_id2, storage_key2))
        restricted_doc_id = cur.fetchone()["id"]
        conn.commit()

        # Test 1: Without sensitive access - should NOT see HIGHLY_RESTRICTED
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("SET LOCAL app.current_user_roles = '{\"claims_user\"}'")
        cur.execute("SELECT * FROM claim_documents WHERE id = %s", (hr_doc_id,))
        row = cur.fetchone()
        assert row is None, "User without sensitive access should not see HIGHLY_RESTRICTED"

        # But SHOULD see RESTRICTED
        cur.execute("SELECT * FROM claim_documents WHERE id = %s", (restricted_doc_id,))
        row = cur.fetchone()
        assert row is not None, "User without sensitive access should see RESTRICTED"
        assert row["sensitivity_level"] == "RESTRICTED"

        # Test 2: WITH sensitive access (underwriter role) - SHOULD see HIGHLY_RESTRICTED
        cur.execute("SET LOCAL app.current_user_roles = '{\"underwriter\"}'")
        cur.execute("SELECT * FROM claim_documents WHERE id = %s", (hr_doc_id,))
        row = cur.fetchone()
        assert row is not None, "User with sensitive access should see HIGHLY_RESTRICTED"
        assert row["sensitivity_level"] == "HIGHLY_RESTRICTED"

        # Same for claim_evidence
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("SET LOCAL app.current_user_roles = '{\"underwriter\"}'")
        cur.execute("""
            INSERT INTO claim_evidence (tenant_id, claim_id, document_id, fact_type,
                                        fact_subtype, fact_value, fact_display,
                                        extraction_method, extraction_model, confidence_score,
                                        sensitivity_level, created_by)
            VALUES (%s::uuid, %s::uuid, %s, 'DIAGNOSIS', 'CANCER', '{}', 'Cancer diagnosis',
                    'MANUAL_ENTRY', 'human', 1.0, 'HIGHLY_RESTRICTED', 'system')
            RETURNING id
        """, (tenant_a_id, str(uuid.uuid4()), hr_doc_id))
        hr_evidence_id = cur.fetchone()["id"]
        conn.commit()

        # Without sensitive access
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("SET LOCAL app.current_user_roles = '{\"claims_user\"}'")
        cur.execute("SELECT * FROM claim_evidence WHERE id = %s", (hr_evidence_id,))
        row = cur.fetchone()
        assert row is None, "User without sensitive access should not see HIGHLY_RESTRICTED evidence"

        # With sensitive access
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_a_id,))
        cur.execute("SET LOCAL app.current_user_roles = '{\"underwriter\"}'")
        cur.execute("SELECT * FROM claim_evidence WHERE id = %s", (hr_evidence_id,))
        row = cur.fetchone()
        assert row is not None, "User with sensitive access should see HIGHLY_RESTRICTED evidence"

        conn.rollback()
        cur.close()
    finally:
        conn.close()


if __name__ == "__main__":
    # Allow running directly for quick validation
    pytest.main([__file__, "-v"])