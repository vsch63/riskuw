"""
backend/routers/bundles.py
────────────────────────────
Rule Bundles router — CRUD for reusable rule collections and one-click product assignment.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
import psycopg2.errors

from deps import CurrentUser
from contextlib import contextmanager
from database import get_conn as _borrow_conn, release_conn


@contextmanager
def get_conn():
    """Commit/rollback the bundle transaction and return the pooled connection."""
    conn = _borrow_conn()
    try:
        with conn:
            yield conn
    finally:
        release_conn(conn)

router = APIRouter(prefix="/bundles", tags=["Rule Bundles"])


# ──────────────────────────────────────────────────────────────────────────────
# Pydantic Models
# ──────────────────────────────────────────────────────────────────────────────

class BundleIn(BaseModel):
    bundle_name: str = Field(..., min_length=1, max_length=100)
    description: str | None = None
    is_active: bool = True


class BundleOut(BaseModel):
    id: str
    tenant_id: str
    bundle_name: str
    description: str | None
    is_active: bool
    rule_count: int
    created_by: str
    created_at: str


class BundleDetailOut(BundleOut):
    rules: list["BundleRuleOut"]


class BundleRuleIn(BaseModel):
    rule_id: str = Field(..., min_length=1, max_length=50)
    source_type: Literal["LIBRARY", "CUSTOM"]
    sort_order: int = 0


class BundleRuleOut(BaseModel):
    id: str
    bundle_id: str
    rule_id: str
    source_type: Literal["LIBRARY", "CUSTOM"]
    sort_order: int
    created_at: str


class BundleRulesIn(BaseModel):
    rules: list[BundleRuleIn]


class BundleAssignIn(BaseModel):
    product_code: str = Field(..., min_length=1, max_length=50)
    replace_existing: bool = False
    is_enabled: bool = True


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _check_admin(user: CurrentUser) -> None:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")


def _get_bundle(conn, tenant_id: str, bundle_id: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, tenant_id, bundle_name, description, is_active,
                   created_by, updated_by, created_at, updated_at
            FROM rule_bundle
            WHERE id = %s AND tenant_id = %s
            """,
            (bundle_id, tenant_id),
        )
        row = cur.fetchone()
        if row:
            return dict(row)
        return None


def _get_bundle_with_rules(conn, tenant_id: str, bundle_id: str) -> dict | None:
    bundle = _get_bundle(conn, tenant_id, bundle_id)
    if not bundle:
        return None
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, bundle_id, rule_id, source_type, sort_order, created_at
            FROM rule_bundle_rule
            WHERE bundle_id = %s
            ORDER BY sort_order, rule_id
            """,
            (bundle_id,),
        )
        bundle["rules"] = [dict(r) for r in cur.fetchall()]
    return bundle


def _count_bundle_rules(conn, tenant_id: str, bundle_id: str) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) AS c FROM rule_bundle_rule WHERE bundle_id = %s",
            (bundle_id,),
        )
        return cur.fetchone()["c"]


# ──────────────────────────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────────────────────────

@router.get("", response_model=list[BundleOut])
def list_bundles(
    user: CurrentUser,
    active_only: bool = Query(True, description="Filter to active bundles only"),
):
    """List all bundles for the tenant with rule counts."""
    with get_conn() as conn:
        with conn.cursor() as cur:
            sql = """
                SELECT b.id, b.tenant_id, b.bundle_name, b.description, b.is_active,
                       b.created_by, b.created_at,
                       COUNT(r.id) AS rule_count
                FROM rule_bundle b
                LEFT JOIN rule_bundle_rule r ON r.bundle_id = b.id
                WHERE b.tenant_id = %s
            """
            params = [user.tenant_id]
            if active_only:
                sql += " AND b.is_active = true"
            sql += " GROUP BY b.id ORDER BY b.bundle_name"
            cur.execute(sql, params)
            rows = cur.fetchall()
            result = [dict(r) for r in rows]
            for r in result:
                if "created_at" in r and not isinstance(r["created_at"], str):
                    r["created_at"] = str(r["created_at"])
            return result


@router.post("", response_model=BundleOut, status_code=status.HTTP_201_CREATED)
def create_bundle(
    body: BundleIn,
    user: CurrentUser,
):
    """Create a new rule bundle (admin only)."""
    _check_admin(user)
    with get_conn() as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    """
                    INSERT INTO rule_bundle (tenant_id, bundle_name, description, is_active, created_by, updated_by)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id, tenant_id, bundle_name, description, is_active, created_by, created_at
                    """,
                    (user.tenant_id, body.bundle_name, body.description, body.is_active, user.username, user.username),
                )
            except psycopg2.errors.UniqueViolation:
                raise HTTPException(status_code=409, detail="Bundle name already exists in this tenant")
            row = cur.fetchone()
            d = dict(row)
            d["rule_count"] = 0
            d["created_at"] = str(d["created_at"])
            return d


@router.get("/{bundle_id}", response_model=BundleDetailOut)
def get_bundle(
    bundle_id: str,
    user: CurrentUser,
):
    """Get bundle with its rules."""
    with get_conn() as conn:
        bundle = _get_bundle_with_rules(conn, user.tenant_id, bundle_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Bundle not found")
    bundle["rule_count"] = len(bundle.get("rules", []))
    if "created_at" in bundle and not isinstance(bundle["created_at"], str):
        bundle["created_at"] = str(bundle["created_at"])
    # Also convert created_at in rules
    for rule in bundle.get("rules", []):
        if "created_at" in rule and not isinstance(rule["created_at"], str):
            rule["created_at"] = str(rule["created_at"])
    return bundle


@router.put("/{bundle_id}", response_model=BundleOut)
def update_bundle(
    bundle_id: str,
    body: BundleIn,
    user: CurrentUser,
):
    """Update bundle header (admin only)."""
    _check_admin(user)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE rule_bundle
                SET bundle_name = %s, description = %s, is_active = %s, updated_by = %s
                WHERE id = %s AND tenant_id = %s
                RETURNING id, tenant_id, bundle_name, description, is_active, created_by, created_at
                """,
                (body.bundle_name, body.description, body.is_active, user.username, bundle_id, user.tenant_id),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Bundle not found")
            d = dict(row)
            if "created_at" in d and not isinstance(d["created_at"], str):
                d["created_at"] = str(d["created_at"])
            # Get rule count
            cur.execute("SELECT COUNT(*) AS c FROM rule_bundle_rule WHERE bundle_id = %s", (bundle_id,))
            d["rule_count"] = cur.fetchone()["c"]
            return d


