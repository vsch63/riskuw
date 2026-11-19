"""Tests for V095 migration - deprecate tenant.branding and tenant.api_key_hash."""
import pytest
import os
import sys

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

# Add project root to path so 'backend' package is importable
sys.path.insert(0, '/opt/riskuw')


def test_migration_makes_branding_nullable():
    """V095 makes tenant.branding column nullable (deprecated)."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT is_nullable FROM information_schema.columns
            WHERE table_name = 'tenant' AND column_name = 'branding'
        """)
        row = cur.fetchone()
        cur.close()
        assert row is not None
        # After migration, column should be nullable
        assert row['is_nullable'] == 'YES', "branding column should be nullable after V095"
    finally:
        release(conn)


def test_migration_makes_api_key_hash_nullable():
    """V095 makes tenant.api_key_hash column nullable (deprecated)."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT is_nullable FROM information_schema.columns
            WHERE table_name = 'tenant' AND column_name = 'api_key_hash'
        """)
        row = cur.fetchone()
        cur.close()
        assert row is not None
        # After migration, column should be nullable
        assert row['is_nullable'] == 'YES', "api_key_hash column should be nullable after V095"
    finally:
        release(conn)


def test_migration_adds_deprecation_comments():
    """V095 adds deprecation comments to old columns."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        # Check branding comment
        cur.execute("""
            SELECT col_description(c.oid, a.attnum) as comment
            FROM pg_class c
            JOIN pg_attribute a ON a.attrelid = c.oid
            WHERE c.relname = 'tenant' AND a.attname = 'branding'
        """)
        row = cur.fetchone()
        cur.close()
        assert row is not None
        assert 'DEPRECATED' in (row['comment'] or ''), "branding column should have DEPRECATED comment"
    finally:
        release(conn)


def test_tenant_branding_table_exists():
    """V094 created tenant_branding table - verify it still exists after V095."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'tenant_branding'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        cur.close()
        assert 'tenant_id' in cols and cols['tenant_id'] == 'uuid'
        assert 'primary_color' in cols and cols['primary_color'] == 'character varying'
        assert 'company_name' in cols
    finally:
        release(conn)


def test_api_key_table_exists():
    """V094 created api_key table - verify it still exists after V095."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'api_key'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        cur.close()
        assert 'id' in cols and cols['id'] == 'uuid'
        assert 'tenant_id' in cols
        assert 'key_hash' in cols
        assert 'key_prefix' in cols
        assert 'scopes' in cols and 'ARRAY' in cols['scopes'].upper()
    finally:
        release(conn)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])