"""
backend/routers/auth.py
────────────────────────
Handles:  POST /auth/login
          POST /auth/verify-mfa
          GET  /auth/users
          GET  /auth/users/:username
          POST /auth/register
          POST /auth/users/:username/deactivate
          POST /auth/users/:username/activate
          POST /auth/users/:username/change-role
          POST /auth/users/:username/reset-password
          PATCH /auth/users/:username

Tables:   uw_user · mfa_config · login_attempts · audit_trail
"""

import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import psycopg2
import pyotp
from fastapi import APIRouter, Depends, Request, HTTPException
from jose import jwt
from deps import CurrentUser, AdminOnly, TokenData, get_current_user, SECRET_KEY, ALGORITHM
from backend.config import cfg
from schemas.auth import (
    LoginRequest, MFAVerifyRequest, MFASetupRequest, MFAVerifySetupRequest,
    TokenResponse, UserCreate, UserOut, PasswordReset,
)
from backend.services.error_handler import (
    raise_invalid_credentials,
    raise_account_locked,
    raise_mfa_required,
    raise_mfa_invalid,
    raise_token_invalid,
    raise_not_found_error,
    raise_insufficient_permissions,
    raise_unprocessable_error,
    raise_conflict_error,
)

router = APIRouter(prefix="/auth", tags=["auth"])

logger = logging.getLogger("uw_platform")

# When cfg.mfa_enforced is true, users with these roles must have TOTP set up.
MFA_ENFORCED_ROLES = {
    "admin", "super_admin", "underwriter", "senior_underwriter", "agent",
}

# ── Helpers ───────────────────────────────────────────────────────
# Use request-scoped connection so RLS session variables (set by middleware) are available.
# The middleware sets app.current_tenant_id via SET (session-scoped), which persists across rollback.
# Return a release function that passes the request so release_conn knows not to release
# request-scoped connections (middleware manages their lifecycle).
def _get_db(request=None):
    from database import get_conn, release_conn
    conn = get_conn(request, use_request_conn=True)
    def _release(c):
        release_conn(c, request)
    return conn, _release


def _assert_admin_target(cur, current: TokenData, username: str, new_role: str | None = None) -> dict:
    """Resolve an administrative target and enforce tenant/role boundaries."""
    cur.execute(
        "SELECT username, role, tenant_id::text FROM uw_user WHERE username=%s AND is_deleted=false",
        (username,),
    )
    row = cur.fetchone()
    if not row:
        raise_not_found_error("AUTH_USER_INACTIVE", f"User not found: {username}")
    target = dict(row) if hasattr(row, "keys") else dict(zip(["username", "role", "tenant_id"], row))

    if current.role == "admin":
        if target.get("tenant_id") != current.tenant_id:
            raise HTTPException(status_code=403, detail="Administrators can only manage users in their tenant")
        if target.get("role") in {"super_admin", "admin"} or new_role in {"super_admin", "admin"}:
            raise HTTPException(status_code=403, detail="Tenant administrators cannot manage platform or administrator roles")
    elif current.role != "super_admin":
        raise HTTPException(status_code=403, detail="Forbidden")
    return target


