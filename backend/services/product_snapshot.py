"""
backend/services/product_snapshot.py
──────────────────────────────────
Full product graph aggregation + version snapshot creation.
"""

from __future__ import annotations
import json
from typing import Any


def get_full_product_graph(conn, tenant_id: str, product_code: str) -> dict[str, Any]:
    """Fetch complete product configuration as nested dict."""
    cur = conn.cursor()
    try:
        # Core product (has tenant_id, RLS enabled)
        cur.execute("""
            SELECT * FROM products
            WHERE tenant_id = %s::uuid AND product_code = %s
        """, (tenant_id, product_code))
        product = cur.fetchone()
        if not product:
            raise ValueError(f"Product {product_code} not found for tenant {tenant_id}")

        # Rules (no tenant_id, scoped by product_code which is tenant-isolated via products table)
        cur.execute("""
            SELECT * FROM product_rules
            WHERE product_code = %s
            ORDER BY rule_id
        """, (product_code,))
        rules = cur.fetchall()

        # Thresholds (has tenant_id, RLS enabled)
        cur.execute("""
            SELECT * FROM product_decision_thresholds
            WHERE tenant_id = %s::uuid AND product_code = %s
        """, (tenant_id, product_code))
        thresholds = cur.fetchall()

        # Build table (no tenant_id, scoped by product_code)
        cur.execute("""
            SELECT * FROM product_build_table
            WHERE product_code = %s
            ORDER BY bmi_min
        """, (product_code,))
        build_table = cur.fetchall()

        # Formulas (has tenant_id, RLS enabled)
        cur.execute("""
            SELECT * FROM uw_formula
            WHERE tenant_id = %s::uuid AND product_code = %s
        """, (tenant_id, product_code))
        formulas = cur.fetchall()

        # UW Scales - join uw_product_scale -> uw_rate_scale
        # uw_product_scale has no tenant_id, uw_rate_scale has tenant_id (RLS)
        cur.execute("""
            SELECT
                ups.product_code,
                ups.scale_id,
                ups.effective_from,
                ups.created_by as ups_created_by,
                ups.created_at as ups_created_at,
                urs.id as scale_id,
                urs.tenant_id,
                urs.name as scale_name,
                urs.description as scale_description,
                urs.scale_type,
                urs.premium_output_type,
                urs.is_active as scale_is_active
            FROM uw_product_scale ups
            JOIN uw_rate_scale urs ON urs.id = ups.scale_id
            WHERE ups.product_code = %s
            ORDER BY urs.name
        """, (product_code,))
        uw_scales = [dict(r) for r in cur.fetchall()]

        cur.close()

        return {
            "product": dict(product) if product else {},
            "rules": [dict(r) for r in rules],
            "thresholds": [dict(r) for r in thresholds],
            "build_table": [dict(r) for r in build_table],
            "formulas": [dict(r) for r in formulas],
            "uw_scales": uw_scales,
        }
    finally:
        pass  # conn released by caller


def get_next_version(conn, tenant_id: str, product_code: str) -> int:
    """Get next version number for product."""
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT COALESCE(MAX(version_number), 0) + 1 as next_version
            FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND deleted_at IS NULL
        """, (tenant_id, product_code))
        row = cur.fetchone()
        cur.close()
        return row['next_version']
    finally:
        pass


def create_product_snapshot(conn, tenant_id: str, product_code: str, changed_by: str, change_reason: str) -> int:
    """Create a new version snapshot of the full product graph. Returns the version number."""
    version = get_next_version(conn, tenant_id, product_code)
    graph = get_full_product_graph(conn, tenant_id, product_code)

    # Serialize snapshot
    snapshot_json = json.dumps(graph, default=str)

    # Look up changed_by user UUID
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM uw_user WHERE username = %s AND tenant_id = %s::uuid",
                    (changed_by, tenant_id))
        user_row = cur.fetchone()
        changed_by_uuid = user_row['id'] if user_row else None

        cur.execute("""
            INSERT INTO product_version (tenant_id, product_code, version_number, snapshot, changed_by, change_reason)
            VALUES (%s::uuid, %s, %s, %s::jsonb, %s, %s)
        """, (tenant_id, product_code, version, snapshot_json, changed_by_uuid, change_reason))
        cur.close()
        return version
    finally:
        pass