@router.delete("/{bundle_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bundle(
    bundle_id: str,
    user: CurrentUser,
):
    """Delete a bundle and its rules (admin only)."""
    _check_admin(user)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM rule_bundle WHERE id = %s AND tenant_id = %s",
                (bundle_id, user.tenant_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Bundle not found")


# ── Bundle Rules ──────────────────────────────────────────────────────────────

@router.post("/{bundle_id}/rules", status_code=status.HTTP_201_CREATED)
def add_rules_to_bundle(
    bundle_id: str,
    body: BundleRulesIn,
    user: CurrentUser,
):
    """Add rules to a bundle (admin only)."""
    _check_admin(user)
    if not body.rules:
        raise HTTPException(status_code=400, detail="No rules provided")

    # Verify bundle exists and belongs to tenant
    with get_conn() as conn:
        bundle = _get_bundle(conn, user.tenant_id, bundle_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Bundle not found")

    with get_conn() as conn:
        with conn.cursor() as cur:
            inserted = []
            for i, rule in enumerate(body.rules):
                cur.execute(
                    """
                    INSERT INTO rule_bundle_rule (bundle_id, rule_id, source_type, sort_order)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (bundle_id, rule_id, source_type) DO UPDATE SET
                        sort_order = EXCLUDED.sort_order
                    RETURNING id, bundle_id, rule_id, source_type, sort_order, created_at
                    """,
                    (bundle_id, rule.rule_id, rule.source_type, rule.sort_order or i),
                )
                row = dict(cur.fetchone())
                if "created_at" in row and not isinstance(row["created_at"], str):
                    row["created_at"] = str(row["created_at"])
                inserted.append(row)
            return {"added": len(inserted), "rules": inserted}


@router.delete("/{bundle_id}/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_rule_from_bundle(
    bundle_id: str,
    rule_id: str,
    user: CurrentUser,
    source_type: Literal["LIBRARY", "CUSTOM"] = Query(...),
):
    """Remove a rule from a bundle (admin only)."""
    _check_admin(user)
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM rule_bundle_rule
                WHERE bundle_id = %s AND rule_id = %s AND source_type = %s
                  AND bundle_id IN (SELECT id FROM rule_bundle WHERE tenant_id=%s)
                """,
                (bundle_id, rule_id, source_type, user.tenant_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Bundle rule not found")


# ── Bundle Assignment ─────────────────────────────────────────────────────────

# Import here to avoid circular dependency with products router
from routers.products import assign_bulk_rules_internal, BulkRuleIn


@router.post("/{bundle_id}/assign", status_code=status.HTTP_200_OK)
def assign_bundle_to_product(
    bundle_id: str,
    body: BundleAssignIn,
    user: CurrentUser,
):
    """
    Assign a bundle's rules to a product.
    Expands bundle rules and calls the existing bulk assign endpoint logic.
    """
    _check_admin(user)

    # Get bundle with rules
    with get_conn() as conn:
        bundle = _get_bundle_with_rules(conn, user.tenant_id, bundle_id)
    if not bundle:
        raise HTTPException(status_code=404, detail="Bundle not found")

    if not bundle["rules"]:
        raise HTTPException(status_code=400, detail="Bundle has no rules to assign")

    # Prepare rules for bulk assign - convert to BulkRuleIn models
    rules_payload = [
        BulkRuleIn(
            rule_id=r["rule_id"],
            source_type=r["source_type"],
            is_enabled=body.is_enabled,
        )
        for r in bundle["rules"]
    ]

    result = assign_bulk_rules_internal(
        tenant_id=user.tenant_id,
        product_code=body.product_code,
        rules=rules_payload,
        replace_existing=body.replace_existing,
        username=user.username,
    )

    # Audit log
    import json
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO audit_trail (tenant_id, event_category, event_type, entity_type, entity_id, entity_ref, actor_username, after_state)
                VALUES (%s, 'CONFIG', 'rule_bundle_assign', 'rule_bundle', %s, %s, %s, %s)
                """,
                (
                    user.tenant_id,
                    bundle_id,
                    bundle_id,
                    user.username,
                    json.dumps({
                        "bundle_id": bundle_id,
                        "bundle_name": bundle["bundle_name"],
                        "product_code": body.product_code,
                        "replace_excluding": body.replace_existing,
                        "rule_count": len(rules_payload),
                    }),
                ),
            )

    return {"ok": True, "product_code": body.product_code, "rules_assigned": result.get("rules_assigned", len(rules_payload)), "rules_skipped": 0}