def _hash(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def _validate_password_strength(password: str) -> None:
    """Enforce the password policy: >= 8 chars with at least one letter and
    one digit. Raises HTTPException 400 when the policy is violated."""
    if len(password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        raise HTTPException(
            status_code=400,
            detail="Password must contain at least one letter and one number",
        )

def _verify(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except Exception:
        return False

def _make_token(
    username: str,
    role: str,
    tenant_id: str | None,
    expires_minutes: int = 480,
    token_kind: str = "access",
    conn=None,
) -> str:
    from deps import load_active_identity
    identity = load_active_identity(username, conn)
    payload = {
        "sub": username,
        "role": identity["role"],
        "tenant_id": identity["tenant_id"],
        "session_version": identity["version"],
        "token_kind": token_kind,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def _audit(conn, event_type: str, actor: str, entity_id: str, after: dict,
           ip: str | None = None, tenant_id: str | None = None):
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO audit_trail
              (event_category, event_type, actor_username, entity_type,
               entity_id, after_state, actor_ip, tenant_id, source)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'API')
            """,
            ("AUTH", event_type, actor, "uw_user", entity_id,
             __import__("json").dumps(after), ip, tenant_id),
        )
        cur.close()
    except Exception:
        pass  # audit failure must never break the primary operation


# ── Login ─────────────────────────────────────────────────────────

@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request):
    # Use fresh connection from pool (not request-scoped) since middleware
    # returns early for unauthenticated requests and may leave pooled
    # connections in inconsistent state.
    from database import get_conn, release_conn
    conn = get_conn(use_request_conn=False)
    ip = request.client.host if request.client else None
    try:
        # Ensure clean transaction state
        conn.rollback()
        # ── SSO (LDAP) login ──────────────────────────────────────
        # Corporate-directory credentials: bind against the LDAP provider and
        # resolve (or JIT-provision) the RiskUW account. Lockout/MFA do not
        # apply — the directory owns authentication and MFA policy here.
        if body.sso_provider:
            from services.sso import SSOError, ldap_authenticate, load_provider
            try:
                provider = load_provider(conn, body.sso_provider, active=True)
                result = ldap_authenticate(provider, body.username, body.password, conn)
            except SSOError as e:
                raise HTTPException(status_code=e.status_code, detail=e.detail)
            _update_last_login(conn, result["username"])
            conn.commit()
            return TokenResponse(
                access_token=_make_token(result["username"], result["role"], result["tenant_id"], conn=conn),
                username=result["username"],
                role=result["role"],
                full_name=result.get("full_name"),
                tenant_id=result.get("tenant_id"),
                tenant_name=result.get("tenant_name"),
            )

        cur = conn.cursor()

        # Disable RLS for login query — we don't have tenant context yet
        cur.execute("SET LOCAL row_security = off")

        # Check lockout
        cur.execute(
            "SELECT locked_until FROM login_attempts WHERE username = %s",
            (body.username,),
        )
        row = cur.fetchone()
        if row:
            locked = row[0] if isinstance(row, tuple) else row.get("locked_until")
            if locked and locked > datetime.now(timezone.utc):
                raise_account_locked(f"Account locked until {locked.isoformat()}. Too many failed attempts.")

        # Fetch user — accept both username and email (industry standard)
        cur.execute(
            "SELECT u.username, u.hashed_password, u.role, u.is_active, u.full_name, "
            "u.tenant_id::text, t.tenant_name, u.must_change_password "
            "FROM uw_user u LEFT JOIN tenant t ON t.id = u.tenant_id "
            "WHERE u.username = %s AND u.is_deleted = false",
            (body.username,),
        )
        user = cur.fetchone()

        # Fallback: try email lookup if username not found
        if not user and "@" in (body.username or ""):
            cur.execute(
                "SELECT u.username, u.hashed_password, u.role, u.is_active, u.full_name, "
                "u.tenant_id::text, t.tenant_name, u.must_change_password "
                "FROM uw_user u LEFT JOIN tenant t ON t.id = u.tenant_id "
                "WHERE u.email = %s AND u.is_deleted = false",
                (body.username,),
            )
            user = cur.fetchone()
        user_dict: dict[str, Any] = (
            dict(user) if hasattr(user, "keys") else
            dict(zip(["username", "hashed_password", "role", "is_active", "full_name", "tenant_id", "tenant_name", "must_change_password"], user))
        ) if user else {}

        if not user or not user_dict.get("is_active"):
            _record_failed(conn, body.username, ip)
            raise_invalid_credentials("Invalid username or password")

        if not _verify(body.password, user_dict["hashed_password"] or ""):
            _record_failed(conn, body.username, ip)
            raise_invalid_credentials("Invalid username or password")

        # Email login must resolve to the canonical username before MFA lookup.
        body.username = user_dict["username"]
        from deps import load_active_identity
        load_active_identity(body.username, conn)

        # Clear failed attempts on success
        cur.execute(
            "INSERT INTO login_attempts (username, failed_count, updated_at) VALUES (%s, 0, now()) "
            "ON CONFLICT (username) DO UPDATE SET failed_count=0, locked_until=NULL, updated_at=now()",
            (body.username,),
        )

        # Check MFA
        cur.execute(
            "SELECT is_enabled, is_verified, totp_secret FROM mfa_config WHERE username = %s",
            (body.username,),
        )
        mfa_row = cur.fetchone()
        mfa_dict = (
            dict(mfa_row) if mfa_row and hasattr(mfa_row, "keys") else
            dict(zip(["is_enabled", "is_verified", "totp_secret"], mfa_row)) if mfa_row else {}
        )

        conn.commit()
        cur.close()

        mfa_configured = bool(mfa_dict.get("is_enabled") and mfa_dict.get("is_verified"))
        mfa_enforced   = bool(cfg.mfa_enforced and user_dict["role"] in MFA_ENFORCED_ROLES)
        mfa_required   = mfa_configured or mfa_enforced
        enrollment_required = mfa_enforced and not mfa_configured

        if mfa_required:
            # Issue short-lived MFA session token (5 min)
            session_tok = _make_token(
                body.username, user_dict["role"], user_dict["tenant_id"],
                expires_minutes=5,
                token_kind="mfa_challenge",
                conn=conn,
            )
            _audit(conn, "MFA_CHALLENGE", body.username, body.username, {"ip": ip}, ip,
                   tenant_id=user_dict.get("tenant_id"))
            return TokenResponse(
                access_token="",
                username=body.username,
                role=user_dict["role"],
                tenant_id=user_dict.get("tenant_id"),
                mfa_required=True,
                mfa_session_token=session_tok,
                password_change_required=bool(user_dict.get("must_change_password")),
                mfa_enrollment_required=enrollment_required,
            )

        # No MFA — issue full token
        token = _make_token(body.username, user_dict["role"], user_dict["tenant_id"], conn=conn)
        _update_last_login(conn, body.username)
        _audit(conn, "LOGIN_SUCCESS", body.username, body.username, {"ip": ip, "mfa": False}, ip,
               tenant_id=user_dict.get("tenant_id"))
        conn.commit()

        return TokenResponse(
            access_token=token,
            username=body.username,
            role=user_dict["role"],
            full_name=user_dict.get("full_name"),
            tenant_id=user_dict.get("tenant_id"),
            tenant_name=user_dict.get("tenant_name"),
            password_change_required=bool(user_dict.get("must_change_password")),
        )
    except psycopg2.Error as db_exc:
        logger.error("Database error during login", exc_info=db_exc)
        raise HTTPException(status_code=503, detail="Database temporarily unavailable")
    finally:
        # Ensure connection is always released back to pool
        try:
            release_conn(conn)
        except Exception as release_exc:
            logger.warning("Failed to release connection in login endpoint", exc_info=release_exc)


def _record_failed(conn, username: str, ip: str | None):
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO login_attempts (username, failed_count, last_failed_at, updated_at)
            VALUES (%s, 1, now(), now())
            ON CONFLICT (username) DO UPDATE SET
              failed_count = login_attempts.failed_count + 1,
              last_failed_at = now(),
              updated_at = now(),
              locked_until = CASE
                WHEN login_attempts.failed_count + 1 >= 5
                THEN now() + interval '15 minutes'
                ELSE NULL
              END
            """,
            (username,),
        )
        conn.commit()
        cur.close()
    except Exception:
        pass


def _update_last_login(conn, username: str):
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE uw_user SET last_login_at = now() WHERE username = %s",
            (username,),
        )
        cur.close()
    except Exception:
        pass


# ── MFA Verify ────────────────────────────────────────────────────

@router.post("/verify-mfa", response_model=TokenResponse)
async def verify_mfa(body: MFAVerifyRequest, request: Request):
    ip = request.client.host if request.client else None

    # Decode the short-lived session token
    from deps import authenticate_token
    try:
        token_data = authenticate_token(body.session_token or "", allow_mfa_challenge=True)
    except HTTPException:
        raise_mfa_invalid("MFA session expired or invalid")

    if token_data.username != body.username or token_data.token_kind != "mfa_challenge":
        raise_mfa_invalid("Invalid MFA challenge")

    # Session token in body, not Authorization header — middleware won't find it.
    from database import get_conn, release_conn
    conn = get_conn(use_request_conn=False)
    try:
        # Ensure clean transaction state
        conn.rollback()
        cur = conn.cursor()
        cur.execute(
            "SELECT totp_secret FROM mfa_config WHERE username = %s AND is_enabled = true AND is_verified = true",
            (body.username,),
        )
        row = cur.fetchone()
        if not row:
            raise_mfa_invalid("MFA not configured for this user")

        secret = row[0] if isinstance(row, tuple) else row.get("totp_secret")
        totp = pyotp.TOTP(secret)
        if not totp.verify(body.totp_code.strip(), valid_window=1):
            raise_mfa_invalid("Invalid or expired code")

        # Fetch role + tenant for full token
        cur.execute(
            "SELECT role, tenant_id::text FROM uw_user WHERE username = %s",
            (body.username,),
        )
        u = cur.fetchone()
        role = (u[0] if isinstance(u, tuple) else u.get("role")) if u else "viewer"
        tenant_id = (u[1] if isinstance(u, tuple) else u.get("tenant_id")) if u else None

        # Update last_used_at
        cur.execute(
            "UPDATE mfa_config SET last_used_at = now() WHERE username = %s",
            (body.username,),
        )
        conn.commit()
        cur.close()

        token = _make_token(body.username, role, tenant_id, conn=conn)
        _update_last_login(conn, body.username)
        _audit(conn, "MFA_SUCCESS", body.username, body.username, {"ip": ip}, ip,
               tenant_id=tenant_id)
        conn.commit()

        return TokenResponse(access_token=token, username=body.username, role=role, tenant_id=tenant_id)
    except psycopg2.Error as db_exc:
        logger.error("Database error during MFA verify", exc_info=db_exc)
        raise HTTPException(status_code=503, detail="Database temporarily unavailable")
    finally:
        # Ensure connection is always released back to pool
        try:
            release_conn(conn)
        except Exception as release_exc:
            logger.warning("Failed to release connection in MFA verify endpoint", exc_info=release_exc)


# ── MFA Enrollment ────────────────────────────────────────────────────────────
# setup  → generate a TOTP secret (pending enrolment, is_enabled=false)
# verify → confirm a code, flip is_enabled=true, issue full token
# disable → flip is_enabled=false (ops/user can turn off; lets them re-enroll)

def _resolve_auth_identity(
    body_session_token: str | None,
    request: Request,
    *,
    allow_mfa_challenge: bool = False,
) -> TokenData:
    """Resolve a completed access token, or a short-lived MFA challenge only
    for enrollment endpoints that explicitly opt in."""
    from deps import authenticate_token
    if body_session_token:
        return authenticate_token(body_session_token, allow_mfa_challenge=allow_mfa_challenge)
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer "):
        return authenticate_token(auth[7:], allow_mfa_challenge=allow_mfa_challenge)
    raise HTTPException(status_code=401, detail="Authentication required")


@router.post("/mfa/setup")
async def mfa_setup(body: MFASetupRequest, request: Request):
    token_data = _resolve_auth_identity(body.session_token, request, allow_mfa_challenge=True)
    if token_data.username != body.username:
        raise HTTPException(status_code=401, detail="Username mismatch")

    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret, issuer=cfg.platform_name)
    otpauth_uri = totp.provisioning_uri(name=body.username, issuer_name=cfg.platform_name)

    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO mfa_config (username, totp_secret, is_enabled, is_verified)
            VALUES (%s, %s, false, false)
            ON CONFLICT (username)
            DO UPDATE SET totp_secret = EXCLUDED.totp_secret,
                          is_enabled = false, is_verified = false, last_used_at = NULL
            WHERE NOT mfa_config.is_enabled AND NOT mfa_config.is_verified
            RETURNING username
            """,
            (body.username, secret),
        )
        if not cur.fetchone():
            raise HTTPException(409, "MFA is already enrolled; disable it using a completed session first")
        conn.commit()
        _audit(conn, "MFA_SETUP_INITIATED", body.username, body.username, {"ip": request.client.host},
               tenant_id=token_data.tenant_id)
        cur.close()
        return {"secret": secret, "otpauth_uri": otpauth_uri}
    finally:
        release(conn)


@router.post("/mfa/verify-setup")
async def mfa_verify_setup(body: MFAVerifySetupRequest, request: Request):
    token_data = _resolve_auth_identity(body.session_token, request, allow_mfa_challenge=True)
    if token_data.username != body.username:
        raise HTTPException(status_code=401, detail="Username mismatch")

    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT totp_secret FROM mfa_config WHERE username = %s AND is_enabled = false",
            (body.username,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="No pending MFA enrollment (already configured)")

        secret = row[0] if isinstance(row, tuple) else row.get("totp_secret")
        totp = pyotp.TOTP(secret)
        if not totp.verify(body.totp_code.strip(), valid_window=1):
            raise HTTPException(status_code=401, detail="Invalid or expired code")

        # Activate
        cur.execute(
            "UPDATE mfa_config SET is_enabled=true, is_verified=true, enabled_at=now() WHERE username=%s",
            (body.username,),
        )

        # Fetch role + tenant for full token
        cur.execute(
            "SELECT role, tenant_id::text FROM uw_user WHERE username = %s",
            (body.username,),
        )
        u = cur.fetchone()
        role = (u[0] if isinstance(u, tuple) else u.get("role")) if u else "viewer"
        tenant_id = (u[1] if isinstance(u, tuple) else u.get("tenant_id")) if u else None

        cur.execute("UPDATE mfa_config SET last_used_at = now() WHERE username=%s", (body.username,))
        cur.execute("UPDATE uw_user SET version=version+1 WHERE username=%s", (body.username,))
        token = _make_token(body.username, role, tenant_id, conn=conn)
        _update_last_login(conn, body.username)
        _audit(conn, "MFA_ENROLLMENT_COMPLETED", body.username, body.username, {"ip": request.client.host},
               tenant_id=token_data.tenant_id)
        conn.commit()
        cur.close()
        return TokenResponse(access_token=token, username=body.username, role=role, tenant_id=tenant_id)
    finally:
        release(conn)


@router.post("/mfa/disable")
async def mfa_disable(body: MFASetupRequest, request: Request):
    """Turn off MFA for the caller's own account. A completed access token is required."""
    token_data = _resolve_auth_identity(body.session_token, request, allow_mfa_challenge=False)
    if token_data.username != body.username:
        raise HTTPException(status_code=401, detail="Username mismatch")

    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE mfa_config SET is_enabled=false, is_verified=false WHERE username=%s",
            (body.username,),
        )
        cur.execute("UPDATE uw_user SET version=version+1 WHERE username=%s", (body.username,))
        _audit(conn, "MFA_DISABLED", body.username, body.username, {"ip": request.client.host},
               tenant_id=token_data.tenant_id)
        conn.commit()
        cur.close()
        return {"status": "mfa_disabled"}
    finally:
        release(conn)


