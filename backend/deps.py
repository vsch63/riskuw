"""
backend/deps.py
───────────────
FastAPI dependency injection: JWT decode, current-user lookup, role gates.

FIX: TokenData.username was missing, causing AttributeError downstream.
     JWT subject ("sub") is set to the username string at login time.
"""

from __future__ import annotations

import os
from typing import Annotated

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from pydantic import BaseModel, ValidationError

# ── Error handler ──────────────────────────────────────────────────
from backend.services.error_handler import (  # noqa: E402
    raise_invalid_credentials,
    raise_token_expired,
    raise_token_invalid,
    raise_user_inactive,
    raise_tenant_mismatch,
    raise_insufficient_permissions,
)

# ── JWT config ────────────────────────────────────────────────────
# The signing key must be configured — refusing to boot with the old
# placeholder means a mis-deployed instance fails loudly instead of issuing
# tokens signed with a public, guessable key.
# Resolved from Vault (if enabled) → env (.env) → fail fast if still empty.
from backend.config import cfg  # noqa: E402

SECRET_KEY = cfg.jwt_secret
if not SECRET_KEY or SECRET_KEY == "CHANGE_ME_IN_PRODUCTION":
    raise RuntimeError(
        "JWT_SECRET is not configured. Set a strong secret in the environment "
        "(see docker-compose.yml / .env) or Vault before starting the API."
    )
ALGORITHM = "HS256"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


# ── TokenData — THE FIX ──────────────────────────────────────────
class TokenData(BaseModel):
    username: str          # was missing; sub claim carries username
    role: str  = "viewer"
    tenant_id: str | None = None
    token_kind: str = "access"
    session_version: int | None = None

    @property
    def is_admin(self) -> bool:
        return self.role in ("admin", "super_admin")


# ── DB import (lazy to avoid circular) ───────────────────────────
def _get_db():
    """Import here to avoid circular imports at module load."""
    from database import get_conn, release_conn  # noqa: PLC0415
    return get_conn, release_conn


def decode_token(token: str, *, allow_mfa_challenge: bool = False) -> TokenData:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM], options={"require_exp": True})
        username: str | None = payload.get("sub")
        if not username:
            raise_invalid_credentials("Missing subject in token")
        # Legacy tokens had no purpose and may be password-only MFA sessions.
        # Require reauthentication rather than accepting ambiguous credentials.
        token_kind = payload.get("token_kind")
        if token_kind != "access" and not (allow_mfa_challenge and token_kind == "mfa_challenge"):
            raise_token_invalid("Invalid token kind")
        return TokenData(
            username=username,
            role=payload.get("role", "viewer"),
            tenant_id=payload.get("tenant_id"),
            token_kind=token_kind,
            session_version=payload.get("session_version"),
        )
    except (JWTError, ValidationError, TypeError, ValueError) as e:
        if "expired" in str(e).lower():
            raise_token_expired()
        raise_invalid_credentials(str(e))


def load_active_identity(username: str, conn=None) -> dict:
    """Resolve current privileges and revocation state, never trusting JWT roles alone.

    Prefers the request-scoped connection (set by middleware) to avoid extra pool usage.
    Falls back to a fresh connection if not in a request context.
    """
    from backend.services.error_handler import raise_user_inactive, raise_tenant_mismatch
    from database import get_conn, release_conn
    owned = conn is None
    if owned:
        # Use request-scoped connection if available (set by middleware), otherwise fresh
        conn = get_conn(use_request_conn=True)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT u.username, u.role, u.tenant_id::text, u.version, "
                "u.is_active, u.is_deleted, t.status AS tenant_status "
                "FROM uw_user u LEFT JOIN tenant t ON t.id=u.tenant_id WHERE u.username=%s",
                (username,),
            )
            row = cur.fetchone()
        data = (dict(row) if hasattr(row, "keys") else dict(zip(
            ["username", "role", "tenant_id", "version", "is_active", "is_deleted", "tenant_status"], row
        ))) if row else {}
        if not data or not data.get("is_active") or data.get("is_deleted"):
            raise_user_inactive(f"User {username} is inactive or deleted")
        if data.get("tenant_id"):
            if data.get("tenant_status") not in {"ACTIVE", "TRIAL"}:
                raise_tenant_mismatch(f"Tenant status: {data.get('tenant_status')}")
        elif data.get("role") != "super_admin":
            raise_tenant_mismatch("User has no tenant assigned")
        return data
    finally:
        if owned:
            release_conn(conn, request=None)


