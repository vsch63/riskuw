"""Tests for V094 migration - tenant_branding, api_key tables, uw_user invite columns."""
import pytest
import os
import sys

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
# Override database URL for local test connection (host port 5433)
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"

# Add backend to path
sys.path.insert(0, '/opt/riskuw/backend')


def test_migration_creates_tables():
    """V094 creates tenant_branding, api_key tables and extends uw_user."""
    from database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        # Check tenant_branding table
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'tenant_branding'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        assert 'tenant_id' in cols and cols['tenant_id'] == 'uuid', f"tenant_id missing or wrong type: {cols}"
        assert 'primary_color' in cols and cols['primary_color'] == 'character varying', f"primary_color missing or wrong type: {cols}"
        assert 'logo_url' in cols, f"logo_url missing: {cols}"

        # Check api_key table (new normalized table)
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'api_key'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        assert 'id' in cols and cols['id'] == 'uuid', f"id missing or wrong type: {cols}"
        assert 'tenant_id' in cols, f"tenant_id missing: {cols}"
        assert 'key_hash' in cols, f"key_hash missing: {cols}"
        assert 'key_prefix' in cols, f"key_prefix missing: {cols}"
        assert 'scopes' in cols and 'ARRAY' in cols['scopes'].upper(), f"scopes missing or wrong type: {cols}"

        # Check uw_user extensions
        cur.execute("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name = 'uw_user' AND column_name IN ('invited_at', 'invited_by', 'must_change_password')
        """)
        assert cur.rowcount == 3, f"Expected 3 invite columns, got {cur.rowcount}"

        cur.close()
    finally:
        release(conn)


def test_rls_policies_exist():
    """RLS policies should exist on new tables."""
    from database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        # Check tenant_branding RLS
        cur.execute("""
            SELECT policyname FROM pg_policies
            WHERE tablename = 'tenant_branding'
        """)
        policies = [r['policyname'] for r in cur.fetchall()]
        assert 'tenant_branding_isolation' in policies, f"Missing RLS policy: {policies}"

        # Check api_key RLS
        cur.execute("""
            SELECT policyname FROM pg_policies
            WHERE tablename = 'api_key'
        """)
        policies = [r['policyname'] for r in cur.fetchall()]
        assert 'api_key_isolation' in policies, f"Missing RLS policy: {policies}"

        cur.close()
    finally:
        release(conn)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])