# ── Users ─────────────────────────────────────────────────────────

@router.get("/users", response_model=list[UserOut])
async def list_users(request: Request, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        if current.role == "super_admin":
            # Super admin sees all users across all tenants
            cur.execute("""
                SELECT u.username, u.email, u.full_name, u.role,
                       u.is_active, u.tenant_id::text,
                       t.tenant_name, t.tenant_code
                FROM uw_user u
                LEFT JOIN tenant t ON t.id = u.tenant_id
                WHERE u.is_deleted = false
                ORDER BY t.tenant_name, u.username
            """)
        else:
            # Admin/others see only their own tenant's users
            cur.execute("""
                SELECT u.username, u.email, u.full_name, u.role,
                       u.is_active, u.tenant_id::text,
                       t.tenant_name, t.tenant_code
                FROM uw_user u
                LEFT JOIN tenant t ON t.id = u.tenant_id
                WHERE u.is_deleted = false
                  AND u.tenant_id = %s::uuid
                ORDER BY u.username
            """, (current.tenant_id,))
        rows = cur.fetchall()
        cur.close()
        result = []
        for r in rows:
            try:
                row_dict = dict(r) if hasattr(r, "keys") else dict(zip(
                    ["username", "email", "full_name", "role", "is_active",
                     "tenant_id", "tenant_name", "tenant_code"], r
                ))
                row_dict["is_active"] = bool(row_dict.get("is_active", False))
                result.append(UserOut(**{k: v for k, v in row_dict.items()
                                         if k in UserOut.model_fields}))
            except Exception as e:
                print(f"DEBUG skipping bad user row {r}: {e}")
        return result
    finally:
        release(conn)

@router.get("/users/{username}", response_model=UserOut)
async def get_user(request: Request, username: str, current: CurrentUser):
    if current.username != username and current.role not in {"admin", "super_admin"}:
        raise HTTPException(403, "Forbidden")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT username, email, full_name, role, is_active, tenant_id::text "
            "FROM uw_user WHERE username = %s AND is_deleted = false",
            (username,),
        )
        row = cur.fetchone()
        cur.close()
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        row_dict = dict(row) if hasattr(row, "keys") else dict(zip(["username", "email", "full_name", "role", "is_active", "tenant_id"], row))
        if current.role != "super_admin" and row_dict.get("tenant_id") != current.tenant_id:
            raise HTTPException(404, "User not found")
        row_dict["is_active"] = bool(row_dict.get("is_active", False))
        return UserOut(**{k: v for k, v in row_dict.items() if k in UserOut.model_fields})
    finally:
        release(conn)