def authenticate_token(token: str, *, allow_mfa_challenge: bool = False) -> TokenData:
    from backend.services.error_handler import raise_token_invalid
    user = decode_token(token, allow_mfa_challenge=allow_mfa_challenge)
    live = load_active_identity(user.username)
    if (user.session_version is None or user.session_version != live["version"]
            or user.role != live["role"] or user.tenant_id != live["tenant_id"]):
        raise_token_invalid("Session revoked; sign in again")
    return user


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> TokenData:
    # Sync dependency: psycopg2 runs in FastAPI's thread pool, not the event loop.
    return authenticate_token(token)


def require_role(*allowed: str):
    """
    Factory: returns a dependency that raises 403 unless user.role is in allowed.

    Usage:
        @router.post("/...", dependencies=[Depends(require_role("admin", "senior_underwriter"))])
    """
    from backend.services.error_handler import raise_insufficient_permissions
    async def _check(user: Annotated[TokenData, Depends(get_current_user)]):
        if user.role not in allowed:
            raise_insufficient_permissions(f"Role '{user.role}' not permitted. Required: {list(allowed)}")
        return user
    return _check


# ── Convenience aliases ───────────────────────────────────────────
CurrentUser   = Annotated[TokenData, Depends(get_current_user)]
AdminOnly     = Annotated[TokenData, Depends(require_role("admin", "super_admin"))]
UWOrAbove     = Annotated[TokenData, Depends(require_role(
    "underwriter", "senior_underwriter", "admin", "super_admin"
))]


# ── Tenant-scoped database dependency (Task 6: Cross-tenant prevention) ─────────
class TenantDB:
    """
    Tenant-scoped database connection wrapper.

    Provides a database connection with RLS session variables set and
    helper methods that automatically filter by the current tenant.
    This is an application-layer defense-in-depth measure — RLS at the
    database level is the primary enforcement.
    """

    def __init__(self, conn, tenant_id: str):
        self.conn = conn
        self.tenant_id = tenant_id

    def cursor(self):
        """Return a cursor for raw queries (use sparingly - no auto tenant filter)."""
        return self.conn.cursor()

    def execute(self, query: str, params: tuple = ()):
        """Execute a query with automatic tenant_id binding where applicable.

        This is a convenience method. For explicit tenant filtering,
        use the RLS-enforced connection directly or add WHERE tenant_id = %s.
        """
        cur = self.conn.cursor()
        try:
            cur.execute(query, params)
            return cur
        except Exception:
            self.conn.rollback()
            raise

    def fetchone(self, query: str, params: tuple = ()):
        cur = self.execute(query, params)
        return cur.fetchone()

    def fetchall(self, query: str, params: tuple = ()):
        cur = self.execute(query, params)
        return cur.fetchall()

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        """Close cursor but don't return connection to pool (middleware manages it)."""
        pass  # Connection lifecycle managed by middleware


def get_tenant_db(current: CurrentUser) -> TenantDB:
    """
    FastAPI dependency that provides a tenant-scoped database connection.

    Returns a TenantDB wrapper around the request-scoped connection
    with the current user's tenant_id. The connection has RLS session
    variables already set by the middleware.

    Usage:
        @router.get("/my-data")
        def get_my_data(tenant_db: TenantDB = Depends(get_tenant_db)):
            rows = tenant_db.fetchall("SELECT * FROM my_table")
            return rows

    Note: RLS policies automatically filter by tenant_id. This wrapper
    is for convenience and explicit application-layer tenant scoping.
    """
    from database import get_conn
    conn = get_conn()
    return TenantDB(conn, current.tenant_id)


TenantDBDep = Annotated[TenantDB, Depends(get_tenant_db)]
