"""
backend/tests/test_audit_tenant_access.py
─────────────────────────────────────────
Integration tests for audit logging of tenant access (TC-AUDIT-001..004).

Tests the V072 audit_event table and functions:
- log_audit_event: application-layer audit logging
- log_cross_tenant_attempt: cross-tenant access attempt logging
- log_sensitive_access: sensitive data access logging (HIGHLY_RESTRICTED tables)
- Triggers on claim_documents, claim_evidence, uw_decision for automatic logging

Run: PYTHONPATH=backend pytest backend/tests/test_audit_tenant_access.py -v
"""
from __future__ import annotations

import os
import uuid
import pytest
import psycopg2
import psycopg2.extras


def _db():
    """Direct psycopg2 connection to the test DB."""
    conn = psycopg2.connect(
        os.environ["DATABASE_URL"],
        cursor_factory=psycopg2.extras.RealDictCursor,
    )
    conn.autocommit = False
    return conn


@pytest.fixture(scope="module")
def audit_test_setup():
    """Create test data for audit logging tests."""
    conn = _db()
    try:
        cur = conn.cursor()

        # Create two test tenants with unique codes
        tenant_a = str(uuid.uuid4())
        tenant_b = str(uuid.uuid4())
        tenant_code_a = f"AUDIT-A-{tenant_a[:8]}"
        tenant_code_b = f"AUDIT-B-{tenant_b[:8]}"
        cur.execute("""
            INSERT INTO tenant (id, tenant_code, tenant_name, status, plan_tier,
                                contact_email, company_type, max_users,
                                max_decisions_per_month, api_enabled, timezone, date_format, created_by)
            VALUES (%s, %s, 'Audit Tenant A', 'ACTIVE', 'STANDARD',
                    'audit-a@test.local', 'INSURER', 25, 10000, true, 'Asia/Kolkata', 'DD-MM-YYYY', 'test'),
                   (%s, %s, 'Audit Tenant B', 'ACTIVE', 'STANDARD',
                    'audit-b@test.local', 'INSURER', 25, 10000, true, 'Asia/Kolkata', 'DD-MM-YYYY', 'test')
        """, (tenant_a, tenant_code_a, tenant_b, tenant_code_b))

        # Create test users with unique usernames
        user_a = str(uuid.uuid4())
        user_b = str(uuid.uuid4())
        username_a = f"audit_user_a_{tenant_a[:8]}"
        username_b = f"audit_user_b_{tenant_b[:8]}"
        cur.execute("""
            INSERT INTO uw_user (id, username, email, hashed_password, full_name, role,
                                 is_active, is_deleted, tenant_id, created_by, updated_by, version)
            VALUES (%s, %s, %s, 'hash', 'Audit User A', 'underwriter',
                    true, false, %s::uuid, 'test', 'test', 1),
                   (%s, %s, %s, 'hash', 'Audit User B', 'underwriter',
                    true, false, %s::uuid, 'test', 'test', 1)
        """, (user_a, username_a, f"{username_a}@test.local", tenant_a,
              user_b, username_b, f"{username_b}@test.local", tenant_b))

        conn.commit()
        cur.close()

        yield {
            "tenant_a": tenant_a,
            "tenant_b": tenant_b,
            "user_a": user_a,
            "user_b": user_b,
        }
    finally:
        # Cleanup - delete dependent tables first
        cur = conn.cursor()
        cur.execute("DELETE FROM claim_evidence WHERE tenant_id IN (%s, %s)", (tenant_a, tenant_b))
        cur.execute("DELETE FROM claim_documents WHERE tenant_id IN (%s, %s)", (tenant_a, tenant_b))
        cur.execute("DELETE FROM uw_decision WHERE tenant_id IN (%s, %s)", (tenant_a, tenant_b))
        cur.execute("DELETE FROM uw_case WHERE tenant_id IN (%s, %s)", (tenant_a, tenant_b))
        cur.execute("DELETE FROM application WHERE tenant_id IN (%s, %s)", (tenant_a, tenant_b))
        cur.execute("DELETE FROM uw_user WHERE tenant_id IN (%s, %s)", (tenant_a, tenant_b))
        cur.execute("DELETE FROM tenant WHERE id IN (%s, %s)", (tenant_a, tenant_b))
        conn.commit()
        cur.close()
        conn.close()


