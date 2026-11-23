"""Tests for product version endpoints."""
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


def _make_current(tenant_id=DEMO_TENANT_ID):
    from backend.deps import TokenData
    return TokenData(username="admin", role="admin", tenant_id=tenant_id)


def _create_test_version():
    """Create a test version for testing."""
    from backend.services.product_snapshot import create_product_snapshot
    from backend.database import get_conn, release_conn
    import uuid
    product_code = f"TEST-PROD-{uuid.uuid4().hex[:8]}"
    conn, release = get_conn(), release_conn
    try:
        # Create test product first
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
            cur.execute("""
                INSERT INTO products (tenant_id, product_code, product_name, product_type, category,
                                     uw_method, min_age, max_age, min_face_amount, max_face_amount,
                                     is_active, is_guaranteed_issue, is_group_product)
                VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, product_code) DO NOTHING
            """, (DEMO_TENANT_ID, product_code, f"Test Product {product_code}", "INDIVIDUAL_TERM", "Individual Life",
                 "FULL_UW", 18, 65, 50000, 2000000, True, False, False))
        conn.commit()

        # Create version
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
        version = create_product_snapshot(conn, DEMO_TENANT_ID, product_code, "admin", "Test version")
        conn.commit()  # Must commit before releasing
        return version, product_code
    finally:
        release(conn)


def test_list_versions_returns_version_list():
    """GET /products/{code}/versions returns list of versions."""
    from backend.routers.product_versions import list_versions
    current = _make_current()
    result = list_versions("IND-TERM-20", current)
    assert isinstance(result, list)
    for v in result:
        assert "version_number" in v
        assert "created_at" in v
        assert "changed_by" in v
        assert "change_reason" in v


def test_get_version_returns_full_snapshot():
    """GET /products/{code}/versions/{version} returns full snapshot."""
    from backend.routers.product_versions import get_version
    current = _make_current()
    version, product_code = _create_test_version()
    result = get_version(product_code, version, current)
    assert result["version_number"] == version
    assert "snapshot" in result
    assert result["snapshot"]["product"]["product_code"] == product_code


def test_diff_versions_returns_field_changes():
    """GET /products/{code}/versions/diff?from=1&to=2 returns field-level diff."""
    from backend.routers.product_versions import diff_versions
    from backend.services.product_snapshot import create_product_snapshot
    from backend.database import get_conn, release_conn
    current = _make_current()
    # Create a single product and two versions for it
    import uuid
    product_code = f"TEST-PROD-{uuid.uuid4().hex[:8]}"
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
            cur.execute("""
                INSERT INTO products (tenant_id, product_code, product_name, product_type, category,
                                     uw_method, min_age, max_age, min_face_amount, max_face_amount,
                                     is_active, is_guaranteed_issue, is_group_product)
                VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, product_code) DO NOTHING
            """, (DEMO_TENANT_ID, product_code, f"Test Product {product_code}", "INDIVIDUAL_TERM", "Individual Life",
                 "FULL_UW", 18, 65, 50000, 2000000, True, False, False))
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
        v1 = create_product_snapshot(conn, DEMO_TENANT_ID, product_code, "admin", "Version 1")
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
        v2 = create_product_snapshot(conn, DEMO_TENANT_ID, product_code, "admin", "Version 2")
        conn.commit()
    finally:
        release(conn)

    result = diff_versions(product_code, current=current, from_version=v1, to_version=v2)
    assert "from_version" in result
    assert "to_version" in result
    assert "changes" in result
    assert isinstance(result["changes"], list)
    for change in result["changes"]:
        assert "field" in change
        assert "old_value" in change
        assert "new_value" in change
        assert "change_type" in change  # 'added', 'removed', 'changed'


def test_rollback_creates_new_version():
    """POST /products/{code}/versions/{version}/rollback creates new version."""
    from backend.routers.product_versions import rollback_version, RollbackRequest
    current = _make_current()
    version, product_code = _create_test_version()
    result = rollback_version(product_code, version, RollbackRequest(reason="Rollback to v1"), current=current)
    assert "version_number" in result
    assert result["version_number"] > version
    assert "rollback_from_version" in result
    assert result["rollback_from_version"] == version


if __name__ == "__main__":
    pytest.main([__file__, "-v"])