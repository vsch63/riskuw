"""
backend/scripts/gc_product_versions.py
────────────────────────────────────────
Garbage collection for product_version table.

Keeps last N versions per product per tenant; soft-deletes older versions
unless they are referenced by audit_trail entries.
"""
from __future__ import annotations

import sys
import os

# Add project root to path
sys.path.insert(0, '/opt/riskuw')

os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

from backend.database import get_conn, release_conn


def gc_product_versions(max_versions: int = 100, tenant_id: str | None = None, product_code: str | None = None) -> int:
    """
    Keep last N versions per product per tenant; soft-delete older versions
    unless they are referenced by audit_trail entries.

    Args:
        max_versions: Maximum number of versions to keep per product (default: 100)
        tenant_id: If provided, only run GC for this tenant (for testing)
        product_code: If provided, only run GC for this product (for testing)

    Returns:
        Number of versions soft-deleted
    """
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()

        # Set RLS context if tenant_id provided (for environments where RLS is enforced)
        if tenant_id:
            cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        # Find versions to delete: older than N per product, no audit references
        # The audit_trail stores references as 'product_version:{version_id}' in entity_ref
        # Use parameter for LIKE pattern to avoid psycopg2 parsing issues with % in string literal
        # Also explicitly filter by tenant_id since the DB user may be a superuser that bypasses RLS
        like_pattern = 'product_version:%'
        if tenant_id and product_code:
            # Run GC for specific tenant and product
            cur.execute("""
                WITH ranked AS (
                    SELECT id, tenant_id, product_code, version_number,
                           ROW_NUMBER() OVER (PARTITION BY tenant_id, product_code ORDER BY version_number DESC) as rn
                    FROM product_version
                    WHERE deleted_at IS NULL
                      AND tenant_id = %s::uuid
                      AND product_code = %s
                ),
                referenced AS (
                    SELECT DISTINCT
                        regexp_replace(entity_ref, '^product_version:', '') as version_id
                    FROM audit_trail
                    WHERE entity_ref LIKE %s
                )
                UPDATE product_version pv
                SET deleted_at = now()
                FROM ranked r
                WHERE pv.id = r.id
                  AND r.rn > %s
                  AND pv.id NOT IN (SELECT version_id::uuid FROM referenced)
            """, (tenant_id, product_code, like_pattern, max_versions))
        elif tenant_id:
            # Run GC for specific tenant (all products)
            cur.execute("""
                WITH ranked AS (
                    SELECT id, tenant_id, product_code, version_number,
                           ROW_NUMBER() OVER (PARTITION BY tenant_id, product_code ORDER BY version_number DESC) as rn
                    FROM product_version
                    WHERE deleted_at IS NULL
                      AND tenant_id = %s::uuid
                ),
                referenced AS (
                    SELECT DISTINCT
                        regexp_replace(entity_ref, '^product_version:', '') as version_id
                    FROM audit_trail
                    WHERE entity_ref LIKE %s
                )
                UPDATE product_version pv
                SET deleted_at = now()
                FROM ranked r
                WHERE pv.id = r.id
                  AND r.rn > %s
                  AND pv.id NOT IN (SELECT version_id::uuid FROM referenced)
            """, (tenant_id, like_pattern, max_versions))
        else:
            # No tenant filter - run for all tenants (e.g., global cron job)
            cur.execute("""
                WITH ranked AS (
                    SELECT id, tenant_id, product_code, version_number,
                           ROW_NUMBER() OVER (PARTITION BY tenant_id, product_code ORDER BY version_number DESC) as rn
                    FROM product_version
                    WHERE deleted_at IS NULL
                ),
                referenced AS (
                    SELECT DISTINCT
                        regexp_replace(entity_ref, '^product_version:', '') as version_id
                    FROM audit_trail
                    WHERE entity_ref LIKE %s
                )
                UPDATE product_version pv
                SET deleted_at = now()
                FROM ranked r
                WHERE pv.id = r.id
                  AND r.rn > %s
                  AND pv.id NOT IN (SELECT version_id::uuid FROM referenced)
            """, (like_pattern, max_versions))

        conn.commit()
        deleted = cur.rowcount if cur.rowcount is not None else 0
        cur.close()
        return deleted
    except Exception as e:
        conn.rollback()
        raise
    finally:
        release(conn)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="GC product versions")
    parser.add_argument("--max-versions", type=int, default=100, help="Max versions to keep per product")
    parser.add_argument("--tenant-id", type=str, help="Tenant ID to run GC for (optional)")
    parser.add_argument("--product-code", type=str, help="Product code to run GC for (optional)")
    args = parser.parse_args()

    deleted = gc_product_versions(max_versions=args.max_versions, tenant_id=args.tenant_id, product_code=args.product_code)
    print(f"Deleted {deleted} product versions")