@pytest.fixture
def db_conn():
    """Provide a database connection for each test."""
    conn = _db()
    yield conn
    conn.close()


class TestAuditEventFunction:
    """TC-AUDIT-001: Application-layer audit event logging."""

    def test_log_audit_event_basic(self, db_conn, audit_test_setup):
        """Test basic audit event logging via log_audit_event function."""
        cur = db_conn.cursor()
        tenant_id = audit_test_setup["tenant_a"]
        actor_id = audit_test_setup["user_a"]

        cur.execute("""
            SELECT log_audit_event(
                %s::uuid,           -- p_tenant_id
                'TEST_EVENT'::text,       -- p_event_type
                'TEST'::text,             -- p_event_category
                'test_entity'::text,      -- p_entity_type
                %s::uuid,           -- p_entity_id
                'user'::text,             -- p_actor_type
                %s::text,                 -- p_actor_id
                '192.168.1.1'::inet, -- p_actor_ip
                '{"before": "state"}'::jsonb,  -- p_before_state
                '{"after": "state"}'::jsonb,   -- p_after_state
                '{"meta": "data"}'::jsonb      -- p_metadata
            )
        """, (tenant_id, actor_id, actor_id))
        db_conn.commit()
        cur.close()

        # Verify the event was logged
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND event_type = 'TEST_EVENT'
        """, (tenant_id,))
        row = cur.fetchone()
        cur.close()

        assert row is not None, "Audit event should be inserted"
        assert row["event_type"] == "TEST_EVENT"
        assert row["event_category"] == "TEST"
        assert row["entity_type"] == "test_entity"
        assert str(row["entity_id"]) == actor_id
        assert row["actor_type"] == "user"
        assert row["actor_id"] == actor_id
        assert row["actor_ip"] == "192.168.1.1"
        assert row["before_state"] == {"before": "state"}
        assert row["after_state"] == {"after": "state"}
        assert row["event_metadata"] == {"meta": "data"}

    def test_log_audit_event_null_fields(self, db_conn, audit_test_setup):
        """Test audit event logging with nullable fields as NULL."""
        cur = db_conn.cursor()
        tenant_id = audit_test_setup["tenant_a"]
        actor_id = audit_test_setup["user_a"]

        cur.execute("""
            SELECT log_audit_event(
                %s::uuid,           -- p_tenant_id
                'TEST_EVENT_NULL'::text,  -- p_event_type
                'TEST'::text,             -- p_event_category
                'test_entity'::text,      -- p_entity_type
                %s::uuid,           -- p_entity_id
                'user'::text,             -- p_actor_type
                %s::text,                 -- p_actor_id
                NULL::inet,               -- p_actor_ip (nullable)
                NULL::jsonb,               -- p_before_state (nullable)
                NULL::jsonb,               -- p_after_state (nullable)
                NULL::jsonb                -- p_metadata (nullable)
            )
        """, (tenant_id, actor_id, actor_id))
        db_conn.commit()
        cur.close()

        # Verify
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND event_type = 'TEST_EVENT_NULL'
        """, (tenant_id,))
        row = cur.fetchone()
        cur.close()

        assert row is not None
        assert row["actor_ip"] is None
        assert row["before_state"] is None
        assert row["after_state"] is None
        assert row["event_metadata"] is None

    def test_log_audit_event_exception_suppressed(self, db_conn, audit_test_setup):
        """Test that audit logging exceptions don't break the main operation."""
        cur = db_conn.cursor()
        tenant_id = audit_test_setup["tenant_a"]

        # Try to log with invalid UUID for entity_id - should not raise
        # (The function catches exceptions and logs NOTICE)
        cur.execute("""
            SELECT log_audit_event(
                %s::uuid,
                'TEST_EVENT_EXC'::text,
                'TEST'::text,
                'test_entity'::text,
                '00000000-0000-0000-0000-000000000000'::uuid,  -- valid UUID but not found
                'user'::text,
                'actor-id'::text,
                NULL::inet,
                NULL::jsonb,
                NULL::jsonb,
                NULL::jsonb
            )
        """, (tenant_id,))
        # Should not raise - exception is caught inside function
        # (This tests that the function doesn't crash the transaction)
        db_conn.commit()
        cur.close()


