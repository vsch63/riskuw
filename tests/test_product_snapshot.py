"""Tests for product snapshot service."""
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

UNIQUE_SUFFIX = uuid.uuid4().hex[:8]

DEMO_TENANT_ID = "00000000-0000-0000-0000-000000000001"


def _get_test_conn():
    """Get a test connection from the pool (like the API uses)."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    return conn, release


def test_get_full_product_graph_returns_complete_structure():
    """get_full_product_graph returns all related tables."""
    from backend.services.product_snapshot import get_full_product_graph
    conn, release = _get_test_conn()
    try:
        # Set RLS tenant context on the connection
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))

        result = get_full_product_graph(conn, DEMO_TENANT_ID, "IND-TERM-20")
        # Core product fields
        assert "product" in result
        assert result["product"]["product_code"] == "IND-TERM-20"
        # Related tables
        assert "rules" in result and isinstance(result["rules"], list)
        assert "thresholds" in result and isinstance(result["thresholds"], list)
        assert "build_table" in result and isinstance(result["build_table"], list)
        assert "formulas" in result and isinstance(result["formulas"], list)
        assert "uw_scales" in result and isinstance(result["uw_scales"], list)
    finally:
        release(conn)


def test_create_product_snapshot_returns_version_number():
    """create_product_snapshot inserts row and returns version number."""
    from backend.services.product_snapshot import create_product_snapshot
    conn, release = _get_test_conn()
    try:
        # Set RLS tenant context on the connection
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))

        version = create_product_snapshot(conn, DEMO_TENANT_ID, "IND-TERM-20", "admin", "test snapshot")
        assert isinstance(version, int)
        assert version >= 1

        # Verify it's in DB
        with conn.cursor() as cur:
            cur.execute("SELECT version_number, snapshot FROM product_version WHERE tenant_id=%s::uuid AND product_code=%s AND version_number=%s",
                        (DEMO_TENANT_ID, "IND-TERM-20", version))
            row = cur.fetchone()
        assert row is not None
        # snapshot is jsonb, may be returned as dict or string
        snapshot = row['snapshot']
        if isinstance(snapshot, str):
            import json
            snapshot = json.loads(snapshot)
        assert snapshot['product']['product_code'] == "IND-TERM-20"
    finally:
        release(conn)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])