@router.post("/register", response_model=UserOut, status_code=201)
async def register_user(request: Request, body: UserCreate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Only admins can create users")
    _validate_password_strength(body.password)

    # ── Tenant assignment ──────────────────────────────────────────
    if current.role == "super_admin":
        # Super admin must specify which tenant the user belongs to
        tenant_id = body.tenant_id
        if not tenant_id:
            raise HTTPException(status_code=400, detail="tenant_id is required for super_admin user creation")
    else:
        # Admin can only create non-administrative users within their own tenant.
        if body.role in {"admin", "super_admin"}:
            raise HTTPException(status_code=403, detail="Tenant administrators cannot create administrator accounts")
        tenant_id = current.tenant_id
        if body.tenant_id and body.tenant_id != tenant_id:
            raise HTTPException(status_code=403, detail="Admins can only create users in their own tenant")

    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        # Check username uniqueness within the tenant
        cur.execute(
            "SELECT 1 FROM uw_user WHERE username = %s AND tenant_id = %s::uuid",
            (body.username, tenant_id)
        )
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Username already exists in this tenant")
        cur.execute(
            """
            INSERT INTO uw_user
              (id, username, email, hashed_password, full_name, role,
               is_active, tenant_id, created_by, updated_by, version, is_deleted)
            VALUES
              (gen_random_uuid(), %s, %s, %s, %s, %s,
               true, %s::uuid, %s, %s, 1, false)
            RETURNING username, email, full_name, role, is_active, tenant_id::text
            """,
            (
                body.username, body.email, _hash(body.password),
                body.full_name, body.role, tenant_id,
                current.username, current.username,
            ),
        )
        row = cur.fetchone()
        conn.commit()
        cur.close()
        row_dict = dict(row) if hasattr(row, "keys") else dict(zip(["username", "email", "full_name", "role", "is_active", "tenant_id"], row))
        row_dict["is_active"] = bool(row_dict.get("is_active", False))
        return UserOut(**{k: v for k, v in row_dict.items() if k in UserOut.model_fields})
    finally:
        release(conn)


@router.patch("/users/{username}", response_model=UserOut)
async def update_user(request: Request, username: str, updates: dict, current: CurrentUser):
    if current.role not in ("admin", "super_admin") and current.username != username:
        raise HTTPException(status_code=403, detail="Forbidden")
    allowed = {"email", "full_name"}
    safe = {k: v for k, v in updates.items() if k in allowed}
    if not safe:
        raise HTTPException(status_code=400, detail="No updatable fields provided")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        if current.username != username:
            _assert_admin_target(cur, current, username)
        sets = ", ".join(f"{k} = %s" for k in safe)
        cur.execute(
            f"UPDATE uw_user SET {sets}, updated_at=now(), updated_by=%s "
            f"WHERE username=%s AND is_deleted=false "
            f"RETURNING username, email, full_name, role, is_active, tenant_id::text",
            (*safe.values(), current.username, username),
        )
        row = cur.fetchone()
        conn.commit()
        cur.close()
        if not row:
            raise HTTPException(status_code=404, detail="User not found")
        row_dict = dict(row) if hasattr(row, "keys") else dict(zip(["username", "email", "full_name", "role", "is_active", "tenant_id"], row))
        row_dict["is_active"] = bool(row_dict.get("is_active", False))
        return UserOut(**{k: v for k, v in row_dict.items() if k in UserOut.model_fields})
    finally:
        release(conn)


@router.post("/users/{username}/deactivate")
async def deactivate_user(request: Request, username: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        _assert_admin_target(cur, current, username)
        cur.execute(
            "UPDATE uw_user SET is_active=false, version=version+1, updated_at=now(), updated_by=%s "
            "WHERE username=%s AND is_deleted=false",
            (current.username, username),
        )
        conn.commit()
        cur.close()
        return {"status": "deactivated", "username": username}
    finally:
        release(conn)


@router.post("/users/{username}/activate")
async def activate_user(request: Request, username: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        _assert_admin_target(cur, current, username)
        cur.execute(
            "UPDATE uw_user SET is_active=true, updated_at=now(), updated_by=%s "
            "WHERE username=%s AND is_deleted=false",
            (current.username, username),
        )
        conn.commit()
        cur.close()
        return {"status": "activated", "username": username}
    finally:
        release(conn)


@router.post("/users/{username}/unlock")
async def unlock_user(request: Request, username: str, current: CurrentUser):
    """Manually unlock a user account (clear failed login attempts and lockout).
    Admin/super_admin only.
    """
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        _assert_admin_target(cur, current, username)
        # Clear login_attempts lockout
        cur.execute(
            "UPDATE login_attempts SET failed_count=0, locked_until=NULL, updated_at=now() "
            "WHERE username=%s",
            (username,),
        )
        _audit(conn, "USER_UNLOCKED", current.username, username, {"unlocked_by": current.username},
               tenant_id=current.tenant_id)
        conn.commit()
        cur.close()
        return {"status": "unlocked", "username": username}
    finally:
        release(conn)


@router.post("/users/{username}/change-role")
async def change_role(request: Request, username: str, body: dict, current: CurrentUser):
    new_role = body.get("role")
    if new_role not in {"super_admin", "admin", "senior_underwriter", "underwriter", "api_client", "readonly", "viewer", "agent", "broker"}:
        raise HTTPException(status_code=400, detail="Invalid role")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        _assert_admin_target(cur, current, username, new_role)
        cur.execute(
            "UPDATE uw_user SET role=%s, version=version+1, updated_at=now(), updated_by=%s "
            "WHERE username=%s AND is_deleted=false",
            (new_role, current.username, username),
        )
        conn.commit()
        cur.close()
        return {"status": "role_changed", "username": username, "role": new_role}
    finally:
        release(conn)


@router.post("/users/{username}/reset-password")
async def reset_password(request: Request, username: str, body: PasswordReset, current: CurrentUser):
    _validate_password_strength(body.new_password)
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        _assert_admin_target(cur, current, username)
        cur.execute(
            "UPDATE uw_user SET hashed_password=%s, must_change_password=false, "
            "version=version+1, updated_at=now(), updated_by=%s "
            "WHERE username=%s AND is_deleted=false",
            (_hash(body.new_password), current.username, username),
        )
        conn.commit()
        _audit(conn, "PASSWORD_RESET", current.username, username, {"reset_by": current.username},
               tenant_id=current.tenant_id)
        conn.commit()
        cur.close()
        return {"status": "password_reset", "username": username}
    finally:
        release(conn)


# ── Forgot / Reset Password ───────────────────────────────────────────────────

@router.post("/forgot-password")
async def forgot_password(body: dict, request: Request):
    """
    Step 1: User submits username or email.
    Generates a secure reset token (valid 30 min), stores it, sends email.
    Always returns 200 to avoid user enumeration.
    """
    import smtplib, ssl
    from email.mime.multipart import MIMEMultipart
    from email.mime.text import MIMEText

    identifier = (body.get("identifier") or "").strip()
    if not identifier:
        return {"message": "If that account exists, a reset link has been sent."}

    # Public endpoint — no auth header
    from database import get_conn, release_conn
    conn = get_conn(use_request_conn=False)
    try:
        # Ensure clean transaction state
        conn.rollback()
        cur = conn.cursor()

        # Look up by username or email
        cur.execute(
            """
            SELECT username, email, full_name, is_active, tenant_id::text
            FROM uw_user
            WHERE (username = %s OR email = %s)
              AND is_deleted = false
            LIMIT 1
            """,
            (identifier, identifier),
        )
        row = cur.fetchone()
        if not row:
            return {"message": "If that account exists, a reset link has been sent."}

        user = dict(row) if hasattr(row, "keys") else dict(
            zip(["username", "email", "full_name", "is_active", "tenant_id"], row)
        )

        if not user.get("is_active"):
            return {"message": "If that account exists, a reset link has been sent."}

        email_addr = user.get("email")
        if not email_addr:
            return {"message": "No email address on file for this account. Contact your administrator."}

        # Check if user has MFA enabled
        cur.execute(
            "SELECT is_enabled, is_verified FROM mfa_config WHERE username = %s",
            (user["username"],),
        )
        mfa_row = cur.fetchone()
        mfa_dict = dict(mfa_row) if mfa_row and hasattr(mfa_row, "keys") else (
            dict(zip(["is_enabled", "is_verified"], mfa_row)) if mfa_row else {}
        )
        mfa_required = bool(mfa_dict.get("is_enabled") and mfa_dict.get("is_verified"))

        # Generate secure token
        token = secrets.token_urlsafe(48)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)

        # Store token — create table if needed
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                token       TEXT PRIMARY KEY,
                username    TEXT NOT NULL,
                mfa_verified BOOLEAN DEFAULT FALSE,
                expires_at  TIMESTAMPTZ NOT NULL,
                used_at     TIMESTAMPTZ,
                created_at  TIMESTAMPTZ DEFAULT now()
            )
            """
        )
        # Invalidate any existing tokens for this user
        cur.execute(
            "DELETE FROM password_reset_tokens WHERE username = %s",
            (user["username"],),
        )
        cur.execute(
            """
            INSERT INTO password_reset_tokens (token, username, mfa_verified, expires_at)
            VALUES (%s, %s, %s, %s)
            """,
            (token, user["username"], not mfa_required, expires_at),
        )
        conn.commit()
        cur.close()

        # Build reset URL
        base_url = os.environ.get("FRONTEND_URL", "https://riskuw.online")
        reset_url = f"{base_url}/reset-password?token={token}"
        if mfa_required:
            reset_url += "&mfa=required"

        # Send email
        smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
        smtp_port = int(os.environ.get("SMTP_PORT", 587))
        smtp_user = os.environ.get("SMTP_USER", "")
        smtp_pass = os.environ.get("SMTP_PASSWORD", "")
        smtp_from = os.environ.get("SMTP_FROM", smtp_user)
        full_name  = user.get("full_name") or user["username"]

        html_body = f"""
        <div style="font-family:Arial,sans-serif;max-width:520px;margin:0 auto;background:#0a1628;color:#e2e8f0;border-radius:12px;overflow:hidden;">
          <div style="background:linear-gradient(135deg,#0a1e44,#061828);padding:32px 40px;border-bottom:1px solid rgba(0,212,170,0.2);">
            <div style="font-size:20px;font-weight:700;color:#fff;">🛡️ RiskUW</div>
            <div style="font-size:11px;color:#00d4aa;letter-spacing:0.1em;margin-top:4px;">AUTOMATED UNDERWRITING</div>
          </div>
          <div style="padding:36px 40px;">
            <h2 style="color:#fff;font-size:22px;margin:0 0 12px;">Password Reset Request</h2>
            <p style="color:#94a3b8;line-height:1.7;margin:0 0 24px;">
              Hi {full_name},<br><br>
              We received a request to reset your RiskUW password.
              {"Since your account has <strong style='color:#00d4aa'>MFA enabled</strong>, you will need to verify your authenticator code before setting a new password." if mfa_required else ""}
            </p>
            <a href="{reset_url}" style="display:inline-block;background:#00d4aa;color:#0a1628;font-weight:700;font-size:15px;padding:14px 32px;border-radius:8px;text-decoration:none;">
              Reset My Password →
            </a>
            <p style="color:#64748b;font-size:12px;margin:28px 0 0;line-height:1.7;">
              This link expires in <strong style="color:#94a3b8">30 minutes</strong>.<br>
              If you did not request this, you can safely ignore this email.<br>
              Your password will not change unless you click the link above.
            </p>
          </div>
          <div style="padding:20px 40px;background:rgba(0,0,0,0.2);font-size:11px;color:#475569;">
            © 2025 RiskUW · riskuw.online · Secure · IRDAI-aligned
          </div>
        </div>
        """

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = "RiskUW — Password Reset Request"
            msg["From"]    = smtp_from
            msg["To"]      = email_addr
            msg.attach(MIMEText(html_body, "html"))

            context = ssl.create_default_context()
            with smtplib.SMTP(smtp_host, smtp_port) as server:
                server.ehlo()
                server.starttls(context=context)
                server.login(smtp_user, smtp_pass)
                server.sendmail(smtp_from, email_addr, msg.as_string())
        except Exception as mail_err:
            logger.error(f"Password reset email failed: {mail_err}")

        _audit(conn, "PASSWORD_RESET_REQUESTED", user["username"],
               user["username"], {"ip": request.client.host if request.client else None},
               tenant_id=user.get("tenant_id"))
        conn.commit()

        return {"message": "If that account exists, a reset link has been sent."}
    except psycopg2.Error as db_exc:
        logger.error("Database error during forgot password", exc_info=db_exc)
        raise HTTPException(status_code=503, detail="Database temporarily unavailable")
    finally:
        # Ensure connection is always released back to pool
        try:
            release_conn(conn)
        except Exception as release_exc:
            logger.warning("Failed to release connection in forgot password endpoint", exc_info=release_exc)


@router.post("/verify-reset-mfa")
async def verify_reset_mfa(request: Request, body: dict):
    """
    Step 2 (MFA users only): Verify TOTP before allowing password reset.
    Marks the token as mfa_verified=true.
    """
    token     = (body.get("token") or "").strip()
    totp_code = (body.get("totp_code") or "").strip()

    if not token or not totp_code:
        raise HTTPException(status_code=400, detail="token and totp_code are required")

    # Public endpoint — token in body, not auth header
    from database import get_conn, release_conn
    conn = get_conn(use_request_conn=False)
    try:
        # Ensure clean transaction state
        conn.rollback()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT username, mfa_verified, expires_at, used_at
            FROM password_reset_tokens
            WHERE token = %s
            """,
            (token,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Invalid or expired reset link")

        t = dict(row) if hasattr(row, "keys") else dict(
            zip(["username", "mfa_verified", "expires_at", "used_at"], row)
        )
        if t.get("used_at"):
            raise HTTPException(status_code=400, detail="Reset link already used")
        if t["expires_at"] < datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="Reset link has expired")

        # Verify TOTP
        cur.execute(
            "SELECT totp_secret FROM mfa_config WHERE username = %s AND is_enabled = true",
            (t["username"],),
        )
        mfa_row = cur.fetchone()
        if not mfa_row:
            raise HTTPException(status_code=400, detail="MFA not configured")

        secret = mfa_row[0] if isinstance(mfa_row, tuple) else mfa_row.get("totp_secret")
        totp   = pyotp.TOTP(secret)
        if not totp.verify(totp_code, valid_window=1):
            raise HTTPException(status_code=400, detail="Invalid authenticator code")

        cur.execute(
            "UPDATE password_reset_tokens SET mfa_verified = true WHERE token = %s",
            (token,),
        )
        conn.commit()
        cur.close()
        return {"message": "MFA verified", "username": t["username"]}
    except psycopg2.Error as db_exc:
        logger.error("Database error during verify reset MFA", exc_info=db_exc)
        raise HTTPException(status_code=503, detail="Database temporarily unavailable")
    finally:
        # Ensure connection is always released back to pool
        try:
            release_conn(conn)
        except Exception as release_exc:
            logger.warning("Failed to release connection in verify reset MFA endpoint", exc_info=release_exc)


@router.post("/reset-password-confirm")
async def reset_password_confirm(request: Request, body: dict):
    """
    Final step: Set new password using the reset token.
    Token must be mfa_verified=true (auto-true for non-MFA users).
    """
    token        = (body.get("token") or "").strip()
    new_password = (body.get("new_password") or "").strip()

    if not token or not new_password:
        raise HTTPException(status_code=400, detail="token and new_password are required")
    _validate_password_strength(new_password)

    # Public endpoint — token in body, not auth header
    from database import get_conn, release_conn
    conn = get_conn(use_request_conn=False)
    try:
        # Ensure clean transaction state
        conn.rollback()
        cur = conn.cursor()
        cur.execute(
            """
            SELECT username, mfa_verified, expires_at, used_at
            FROM password_reset_tokens
            WHERE token = %s
            """,
            (token,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=400, detail="Invalid or expired reset link")

        t = dict(row) if hasattr(row, "keys") else dict(
            zip(["username", "mfa_verified", "expires_at", "used_at"], row)
        )
        if t.get("used_at"):
            raise HTTPException(status_code=400, detail="Reset link already used")
        if t["expires_at"] < datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="Reset link has expired")
        if not t.get("mfa_verified"):
            raise HTTPException(status_code=403, detail="MFA verification required before resetting password")

        # Update password and mark token used
        cur.execute(
            "UPDATE uw_user SET hashed_password=%s, must_change_password=false, "
            "version=version+1, updated_at=now(), updated_by='self_reset' "
            "WHERE username=%s AND is_deleted=false",
            (_hash(new_password), t["username"]),
        )
        cur.execute(
            "UPDATE password_reset_tokens SET used_at=now() WHERE token=%s",
            (token,),
        )
        # Clear any login lockouts
        cur.execute(
            "UPDATE login_attempts SET failed_count=0, locked_until=NULL WHERE username=%s",
            (t["username"],),
        )
        conn.commit()
        cur.execute("SELECT tenant_id::text FROM uw_user WHERE username = %s", (t["username"],))
        _tenant_row = cur.fetchone()
        reset_tenant = (_tenant_row[0] if isinstance(_tenant_row, tuple) else _tenant_row.get("tenant_id")) if _tenant_row else None
        _audit(conn, "PASSWORD_RESET_COMPLETED", t["username"], t["username"],
               {"method": "self_reset"}, tenant_id=reset_tenant)
        conn.commit()
        cur.close()
        return {"message": "Password reset successfully. You can now log in."}
    except psycopg2.Error as db_exc:
        logger.error("Database error during reset password confirm", exc_info=db_exc)
        raise HTTPException(status_code=503, detail="Database temporarily unavailable")
    finally:
        # Ensure connection is always released back to pool
        try:
            release_conn(conn)
        except Exception as release_exc:
            logger.warning("Failed to release connection in reset password confirm endpoint", exc_info=release_exc)


# ── MFA Setup ─────────────────────────────────────────────────────────────────

@router.get("/mfa/setup/{username}")
def get_mfa_setup(request: Request, username: str, current: CurrentUser):
    """Start self-service TOTP enrollment without exposing an enrolled secret."""
    if current.username != username:
        raise HTTPException(status_code=403, detail="MFA setup is only available for your own account")
    import pyotp, base64, io
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT totp_secret, is_enabled, is_verified FROM mfa_config WHERE username=%s",
            (username,),
        )
        row = cur.fetchone()
        row_dict = dict(row) if row and hasattr(row, "keys") else (
            dict(zip(["totp_secret","is_enabled","is_verified"], row)) if row else {}
        )

        if row_dict.get("is_enabled") or row_dict.get("is_verified"):
            raise HTTPException(status_code=409, detail="MFA is already enrolled; the existing secret cannot be retrieved")

        # Generate a pending secret for self-enrollment.
        if not row_dict.get("totp_secret"):
            secret = pyotp.random_base32()
            cur.execute(
                """
                INSERT INTO mfa_config (username, totp_secret, is_enabled, is_verified, created_at)
                VALUES (%s, %s, false, false, now())
                ON CONFLICT (username) DO UPDATE SET totp_secret=%s
                """,
                (username, secret, secret),
            )
            conn.commit()
        else:
            secret = row_dict["totp_secret"]

        cur.close()

        # Build provisioning URI
        platform = os.environ.get("PLATFORM_NAME", "RiskUW")
        totp = pyotp.TOTP(secret)
        uri = totp.provisioning_uri(name=username, issuer_name=platform)

        # Generate QR code as base64 PNG
        qr_b64 = ""
        try:
            import qrcode
            qr = qrcode.QRCode(box_size=6, border=2)
            qr.add_data(uri)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            qr_b64 = base64.b64encode(buf.getvalue()).decode()
        except Exception as e:
            print(f"QR FAILED: {type(e).__name__}: {e}")
        print("DEBUG returning qr_base64 length:", len(qr_b64))

        return {
            "username":    username,
            "secret":      secret,
            "uri":         uri,
            "qr_base64":   qr_b64,
            "is_enabled":  row_dict.get("is_enabled", False),
            "is_verified": row_dict.get("is_verified", False),
        }
    finally:
        release(conn)