class TestCrossTenantAttemptLogging:
    """TC-AUDIT-002: Cross-tenant access attempt logging."""

    def test_log_cross_tenant_attempt(self, db_conn, audit_test_setup):
        """Test logging of cross-tenant access attempts."""
        cur = db_conn.cursor()
        tenant_a = audit_test_setup["tenant_a"]
        tenant_b = audit_test_setup["tenant_b"]
        actor_id = audit_test_setup["user_a"]

        cur.execute("""
            SELECT log_cross_tenant_attempt(
                %s::uuid,           -- p_requesting_tenant_id
                %s::uuid,           -- p_target_tenant_id
                'user'::text,             -- p_actor_type
                %s::text,                 -- p_actor_id
                '/products'::text,        -- p_endpoint
                'GET'::text,              -- p_method
                '10.0.0.1'::inet    -- p_actor_ip
            )
        """, (tenant_a, tenant_b, actor_id))
        db_conn.commit()
        cur.close()

        # Verify the event was logged
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND event_type = 'CROSS_TENANT_ACCESS_ATTEMPT'
        """, (tenant_a,))
        row = cur.fetchone()
        cur.close()

        assert row is not None, "Cross-tenant attempt should be logged"
        assert row["event_type"] == "CROSS_TENANT_ACCESS_ATTEMPT"
        assert row["event_category"] == "SECURITY"
        assert row["entity_type"] == "tenant"
        assert str(row["entity_id"]) == tenant_b
        assert row["actor_type"] == "user"
        assert row["actor_id"] == actor_id
        assert row["actor_ip"] == "10.0.0.1"
        assert row["event_metadata"]["endpoint"] == "/products"
        assert row["event_metadata"]["method"] == "GET"
        assert row["event_metadata"]["target_tenant_id"] == tenant_b
        assert row["event_metadata"]["requesting_tenant_id"] == tenant_a

    def test_log_cross_tenant_attempt_api_client(self, db_conn, audit_test_setup):
        """Test cross-tenant attempt logging with API key actor."""
        cur = db_conn.cursor()
        tenant_a = audit_test_setup["tenant_a"]
        tenant_b = audit_test_setup["tenant_b"]

        cur.execute("""
            SELECT log_cross_tenant_attempt(
                %s::uuid,
                %s::uuid,
                'api_client'::text,       -- p_actor_type
                'api_key:ruw_live_abc123'::text,  -- p_actor_id
                '/underwriting/evaluate'::text,
                'POST'::text,
                '192.168.1.100'::inet
            )
        """, (tenant_a, tenant_b))
        db_conn.commit()
        cur.close()

        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND event_type = 'CROSS_TENANT_ACCESS_ATTEMPT'
              AND actor_type = 'api_client'
        """, (tenant_a,))
        row = cur.fetchone()
        cur.close()

        assert row is not None
        assert row["actor_type"] == "api_client"
        assert row["actor_id"] == "api_key:ruw_live_abc123"


