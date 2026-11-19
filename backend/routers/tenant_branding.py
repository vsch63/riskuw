"""
backend/routers/tenant_branding.py
──────────────────────────────────
GET  /tenant/branding   — get tenant branding (admin)
PUT  /tenant/branding   — update tenant branding (admin)
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from backend.deps import CurrentUser

router = APIRouter(prefix="/tenant", tags=["tenant"])


class BrandingUpdate(BaseModel):
    logo_url: Optional[str] = None
    primary_color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    secondary_color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    favicon_url: Optional[str] = None
    company_name: Optional[str] = Field(None, max_length=120)
    support_email: Optional[str] = Field(None, max_length=255)


def _get_db():
    from backend.database import get_conn, release_conn
    return get_conn(), release_conn


def _row(r):
    return dict(r) if hasattr(r, "keys") else dict(r)


@router.get("/branding")
def get_branding(current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM tenant_branding WHERE tenant_id=%s::uuid", (current.tenant_id,))
        row = cur.fetchone()
        cur.close()
        return _row(row) if row else {}
    finally:
        release(conn)


@router.put("/branding")
def update_branding(body: BrandingUpdate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(400, "No fields to update")
    updates["updated_by"] = current.username
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Upsert
        set_cols = [k for k in updates if k != "updated_by"]
        set_vals = [updates[k] for k in set_cols]
        sets = ", ".join(f"{k}=%s" for k in set_cols)
        placeholders = ", ".join(["%s"] * len(set_vals))
        # INSERT: tenant_id + set_vals (N+1 placeholders)
        # UPDATE: set_vals + updated_by (N+1 placeholders)
        # Total: 2N+2 placeholders
        vals = [current.tenant_id] + set_vals + set_vals + [current.username]
        query = """
            INSERT INTO tenant_branding (tenant_id, {set_cols})
            VALUES (%s::uuid, {placeholders})
            ON CONFLICT (tenant_id) DO UPDATE SET {sets}, updated_by=%s, updated_at=now()
            RETURNING *
        """.format(set_cols=", ".join(set_cols), placeholders=placeholders, sets=sets)
        cur.execute(query, tuple(vals))
        row = cur.fetchone()
        conn.commit()
        cur.close()
        return _row(row)
    finally:
        release(conn)