@router.post("/mfa/enable/{username}")
def enable_mfa(request: Request, username: str, body: dict, current: CurrentUser):
    """Verify a caller's own pending TOTP enrollment."""
    if current.username != username:
        raise HTTPException(status_code=403, detail="MFA setup is only available for your own account")
    import pyotp
    totp_code = body.get("totp_code", "").strip()
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute("SELECT totp_secret FROM mfa_config WHERE username=%s", (username,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(400, "MFA not set up for this user")
        secret = row[0] if isinstance(row, tuple) else row.get("totp_secret")
        totp = pyotp.TOTP(secret)
        if not totp.verify(totp_code, valid_window=1):
            raise HTTPException(400, "Invalid code — try again")
        cur.execute(
            "UPDATE mfa_config SET is_enabled=true, is_verified=true, enabled_at=now() WHERE username=%s",
            (username,),
        )
        # Revoke pre-enrollment sessions atomically with enabling MFA.
        cur.execute("UPDATE uw_user SET version=version+1 WHERE username=%s", (username,))
        conn.commit()
        cur.close()
        return {"status": "enabled", "username": username}
    finally:
        release(conn)


@router.post("/mfa/disable/{username}")
def disable_mfa(request: Request, username: str, current: CurrentUser):
    if current.username != username:
        raise HTTPException(403, "MFA changes are only available for your own account")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE mfa_config SET is_enabled=false, is_verified=false WHERE username=%s",
            (username,),
        )
        cur.execute("UPDATE uw_user SET version=version+1 WHERE username=%s", (username,))
        conn.commit()
        cur.close()
        return {"status": "disabled", "username": username}
    finally:
        release(conn)