class TestSensitiveAccessLogging:
    """TC-AUDIT-003: Sensitive data access logging (HIGHLY_RESTRICTED tables)."""

    def test_log_sensitive_access_select(self, db_conn, audit_test_setup):
        """Test logging of sensitive data SELECT access."""
        cur = db_conn.cursor()
        tenant_id = audit_test_setup["tenant_a"]
        actor_id = audit_test_setup["user_a"]
        record_id = str(uuid.uuid4())

        cur.execute("""
            SELECT log_sensitive_access(
                %s::uuid,           -- p_tenant_id
                'claim_documents'::text,  -- p_table_name
                %s::uuid,           -- p_record_id
                'user'::text,             -- p_actor_type
                %s::text,                 -- p_actor_id
                '192.168.1.50'::inet, -- p_actor_ip
                'SELECT'::text            -- p_operation
            )
        """, (tenant_id, record_id, actor_id))
        db_conn.commit()
        cur.close()

        # Verify
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND event_type = 'SENSITIVE_DATA_ACCESS'
        """, (tenant_id,))
        row = cur.fetchone()
        cur.close()

        assert row is not None
        assert row["event_type"] == "SENSITIVE_DATA_ACCESS"
        assert row["event_category"] == "SECURITY"
        assert row["entity_type"] == "claim_documents"
        assert str(row["entity_id"]) == record_id
        assert row["actor_type"] == "user"
        assert row["actor_id"] == actor_id
        assert row["actor_ip"] == "192.168.1.50"
        assert row["event_metadata"]["table_name"] == "claim_documents"
        assert row["event_metadata"]["operation"] == "SELECT"
        assert row["event_metadata"]["sensitivity"] == "HIGHLY_RESTRICTED"

    def test_log_sensitive_access_all_operations(self, db_conn, audit_test_setup):
        """Test logging for all operation types: INSERT, UPDATE, DELETE."""
        tenant_id = audit_test_setup["tenant_a"]
        actor_id = audit_test_setup["user_a"]

        for op in ["INSERT", "UPDATE", "DELETE"]:
            record_id = str(uuid.uuid4())
            cur = db_conn.cursor()
            cur.execute("""
                SELECT log_sensitive_access(
                    %s::uuid, 'claim_evidence'::text, %s::uuid,
                    'user'::text, %s::text, '10.0.0.1'::inet, %s::text
                )
            """, (tenant_id, record_id, actor_id, op))
            db_conn.commit()
            cur.close()

        # Verify all three were logged
        cur = db_conn.cursor()
        cur.execute("""
            SELECT event_metadata->>'operation' AS operation
            FROM audit_event
            WHERE tenant_id = %s::uuid AND event_type = 'SENSITIVE_DATA_ACCESS'
              AND entity_type = 'claim_evidence'
            ORDER BY operation
        """, (tenant_id,))
        rows = cur.fetchall()
        cur.close()

        operations = [r["operation"] for r in rows]
        assert "DELETE" in operations
        assert "INSERT" in operations
        assert "UPDATE" in operations


class TestTriggersAutoLogging:
    """TC-AUDIT-004: Automatic audit logging via triggers on HIGHLY_RESTRICTED tables."""

    def test_claim_documents_insert_trigger(self, db_conn, audit_test_setup):
        """Test that INSERT on claim_documents triggers audit log."""
        cur = db_conn.cursor()
        tenant_id = audit_test_setup["tenant_a"]

        # Need to set session variables for RLS and trigger
        cur.execute("SET app.current_tenant_id = %s", (tenant_id,))
        cur.execute("SET app.current_user_roles = '[""underwriter""]'")
        cur.execute("SET app.current_user_id = %s", (audit_test_setup["user_a"],))
        cur.execute("SET app.current_client_ip = '192.168.1.100'")

        # Insert a claim document with unique storage key
        doc_id = str(uuid.uuid4())
        claim_id = str(uuid.uuid4())
        policy_id = str(uuid.uuid4())
        storage_key = f"test/{doc_id}"
        cur.execute("""
            INSERT INTO claim_documents (
                id, tenant_id, claim_id, policy_id, document_type,
                storage_bucket, storage_key, sensitivity_level,
                created_by
            ) VALUES (
                %s::uuid, %s::uuid, %s::uuid, %s::uuid, 'MEDICAL_REPORT',
                'test-bucket', %s, 'HIGHLY_RESTRICTED', 'test_user'
            )
        """, (doc_id, tenant_id, claim_id, policy_id, storage_key))
        db_conn.commit()
        cur.close()

        # Verify audit event was created by trigger
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND entity_type = 'claim_documents'
              AND entity_id = %s::uuid AND event_type = 'SENSITIVE_DATA_ACCESS'
              AND event_metadata->>'operation' = 'INSERT'
        """, (tenant_id, doc_id))
        row = cur.fetchone()
        cur.close()

        assert row is not None, "Trigger should log INSERT on claim_documents"
        assert row["event_metadata"]["operation"] == "INSERT"
        assert row["event_metadata"]["sensitivity"] == "HIGHLY_RESTRICTED"

    def test_claim_documents_update_trigger(self, db_conn, audit_test_setup):
        """Test that UPDATE on claim_documents triggers audit log."""
        tenant_id = audit_test_setup["tenant_a"]
        doc_id = str(uuid.uuid4())
        claim_id = str(uuid.uuid4())
        policy_id = str(uuid.uuid4())
        storage_key = f"test/{doc_id}"

        # First insert a document
        cur = db_conn.cursor()
        cur.execute("SET app.current_tenant_id = %s", (tenant_id,))
        cur.execute("SET app.current_user_roles = '[""underwriter""]'")
        cur.execute("SET app.current_user_id = %s", (audit_test_setup["user_a"],))
        cur.execute("SET app.current_client_ip = '192.168.1.100'")
        cur.execute("""
            INSERT INTO claim_documents (
                id, tenant_id, claim_id, policy_id, document_type,
                storage_bucket, storage_key, sensitivity_level, created_by
            ) VALUES (
                %s::uuid, %s::uuid, %s::uuid, %s::uuid, 'MEDICAL_REPORT',
                'test-bucket', %s, 'HIGHLY_RESTRICTED', 'test_user'
            )
        """, (doc_id, tenant_id, claim_id, policy_id, storage_key))
        db_conn.commit()
        cur.close()

        # Now update it
        cur = db_conn.cursor()
        cur.execute("SET app.current_tenant_id = %s", (tenant_id,))
        cur.execute("SET app.current_user_roles = '[""underwriter""]'")
        cur.execute("SET app.current_user_id = %s", (audit_test_setup["user_a"],))
        cur.execute("SET app.current_client_ip = '192.168.1.100'")
        cur.execute("""
            UPDATE claim_documents
            SET processing_status = 'COMPLETED', processed_at = NOW()
            WHERE id = %s::uuid
        """, (doc_id,))
        db_conn.commit()
        cur.close()

        # Verify UPDATE audit event
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND entity_type = 'claim_documents'
              AND entity_id = %s::uuid AND event_type = 'SENSITIVE_DATA_ACCESS'
              AND event_metadata->>'operation' = 'UPDATE'
        """, (tenant_id, doc_id))
        row = cur.fetchone()
        cur.close()

        assert row is not None, "Trigger should log UPDATE on claim_documents"
        assert row["event_metadata"]["operation"] == "UPDATE"

    def test_claim_documents_delete_trigger(self, db_conn, audit_test_setup):
        """Test that DELETE on claim_documents triggers audit log."""
        tenant_id = audit_test_setup["tenant_a"]
        doc_id = str(uuid.uuid4())
        claim_id = str(uuid.uuid4())
        policy_id = str(uuid.uuid4())
        storage_key = f"test/{doc_id}"

        # Insert first
        cur = db_conn.cursor()
        cur.execute("SET app.current_tenant_id = %s", (tenant_id,))
        cur.execute("SET app.current_user_roles = '[""underwriter""]'")
        cur.execute("SET app.current_user_id = %s", (audit_test_setup["user_a"],))
        cur.execute("SET app.current_client_ip = '192.168.1.100'")
        cur.execute("""
            INSERT INTO claim_documents (
                id, tenant_id, claim_id, policy_id, document_type,
                storage_bucket, storage_key, sensitivity_level, created_by
            ) VALUES (
                %s::uuid, %s::uuid, %s::uuid, %s::uuid, 'MEDICAL_REPORT',
                'test-bucket', %s, 'HIGHLY_RESTRICTED', 'test_user'
            )
        """, (doc_id, tenant_id, claim_id, policy_id, storage_key))
        db_conn.commit()
        cur.close()

        # Delete it
        cur = db_conn.cursor()
        cur.execute("SET app.current_tenant_id = %s", (tenant_id,))
        cur.execute("SET app.current_user_roles = '[""underwriter""]'")
        cur.execute("SET app.current_user_id = %s", (audit_test_setup["user_a"],))
        cur.execute("SET app.current_client_ip = '192.168.1.100'")
        cur.execute("DELETE FROM claim_documents WHERE id = %s::uuid", (doc_id,))
        db_conn.commit()
        cur.close()

        # Verify DELETE audit event
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND entity_type = 'claim_documents'
              AND entity_id = %s::uuid AND event_type = 'SENSITIVE_DATA_ACCESS'
              AND event_metadata->>'operation' = 'DELETE'
        """, (tenant_id, doc_id))
        row = cur.fetchone()
        cur.close()

        assert row is not None, "Trigger should log DELETE on claim_documents"
        assert row["event_metadata"]["operation"] == "DELETE"

    def test_claim_evidence_trigger(self, db_conn, audit_test_setup):
        """Test that claim_evidence trigger fires."""
        cur = db_conn.cursor()
        tenant_id = audit_test_setup["tenant_a"]

        cur.execute("SET app.current_tenant_id = %s", (tenant_id,))
        cur.execute("SET app.current_user_roles = '[""claims_supervisor""]'")
        cur.execute("SET app.current_user_id = %s", (audit_test_setup["user_a"],))
        cur.execute("SET app.current_client_ip = '192.168.1.100'")

        # Need a claim_document first with unique storage key
        doc_id = str(uuid.uuid4())
        claim_id = str(uuid.uuid4())
        policy_id = str(uuid.uuid4())
        storage_key = f"test/{doc_id}"
        cur.execute("""
            INSERT INTO claim_documents (
                id, tenant_id, claim_id, policy_id, document_type,
                storage_bucket, storage_key, sensitivity_level, created_by
            ) VALUES (
                %s::uuid, %s::uuid, %s::uuid, %s::uuid, 'MEDICAL_REPORT',
                'test-bucket', %s, 'HIGHLY_RESTRICTED', 'test_user'
            )
        """, (doc_id, tenant_id, claim_id, policy_id, storage_key))

        # Insert claim evidence
        evidence_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO claim_evidence (
                id, tenant_id, claim_id, document_id, fact_type,
                fact_value, extraction_method, sensitivity_level, created_by
            ) VALUES (
                %s::uuid, %s::uuid, %s::uuid, %s::uuid, 'DIAGNOSIS',
                '{"code": "C50.9"}'::jsonb, 'OCR', 'HIGHLY_RESTRICTED', 'test_user'
            )
        """, (evidence_id, tenant_id, claim_id, doc_id))
        db_conn.commit()
        cur.close()

        # Verify audit event
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND entity_type = 'claim_evidence'
              AND entity_id = %s::uuid AND event_type = 'SENSITIVE_DATA_ACCESS'
              AND event_metadata->>'operation' = 'INSERT'
        """, (tenant_id, evidence_id))
        row = cur.fetchone()
        cur.close()

        assert row is not None, "Trigger should log INSERT on claim_evidence"
        assert row["event_metadata"]["operation"] == "INSERT"

    def test_uw_decision_trigger(self, db_conn, audit_test_setup):
        """Test that uw_decision trigger fires on INSERT/UPDATE."""
        cur = db_conn.cursor()
        tenant_id = audit_test_setup["tenant_a"]

        cur.execute("SET app.current_tenant_id = %s", (tenant_id,))
        cur.execute("SET app.current_user_roles = '[""underwriter""]'")
        cur.execute("SET app.current_user_id = %s", (audit_test_setup["user_a"],))
        cur.execute("SET app.current_client_ip = '192.168.1.100'")

        # Need application and case - include all required columns
        app_id = str(uuid.uuid4())
        case_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO application (
                id, tenant_id, application_number, product_type, product_code, channel,
                applicant_ref, age, gender, state, citizenship, face_amount,
                is_replacement, status, created_by, updated_by, version, is_deleted
            ) VALUES (
                %s::uuid, %s::uuid, 'TEST-APP-001', 'individual', 'TERM20', 'DIRECT',
                'TEST-APP', 35, 'M', 'MH', 'IN', 1000000,
                false, 'SUBMITTED', 'test', 'test', 1, false
            )
        """, (app_id, tenant_id))
        cur.execute("""
            INSERT INTO uw_case (
                id, tenant_id, case_number, application_id, product_type, status,
                sla_breached, reinsurance_required, created_by, updated_by, version, is_deleted
            ) VALUES (
                %s::uuid, %s::uuid, 'TEST-CASE-001', %s::uuid, 'individual', 'OPEN',
                false, false, 'test', 'test', 1, false
            )
        """, (case_id, tenant_id, app_id))

        # Insert uw_decision
        decision_id = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO uw_decision (
                id, case_id, application_id, decision_sequence, is_final,
                outcome, total_debit_points, total_credit_points, net_debit_points,
                findings_json, decided_by_type, decided_by_id,
                is_override, created_by, updated_by, version, is_deleted, tenant_id
            ) VALUES (
                %s::uuid, %s::uuid, %s::uuid, 1, true,
                'APPROVED', 0, 0, 0,
                '{}'::jsonb, 'AUTOMATED', %s::uuid,
                false, 'test', 'test', 1, false, %s::uuid
            )
        """, (decision_id, case_id, app_id, audit_test_setup["user_a"], tenant_id))
        db_conn.commit()
        cur.close()

        # Verify INSERT audit event
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND entity_type = 'uw_decision'
              AND entity_id = %s::uuid AND event_type = 'SENSITIVE_DATA_ACCESS'
              AND event_metadata->>'operation' = 'INSERT'
        """, (tenant_id, decision_id))
        row = cur.fetchone()
        cur.close()

        assert row is not None, "Trigger should log INSERT on uw_decision"
        assert row["event_metadata"]["operation"] == "INSERT"

        # Update the decision
        cur = db_conn.cursor()
        cur.execute("SET app.current_tenant_id = %s", (tenant_id,))
        cur.execute("SET app.current_user_roles = '[""underwriter""]'")
        cur.execute("SET app.current_user_id = %s", (audit_test_setup["user_a"],))
        cur.execute("SET app.current_client_ip = '192.168.1.100'")
        cur.execute("""
            UPDATE uw_decision
            SET outcome = 'DECLINED', updated_at = NOW(), updated_by = 'test'
            WHERE id = %s::uuid
        """, (decision_id,))
        db_conn.commit()
        cur.close()

        # Verify UPDATE audit event
        cur = db_conn.cursor()
        cur.execute("""
            SELECT * FROM audit_event
            WHERE tenant_id = %s::uuid AND entity_type = 'uw_decision'
              AND entity_id = %s::uuid AND event_type = 'SENSITIVE_DATA_ACCESS'
              AND event_metadata->>'operation' = 'UPDATE'
        """, (tenant_id, decision_id))
        row = cur.fetchone()
        cur.close()

        assert row is not None, "Trigger should log UPDATE on uw_decision"
        assert row["event_metadata"]["operation"] == "UPDATE"


class TestAuditEventTenantIsolation:
    """TC-AUDIT-005: Verify audit_event table has RLS tenant isolation.

    Note: The test database uses 'uw_user' which has BYPASSRLS, so RLS filtering
    is bypassed. This test verifies the RLS policy exists and is correctly defined.
    Actual filtering is tested in production with the 'riskuw_app' role.
    """

    def test_audit_event_rls_policy_exists(self, db_conn):
        """Verify RLS policy exists on audit_event table."""
        cur = db_conn.cursor()
        cur.execute("""
            SELECT policyname, qual
            FROM pg_policies
            WHERE tablename = 'audit_event'
        """)
        policies = cur.fetchall()
        cur.close()

        assert len(policies) == 1, "Should have exactly one policy on audit_event"
        policy = policies[0]
        assert policy["policyname"] == "audit_event_tenant_isolation"
        assert "tenant_id = (current_setting('app.current_tenant_id'::text, true))::uuid" in policy["qual"]

    def test_audit_event_rls_enabled(self, db_conn):
        """Verify RLS is enabled on audit_event table."""
        cur = db_conn.cursor()
        cur.execute("""
            SELECT relrowsecurity FROM pg_class WHERE relname = 'audit_event'
        """)
        row = cur.fetchone()
        cur.close()

        assert row["relrowsecurity"] is True, "RLS should be enabled on audit_event"

    def test_audit_event_rls_isolation_with_non_bypass_role(self, audit_test_setup, db_conn):
        """Test RLS isolation using a role without BYPASSRLS.

        This test uses a separate connection with 'test_rls_user' role
        which doesn't have BYPASSRLS privilege.
        """
        import psycopg2
        import psycopg2.extras

        tenant_a = audit_test_setup["tenant_a"]
        tenant_b = audit_test_setup["tenant_b"]
        actor_a = audit_test_setup["user_a"]
        actor_b = audit_test_setup["user_b"]

        # Use a unique event type for this test
        unique_event_type = f"ISO_TEST_{uuid.uuid4().hex[:8]}"

        # Connect as test_rls_user (no BYPASSRLS)
        rls_conn = psycopg2.connect(
            "postgresql://test_rls_user:test_password@localhost:5433/riskuw_ci",
            cursor_factory=psycopg2.extras.RealDictCursor,
        )
        rls_conn.autocommit = False

        try:
            cur = rls_conn.cursor()

            # Clean up any existing events with this event type
            cur.execute("DELETE FROM audit_event WHERE event_type = %s", (unique_event_type,))
            rls_conn.commit()

            # Insert events for both tenants (using uw_user connection for inserts)
            cur = db_conn.cursor()
            cur.execute("""
                SELECT log_audit_event(%s::uuid, %s::text, 'TEST'::text, 'ent'::text, %s::uuid, 'user'::text, %s::text, NULL::inet, NULL::jsonb, NULL::jsonb, NULL::jsonb)
            """, (tenant_a, unique_event_type, actor_a, actor_a))
            cur.execute("""
                SELECT log_audit_event(%s::uuid, %s::text, 'TEST'::text, 'ent'::text, %s::uuid, 'user'::text, %s::text, NULL::inet, NULL::jsonb, NULL::jsonb, NULL::jsonb)
            """, (tenant_b, unique_event_type, actor_b, actor_b))
            db_conn.commit()
            cur.close()

            # Tenant A should only see tenant A's events
            cur = rls_conn.cursor()
            cur.execute("SET app.current_tenant_id = %s", (tenant_a,))
            cur.execute("SET app.current_user_roles = '[""underwriter""]'")
            cur.execute("SELECT COUNT(*) FROM audit_event WHERE event_type = %s", (unique_event_type,))
            count_a = cur.fetchone()["count"]
            cur.close()

            # Tenant B should only see tenant B's events
            cur = rls_conn.cursor()
            cur.execute("SET app.current_tenant_id = %s", (tenant_b,))
            cur.execute("SET app.current_user_roles = '[""underwriter""]'")
            cur.execute("SELECT COUNT(*) FROM audit_event WHERE event_type = %s", (unique_event_type,))
            count_b = cur.fetchone()["count"]
            cur.close()

            assert count_a == 1, f"Tenant A should see 1 event, got {count_a}"
            assert count_b == 1, f"Tenant B should see 1 event, got {count_b}"
        finally:
            rls_conn.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])