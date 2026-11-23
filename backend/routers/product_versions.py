"""
backend/routers/product_versions.py
──────────────────────────────────────
GET    /products/{code}/versions          — list versions (admin)
GET    /products/{code}/versions/{ver}    — get full snapshot (admin)
GET    /products/{code}/versions/diff     — field-level diff (admin)
POST   /products/{code}/versions/{ver}/rollback — rollback to version (admin)
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel, Field
from typing import Any
from backend.deps import CurrentUser
import json


router = APIRouter(prefix="/products", tags=["products"])


class RollbackRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)


def _get_db(current: CurrentUser):
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    # Ensure clean transaction state (connection may be reused from pool)
    conn.rollback()
    # Set RLS tenant context for this connection
    with conn.cursor() as cur:
        cur.execute("SET LOCAL app.current_tenant_id = %s", (current.tenant_id,))
    return conn, release


def _row(r): return dict(r) if hasattr(r, "keys") else dict(r)


def _deep_diff(obj1: Any, obj2: Any, path: str = "") -> list[dict]:
    """Recursively diff two JSON objects."""
    changes = []

    if isinstance(obj1, dict) and isinstance(obj2, dict):
        all_keys = set(obj1.keys()) | set(obj2.keys())
        for key in all_keys:
            new_path = f"{path}.{key}" if path else key
            if key not in obj1:
                changes.append({"field": new_path, "old_value": None, "new_value": obj2[key], "change_type": "added"})
            elif key not in obj2:
                changes.append({"field": new_path, "old_value": obj1[key], "new_value": None, "change_type": "removed"})
            else:
                changes.extend(_deep_diff(obj1[key], obj2[key], new_path))
    elif isinstance(obj1, list) and isinstance(obj2, list):
        # Simple list diff - compare by index
        max_len = max(len(obj1), len(obj2))
        for i in range(max_len):
            new_path = f"{path}[{i}]"
            if i >= len(obj1):
                changes.append({"field": new_path, "old_value": None, "new_value": obj2[i], "change_type": "added"})
            elif i >= len(obj2):
                changes.append({"field": new_path, "old_value": obj1[i], "new_value": None, "change_type": "removed"})
            else:
                changes.extend(_deep_diff(obj1[i], obj2[i], new_path))
    else:
        # Primitive values
        if obj1 != obj2:
            changes.append({"field": path, "old_value": obj1, "new_value": obj2, "change_type": "changed"})

    return changes


@router.get("/{product_code}/versions")
def list_versions(product_code: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db(current)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, version_number, created_at, changed_by, change_reason
            FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND deleted_at IS NULL
            ORDER BY version_number DESC
        """, (current.tenant_id, product_code))
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


@router.get("/{product_code}/versions/{version_number}")
def get_version(product_code: str, version_number: int, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db(current)
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT * FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND version_number = %s AND deleted_at IS NULL
        """, (current.tenant_id, product_code, version_number))
        row = cur.fetchone()
        cur.close()
        if not row:
            raise HTTPException(404, "Version not found")
        result = _row(row)
        # Parse snapshot JSON
        result["snapshot"] = json.loads(result["snapshot"]) if isinstance(result["snapshot"], str) else result["snapshot"]
        return result
    finally:
        release(conn)


@router.get("/{product_code}/versions/diff")
def diff_versions(product_code: str, current: CurrentUser, from_version: int = Query(..., ge=1), to_version: int = Query(..., ge=1)):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    if from_version == to_version:
        raise HTTPException(400, "from_version and to_version must be different")

    conn, release = _get_db(current)
    try:
        cur = conn.cursor()
        # Fetch both snapshots
        cur.execute("""
            SELECT version_number, snapshot FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND version_number IN (%s, %s) AND deleted_at IS NULL
        """, (current.tenant_id, product_code, from_version, to_version))
        rows = cur.fetchall()
        cur.close()

        if len(rows) != 2:
            raise HTTPException(404, "One or both versions not found")

        snapshots = {r['version_number']: json.loads(r['snapshot']) if isinstance(r['snapshot'], str) else r['snapshot'] for r in rows}
        from_snap = snapshots.get(from_version)
        to_snap = snapshots.get(to_version)

        if not from_snap or not to_snap:
            raise HTTPException(404, "One or both versions not found")

        changes = _deep_diff(from_snap, to_snap)

        return {
            "from_version": from_version,
            "to_version": to_version,
            "changes": changes,
            "total_changes": len(changes)
        }
    finally:
        release(conn)


@router.post("/{product_code}/versions/{version_number}/rollback")
def rollback_version(product_code: str, version_number: int, body: RollbackRequest, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")

    conn, release = _get_db(current)
    try:
        cur = conn.cursor()
        # Get target snapshot
        cur.execute("""
            SELECT snapshot FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND version_number = %s AND deleted_at IS NULL
        """, (current.tenant_id, product_code, version_number))
        row = cur.fetchone()
        if not row:
            cur.close()
            raise HTTPException(404, "Version not found")

        target_snapshot = json.loads(row['snapshot']) if isinstance(row['snapshot'], str) else row['snapshot']

        # Apply snapshot to all tables in single transaction
        # This is the core rollback logic - reuses existing upsert patterns
        from backend.routers.products import _upsert_product, _upsert_rules, _upsert_thresholds, _upsert_build_table, _upsert_formulas, _upsert_uw_scales

        # Update core product
        product_data = target_snapshot.get("product", {})
        if product_data:
            # Remove auto fields
            product_data.pop("id", None)
            product_data.pop("created_at", None)
            product_data.pop("updated_at", None)
            product_data.pop("version", None)
            _upsert_product(cur, current.tenant_id, product_code, product_data, current.username)

        # Update rules
        _upsert_rules(cur, current.tenant_id, product_code, target_snapshot.get("rules", []), current.username)

        # Update thresholds
        _upsert_thresholds(cur, current.tenant_id, product_code, target_snapshot.get("thresholds", []), current.username)

        # Update build table
        _upsert_build_table(cur, current.tenant_id, product_code, target_snapshot.get("build_table", []), current.username)

        # Update formulas
        _upsert_formulas(cur, current.tenant_id, product_code, target_snapshot.get("formulas", []), current.username)

        # Update uw_scales
        _upsert_uw_scales(cur, current.tenant_id, product_code, target_snapshot.get("uw_scales", []), current.username)

        # Create new version from rollback (uses same connection/transaction)
        from backend.services.product_snapshot import create_product_snapshot
        new_version = create_product_snapshot(conn, current.tenant_id, product_code, current.username,
                                               f"Rollback to version {version_number}: {body.reason}")

        conn.commit()

        cur.close()
        return {
            "version_number": new_version,
            "rollback_from_version": version_number,
            "message": f"Product rolled back to version {version_number}, created new version {new_version}"
        }
    except Exception as e:
        conn.rollback()
        raise
    finally:
        release(conn)