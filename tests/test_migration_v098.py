"""Tests for V098 migration - outbox table for downstream delivery."""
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

DEMO_TENANT_ID = "00000000-0000-0000-0000-000000000001"


def _get_test_conn():
    """Get a test connection from the pool (like the API uses)."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    return conn, release


def test_migration_creates_outbox_table():
    """V098 creates outbox table with correct schema."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'outbox'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        assert 'id' in cols and cols['id'] == 'uuid'
        assert 'tenant_id' in cols
        assert 'aggregate_type' in cols
        assert 'aggregate_id' in cols
        assert 'event_type' in cols
        assert 'payload' in cols and cols['payload'] == 'jsonb'
        assert 'idempotency_key' in cols
        assert 'status' in cols
        assert 'retry_count' in cols and cols['retry_count'] == 'integer'
        assert 'next_retry_at' in cols
        assert 'last_error' in cols
        assert 'created_at' in cols
        assert 'processed_at' in cols

        # Check unique constraint on idempotency_key
        cur.execute("""
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'outbox'::regclass AND contype = 'u'
        """)
        constraints = [r['conname'] for r in cur.fetchall()]
        assert any('idempotency_key' in c for c in constraints)

        # Check index
        cur.execute("""
            SELECT indexname FROM pg_indexes
            WHERE tablename = 'outbox' AND indexname = 'idx_outbox_pending'
        """)
        assert cur.fetchone() is not None

        cur.close()
    finally:
        release(conn)


def test_outbox_rls_policy_exists():
    """V098 enables RLS and creates isolation policy."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        # Check RLS is enabled
        cur.execute("""
            SELECT relrowsecurity FROM pg_class WHERE relname = 'outbox'
        """)
        row = cur.fetchone()
        assert row['relrowsecurity'] is True

        # Check policy exists
        cur.execute("""
            SELECT polname FROM pg_policy WHERE polrelid = 'outbox'::regclass
        """)
        policies = [r['polname'] for r in cur.fetchall()]
        assert 'outbox_isolation' in policies

        cur.close()
    finally:
        release(conn)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])