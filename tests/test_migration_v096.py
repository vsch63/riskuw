"""Tests for V096 migration - product_version table for config snapshots."""
import pytest
import os
import sys

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

# Add project root to path so 'backend' package is importable
sys.path.insert(0, '/opt/riskuw')


def test_migration_creates_product_version_table():
    """V096 creates product_version table with correct schema."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'product_version'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        assert 'id' in cols and cols['id'] == 'uuid'
        assert 'tenant_id' in cols
        assert 'product_code' in cols and cols['product_code'] == 'character varying'
        assert 'version_number' in cols and cols['version_number'] == 'integer'
        assert 'snapshot' in cols and cols['snapshot'] == 'jsonb'
        assert 'changed_by' in cols
        assert 'change_reason' in cols
        assert 'created_at' in cols
        assert 'deleted_at' in cols

        # Check unique constraint
        cur.execute("""
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'product_version'::regclass
              AND contype = 'u'
        """)
        constraints = [r['conname'] for r in cur.fetchall()]
        assert any('tenant_id' in c and 'product_code' in c and 'version_number' in c for c in constraints)

        # Check index
        cur.execute("""
            SELECT indexname FROM pg_indexes
            WHERE tablename = 'product_version' AND indexname = 'idx_product_version_lookup'
        """)
        assert cur.fetchone() is not None

        cur.close()
    finally:
        release(conn)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])