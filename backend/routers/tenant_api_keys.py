"""
backend/routers/tenant_api_keys.py
──────────────────────────────────
GET    /tenant/api-keys       — list tenant API keys (admin)
POST   /tenant/api-keys       — create API key, returns secret once (admin)
DELETE /tenant/api-keys/{id}  — revoke API key (admin)
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from backend.deps import CurrentUser
import secrets
import bcrypt as bcrypt_lib

router = APIRouter(prefix="/tenant", tags=["tenant"])

# Allowed scopes for API keys
ALLOWED_SCOPES = {
    "products:read", "products:write",
    "evaluations:read", "evaluations:write",
    "cases:read", "cases:write"
}


class KeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    scopes: list[str] = Field(default_factory=list)
    expires_in_days: int = Field(90, ge=1, le=365)

    @field_validator('scopes')
    @classmethod
    def validate_scopes(cls, v: list[str]) -> list[str]:
        for scope in v:
            if scope not in ALLOWED_SCOPES:
                raise ValueError(f"Invalid scope: {scope}. Allowed: {sorted(ALLOWED_SCOPES)}")
        return v


def _get_db():
    from backend.database import get_conn, release_conn
    return get_conn(), release_conn


def _row(r):
    return dict(r) if hasattr(r, "keys") else dict(r)


def _generate_key() -> tuple[str, str, str]:
    """Generate API key: returns (full_key, prefix, hash)."""
    # Format: rk_live_<32 hex chars>, prefix: rk_live_<4 hex> (11 chars for varchar(12) safety)
    random_part = secrets.token_hex(16)  # 32 hex chars
    full_key = f"rk_live_{random_part}"
    prefix = f"rk_live_{random_part[:4]}"  # 7 + 4 = 11 chars
    key_hash = bcrypt_lib.hashpw(full_key.encode('utf-8'), bcrypt_lib.gensalt()).decode('utf-8')
    return full_key, prefix, key_hash


def _mask_key(prefix: str) -> str:
    """Return masked key for display: rk_live_abc1****"""
    return f"{prefix[:12]}****"


@router.get("/api-keys")
def list_keys(current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name, key_prefix, scopes, expires_at, last_used_at, revoked_at, created_at
            FROM api_key
            WHERE tenant_id = %s::uuid AND revoked_at IS NULL
            ORDER BY created_at DESC
        """, (current.tenant_id,))
        rows = cur.fetchall()
        cur.close()
        return [{
            "id": str(r["id"]),
            "name": r["name"],
            "masked": _mask_key(r["key_prefix"]),
            "scopes": r["scopes"],
            "expires_at": r["expires_at"],
            "last_used_at": r["last_used_at"],
            "created_at": r["created_at"],
        } for r in rows]
    finally:
        release(conn)


@router.post("/api-keys")
def create_key(body: KeyCreate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")

    # Validate scopes
    for scope in body.scopes:
        if scope not in ALLOWED_SCOPES:
            raise HTTPException(400, f"Invalid scope: {scope}")

    full_key, prefix, key_hash = _generate_key()

    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Look up current user's UUID for created_by
        cur.execute("SELECT id FROM uw_user WHERE username = %s AND tenant_id = %s::uuid",
                    (current.username, current.tenant_id))
        inviter = cur.fetchone()
        created_by = inviter['id'] if inviter else None

        expires_at = None
        if body.expires_in_days:
            from datetime import datetime, timedelta
            expires_at = datetime.utcnow() + timedelta(days=body.expires_in_days)

        cur.execute("""
            INSERT INTO api_key (tenant_id, name, key_hash, key_prefix, scopes, expires_at, created_by)
            VALUES (%s::uuid, %s, %s, %s, %s, %s, %s)
            RETURNING id, name, key_prefix, scopes, expires_at, created_at
        """, (current.tenant_id, body.name, key_hash, prefix, body.scopes, expires_at, created_by))

        row = cur.fetchone()
        conn.commit()
        cur.close()

        result = _row(row)
        result["api_key"] = full_key  # Return plaintext secret ONCE
        return result
    finally:
        release(conn)


@router.delete("/api-keys/{key_id}")
def revoke_key(key_id: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Check key belongs to same tenant
        cur.execute("SELECT id FROM api_key WHERE id = %s::uuid AND tenant_id = %s::uuid",
                    (key_id, current.tenant_id))
        if not cur.fetchone():
            raise HTTPException(404, "API key not found in this tenant")

        # Soft revoke
        cur.execute("""
            UPDATE api_key SET revoked_at = now() WHERE id = %s::uuid
        """, (key_id,))
        conn.commit()
        cur.close()
        return {"status": "revoked"}
    finally:
        release(conn)