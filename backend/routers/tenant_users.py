"""
backend/routers/tenant_users.py
──────────────────────────────────
GET    /tenant/users              — list tenant users (admin)
POST   /tenant/users/invite       — invite user (admin)
PUT    /tenant/users/{id}/role    — update user role (admin)
DELETE /tenant/users/{id}         — soft delete user (admin)
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, EmailStr
from typing import Optional
from backend.deps import CurrentUser
import secrets
import string
import bcrypt as bcrypt_lib

router = APIRouter(prefix="/tenant", tags=["tenant"])


class InviteRequest(BaseModel):
    email: EmailStr
    role: str = Field("underwriter", pattern="^(admin|senior_underwriter|underwriter|agent|readonly)$")


class RoleUpdate(BaseModel):
    role: str = Field(..., pattern="^(admin|senior_underwriter|underwriter|agent|readonly)$")


def _get_db():
    from backend.database import get_conn, release_conn
    return get_conn(), release_conn


def _row(r):
    return dict(r) if hasattr(r, "keys") else dict(r)


def _generate_temp_password(length: int = 16) -> str:
    """Generate a temporary password for invited users (bcrypt max 72 bytes)."""
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def _hash_password(password: str) -> str:
    """Hash password using bcrypt."""
    return bcrypt_lib.hashpw(password.encode('utf-8'), bcrypt_lib.gensalt()).decode('utf-8')


@router.get("/users")
def list_users(current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, username, email, full_name, role, is_active, is_deleted,
                   created_at, updated_at, invited_at, invited_by, must_change_password
            FROM uw_user
            WHERE tenant_id = %s::uuid AND is_deleted = false
            ORDER BY created_at DESC
        """, (current.tenant_id,))
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


@router.post("/users/invite")
def invite_user(body: InviteRequest, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")

    # Check if user already exists in this tenant
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id FROM uw_user
            WHERE email = %s AND tenant_id = %s::uuid AND is_deleted = false
        """, (body.email, current.tenant_id))
        existing = cur.fetchone()
        if existing:
            raise HTTPException(409, "User with this email already exists in tenant")

        # Generate temporary password (user must change on first login)
        temp_password = _generate_temp_password()
        password_hash = _hash_password(temp_password)

        # Look up current user's UUID for invited_by (nullable FK)
        cur.execute("SELECT id FROM uw_user WHERE username = %s AND tenant_id = %s::uuid",
                    (current.username, current.tenant_id))
        inviter = cur.fetchone()
        inviter_id = inviter['id'] if inviter else None

        # Insert new user with invite columns
        cur.execute("""
            INSERT INTO uw_user (id, username, email, hashed_password, full_name, role,
                                 is_active, is_deleted, tenant_id, created_by, updated_by,
                                 invited_at, invited_by, must_change_password, version)
            VALUES (gen_random_uuid(), %s, %s, %s, %s, %s, true, false, %s::uuid, %s, %s, now(), %s, true, 1)
            RETURNING id, username, email, full_name, role, is_active, is_deleted,
                      created_at, updated_at, invited_at, invited_by, must_change_password
        """, (
            body.email,  # username = email
            body.email,
            password_hash,
            body.email.split('@')[0],  # default full_name
            body.role,
            current.tenant_id,
            current.username,  # created_by
            current.username,  # updated_by
            inviter_id,  # invited_by = inviting user's UUID (nullable)
        ))

        row = cur.fetchone()
        conn.commit()
        cur.close()
        return _row(row)
    finally:
        release(conn)


@router.put("/users/{user_id}/role")
def update_user_role(user_id: str, body: RoleUpdate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Check user belongs to same tenant
        cur.execute("SELECT id FROM uw_user WHERE id = %s::uuid AND tenant_id = %s::uuid",
                    (user_id, current.tenant_id))
        if not cur.fetchone():
            raise HTTPException(404, "User not found in this tenant")

        # Prevent removing last admin
        if body.role != "admin":
            cur.execute("""
                SELECT COUNT(*) as cnt FROM uw_user
                WHERE tenant_id = %s::uuid AND role = 'admin' AND is_deleted = false
            """, (current.tenant_id,))
            admin_count = cur.fetchone()['cnt']
            cur.execute("SELECT role FROM uw_user WHERE id = %s::uuid", (user_id,))
            target_role = cur.fetchone()['role']
            if admin_count <= 1 and target_role == "admin":
                raise HTTPException(400, "Cannot remove last admin from tenant")

        cur.execute("""
            UPDATE uw_user
            SET role = %s, updated_by = %s, updated_at = now()
            WHERE id = %s::uuid AND tenant_id = %s::uuid AND is_deleted = false
            RETURNING id, username, email, full_name, role, is_active, is_deleted,
                      created_at, updated_at, invited_at, invited_by, must_change_password
        """, (body.role, current.username, user_id, current.tenant_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "User not found")
        conn.commit()
        cur.close()
        return _row(row)
    finally:
        release(conn)


@router.delete("/users/{user_id}")
def delete_user(user_id: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Check user belongs to same tenant
        cur.execute("SELECT id, role FROM uw_user WHERE id = %s::uuid AND tenant_id = %s::uuid",
                    (user_id, current.tenant_id))
        user = cur.fetchone()
        if not user:
            raise HTTPException(404, "User not found in this tenant")

        # Prevent deleting last admin
        if user['role'] == "admin":
            cur.execute("""
                SELECT COUNT(*) as cnt FROM uw_user
                WHERE tenant_id = %s::uuid AND role = 'admin' AND is_deleted = false
            """, (current.tenant_id,))
            admin_count = cur.fetchone()['cnt']
            if admin_count <= 1:
                raise HTTPException(400, "Cannot delete last admin from tenant")

        # Soft delete
        cur.execute("""
            UPDATE uw_user
            SET is_deleted = true, updated_by = %s, updated_at = now()
            WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (current.username, user_id, current.tenant_id))
        conn.commit()
        cur.close()
        return {"status": "deleted"}
    finally:
        release(conn)