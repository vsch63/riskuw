"""Integration test for full product versioning flow."""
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
            """, (tenant_id, product_code.upper(), f"Test Product {product_code}", "INDIVIDUAL_TERM", "Individual Life",
                 "FULL_UW", 18, 65, 50000, 2000000, True, False, False))
        conn.commit()
    finally:
        release(conn)


def _update_product_field(product_code: str, field: str, value, tenant_id: str = DEMO_TENANT_ID, username: str = "admin"):
    """Update a product field to trigger a new version."""
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
            cur.execute(f"UPDATE products SET {field} = %s WHERE tenant_id = %s::uuid AND product_code = %s",
                        (value, tenant_id, product_code.upper()))
        conn.commit()
    finally:
        release(conn)


def test_full_product_versioning_flow():
    """
    Admin can:
    1. Create product (auto-creates v1)
    2. Update product (auto-creates v2)
    3. List versions → [2, 1]
    4. Diff v1 vs v2 → shows changes
    5. Rollback to v1 → creates v3 with v1's config
    6. List versions → [3, 2, 1]
    7. v3 snapshot matches v1 snapshot
    """
    from backend.services.product_snapshot import create_product_snapshot, get_full_product_graph
    from backend.routers.product_versions import list_versions, diff_versions, rollback_version, RollbackRequest
    from backend.database import get_conn, release_conn

    product_code = f"FLOW-TEST-{UNIQUE_SUFFIX}".upper()
    current = _make_current()

    # Ensure product exists (no versions yet)
    _create_test_product(product_code)

    # 1. Create product - manually create first version (simulating auto-snapshot on create)
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
        v1 = create_product_snapshot(conn, DEMO_TENANT_ID, product_code, "admin", "Initial version")
        conn.commit()
    finally:
        release(conn)
    assert v1 == 1

    # 2. Update product (e.g., change stp_threshold) - triggers v2
    _update_product_field(product_code, "stp_threshold", 75)
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
        v2 = create_product_snapshot(conn, DEMO_TENANT_ID, product_code, "admin", "Updated STP threshold")
        conn.commit()
    finally:
        release(conn)
    assert v2 == 2

    # 3. List versions → [2, 1] (descending order)
    versions = list_versions(product_code, current)
    assert isinstance(versions, list)
    assert len(versions) == 2
    assert versions[0]["version_number"] == 2
    assert versions[1]["version_number"] == 1

    # 4. Diff v1 vs v2 → shows changes
    diff = diff_versions(product_code, current=current, from_version=1, to_version=2)
    assert diff["from_version"] == 1
    assert diff["to_version"] == 2
    assert "changes" in diff
    assert isinstance(diff["changes"], list)
    # Should have at least the stp_threshold change
    stp_changes = [c for c in diff["changes"] if "stp_threshold" in c["field"]]
    assert len(stp_changes) >= 1
    assert stp_changes[0]["change_type"] == "changed"
    assert stp_changes[0]["old_value"] != stp_changes[0]["new_value"]

    # 5. Rollback to v1 → creates v3 with v1's config
    rollback_result = rollback_version(product_code, 1, RollbackRequest(reason="Rollback to v1"), current=current)
    assert "version_number" in rollback_result
    v3 = rollback_result["version_number"]
    assert v3 == 3
    assert rollback_result["rollback_from_version"] == 1

    # 6. List versions → [3, 2, 1]
    versions_after = list_versions(product_code, current)
    assert len(versions_after) == 3
    assert versions_after[0]["version_number"] == 3
    assert versions_after[1]["version_number"] == 2
    assert versions_after[2]["version_number"] == 1

    # 7. v3 snapshot matches v1 snapshot (for the product fields that were changed)
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (DEMO_TENANT_ID,))
            cur.execute("""
                SELECT version_number, snapshot FROM product_version
                WHERE tenant_id = %s::uuid AND product_code = %s AND version_number IN (1, 3)
            """, (DEMO_TENANT_ID, product_code))
            rows = cur.fetchall()

        snapshots = {r['version_number']: r['snapshot'] for r in rows}
        import json
        v1_snap = json.loads(snapshots[1]) if isinstance(snapshots[1], str) else snapshots[1]
        v3_snap = json.loads(snapshots[3]) if isinstance(snapshots[3], str) else snapshots[3]

        # The product stp_threshold in v3 should match v1 (50, not 75)
        assert v3_snap["product"]["stp_threshold"] == v1_snap["product"]["stp_threshold"]
        assert v3_snap["product"]["stp_threshold"] == 50  # Original value
    finally:
        release(conn)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])