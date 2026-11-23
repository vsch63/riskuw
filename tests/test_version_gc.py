"""Tests for product version garbage collection."""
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
UNIQUE_SUFFIX = uuid.uuid4().hex[:8]


def _get_test_conn():
    """Get a test connection from the pool (like the API uses)."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    return conn, release


def _make_current(tenant_id=DEMO_TENANT_ID):
    from backend.deps import TokenData
    return TokenData(username="admin", role="admin", tenant_id=tenant_id)


def _create_test_product(product_code: str, tenant_id: str = DEMO_TENANT_ID):
    """Create a test product in the database."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
            cur.execute("""
                INSERT INTO products (tenant_id, product_code, product_name, product_type, category,
                                     uw_method, min_age, max_age, min_face_amount, max_face_amount,
                                     is_active, is_guaranteed_issue, is_group_product)
                VALUES (%s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, product_code) DO NOTHING
            """, (tenant_id, product_code, f"Test Product {product_code}", "INDIVIDUAL_TERM", "Individual Life",
                 "FULL_UW", 18, 65, 50000, 2000000, True, False, False))
        conn.commit()
    finally:
        release(conn)


def _create_test_version(tenant_id=DEMO_TENANT_ID, product_code="IND-TERM-20", changed_by="admin", reason="test"):
    """Create a test version for testing."""
    from backend.services.product_snapshot import create_product_snapshot
    from backend.database import get_conn, release_conn

    # Ensure product exists
    _create_test_product(product_code, tenant_id)

    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
        version = create_product_snapshot(conn, tenant_id, product_code, changed_by, reason)
        conn.commit()  # Must commit before releasing
        return version
    finally:
        release(conn)


def test_gc_keeps_last_100_versions():
    """GC keeps last N versions per product, deletes older ones."""
    from backend.scripts.gc_product_versions import gc_product_versions
    from backend.database import get_conn, release_conn

    product_code = f"GC-TEST-{UNIQUE_SUFFIX}"

    # Create 105 versions for a product
    for i in range(105):
        _create_test_version(product_code=product_code, reason=f"version {i+1}")

    conn, release = _get_test_conn()
    try:
        deleted = gc_product_versions(max_versions=100, tenant_id=DEMO_TENANT_ID, product_code=product_code)
        conn.commit()

        # Should have deleted 5 versions (105 - 100 = 5)
        assert deleted == 5

        # Verify only 100 versions remain
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
            cur.execute("""
                SELECT COUNT(*) as cnt FROM product_version
                WHERE tenant_id = %s::uuid AND product_code = %s AND deleted_at IS NULL
            """, (DEMO_TENANT_ID, product_code))
            row = cur.fetchone()
            assert row['cnt'] == 100

            # Verify they are the latest 100 (versions 6-105)
            cur.execute("""
                SELECT version_number FROM product_version
                WHERE tenant_id = %s::uuid AND product_code = %s AND deleted_at IS NULL
                ORDER BY version_number
            """, (DEMO_TENANT_ID, product_code))
            versions = [r['version_number'] for r in cur.fetchall()]
            assert versions == list(range(6, 106))
    finally:
        release(conn)


def test_gc_keeps_referenced_versions():
    """GC keeps versions referenced by audit trail even if older than N."""
    from backend.scripts.gc_product_versions import gc_product_versions
    from backend.database import get_conn, release_conn

    product_code = f"GC-REF-{UNIQUE_SUFFIX}"

    # Create 105 versions
    versions = []
    for i in range(105):
        version = _create_test_version(product_code=product_code, reason=f"version {i+1}")
        versions.append(version)

    # Get the actual version 1 ID (we need to query it since _create_test_version returns version number)
    conn, release = _get_test_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
            cur.execute("""
                SELECT id FROM product_version
                WHERE tenant_id = %s::uuid AND product_code = %s AND version_number = 1
            """, (DEMO_TENANT_ID, product_code))
            row = cur.fetchone()
            version_1_id = row['id']
    finally:
        release(conn)

    # Add audit trail reference to version 1
    conn, release = _get_test_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
            cur.execute("""
                INSERT INTO audit_trail (tenant_id, actor_username, event_type, event_category, entity_type, entity_id, entity_ref, outcome, source)
                VALUES (%s::uuid, %s, 'rollback', 'product', 'product_version', %s, %s, 'SUCCESS', 'UI')
            """, (DEMO_TENANT_ID, 'admin', f"product_version:{version_1_id}", f"product_version:{version_1_id}"))
        conn.commit()
    finally:
        release(conn)

    # Run GC with tenant_id parameter
    deleted = gc_product_versions(max_versions=100, tenant_id=DEMO_TENANT_ID)

    # Should have deleted 4 versions (version 1 is referenced, so 105 - 100 = 5, but 1 kept = 4 deleted)
    assert deleted == 4

    # Verify version 1 still exists (not soft deleted)
    conn, release = _get_test_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
            cur.execute("""
                SELECT version_number, deleted_at FROM product_version
                WHERE tenant_id = %s::uuid AND product_code = %s AND version_number = 1
            """, (DEMO_TENANT_ID, product_code))
            row = cur.fetchone()
            assert row is not None
            assert row['deleted_at'] is None  # Not deleted
    finally:
        release(conn)


def test_gc_only_affects_one_tenant():
    """GC only deletes versions for the current tenant context."""
    from backend.scripts.gc_product_versions import gc_product_versions
    from backend.database import get_conn, release_conn

    product_code = f"GC-TENANT-{UNIQUE_SUFFIX}"
    # Use the existing CI Test Tenant from the database
    OTHER_TENANT_ID = "334784e0-98e7-4817-a970-24aea09d2963"

    # Create 105 versions for demo tenant
    for i in range(105):
        _create_test_version(tenant_id=DEMO_TENANT_ID, product_code=product_code, reason=f"v{i+1}")

    # Create 105 versions for other tenant
    for i in range(105):
        _create_test_version(tenant_id=OTHER_TENANT_ID, product_code=product_code, reason=f"v{i+1}")

    # Run GC with demo tenant context
    deleted = gc_product_versions(max_versions=100, tenant_id=DEMO_TENANT_ID)

    # Should delete 5 from demo tenant
    assert deleted == 5

    # Other tenant should be unaffected
    conn, release = _get_test_conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (OTHER_TENANT_ID,))
            cur.execute("""
                SELECT COUNT(*) as cnt FROM product_version
                WHERE tenant_id = %s::uuid AND product_code = %s AND deleted_at IS NULL
            """, (OTHER_TENANT_ID, product_code))
            row = cur.fetchone()
            assert row['cnt'] == 105  # All 105 still there
    finally:
        release(conn)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])