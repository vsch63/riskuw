"""
backend/middleware/tenant_context.py
──────────────────────────────────────
FastAPI middleware that sets PostgreSQL session variables for RLS tenant isolation.

Extracts tenant_id and roles from validated JWT token (set by auth dependency)
or from API key authentication, and sets app.current_tenant_id and
app.current_user_roles session variables on the database connection for the
request lifetime.

Must run AFTER authentication middleware so JWT is already validated.
"""
import json
import logging

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from api_key_auth import hash_key
from database import get_conn, release_conn, set_request_conn, clear_request_conn
from deps import TokenData, decode_token

logger = logging.getLogger("uw_platform")


class TenantContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware that:
    1. Extracts JWT token from Authorization header OR API key from X-API-Key header
    2. Decodes token/validates API key to get tenant_id and role
    3. Sets PostgreSQL session variables:
       - app.current_tenant_id = '<uuid>'
       - app.current_user_roles = '["role1", "role2"]'
    4. Handles public endpoints (no auth) - doesn't set variables, lets RLS block
    """

    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        # Skip tenant context for health checks and docs
        if request.url.path in ("/health", "/docs", "/redoc", "/openapi.json"):
            return await call_next(request)

        tenant_id = None
        roles = None
        username = None

        # Try API key first (X-API-Key header)
        x_api_key = request.headers.get("X-API-Key")
        if x_api_key:
            key_hash = hash_key(x_api_key)
            # Use a connection with row_security=off to bypass RLS for API key validation
            conn = get_conn()
            try:
                cur = conn.cursor()
                cur.execute("SET LOCAL row_security = off")
                cur.execute("""
                    SELECT k.tenant_id::text, k.environment, k.is_active, k.expires_at,
                           t.status AS tenant_status, t.api_enabled
                    FROM api_keys k JOIN tenant t ON t.id=k.tenant_id
                    WHERE k.key_hash = %s
                """, (key_hash,))
                row = cur.fetchone()
                cur.close()

                if row:
                    d = dict(row) if hasattr(row, "keys") else dict(zip(
                        ["tenant_id", "environment", "is_active", "expires_at", "tenant_status", "api_enabled"], row))
                    from config import cfg
                    from datetime import datetime, timezone
                    if d["is_active"] and (not d.get("expires_at") or d["expires_at"] >= datetime.now(timezone.utc)):
                        if d.get("tenant_status") in {"ACTIVE", "TRIAL"} and d.get("api_enabled"):
                            if d["environment"] == cfg.api_key_environment:
                                tenant_id = d["tenant_id"]
                                roles = ["api_client"]
                                username = f"api_key:{x_api_key[:20]}"
                                logger.debug(
                                    "API key validated",
                                    extra={"tenant_id": tenant_id, "key_prefix": x_api_key[:20]},
                                )
            finally:
                release_conn(conn)

        # Fall back to JWT (Authorization header)
        if tenant_id is None:
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                token = auth_header[7:]  # Remove "Bearer " prefix
                try:
                    token_data = decode_token(token)
                except Exception:
                    # Invalid/expired token - don't set session variables
                    # Auth middleware will handle the 401
                    return await call_next(request)

                # Skip MFA challenge tokens (token_kind != "access")
                if token_data.token_kind != "access":
                    return await call_next(request)

                # Get tenant_id and role from token
                tenant_id = token_data.tenant_id
                role = token_data.role
                username = token_data.username

                # Build roles array - include all relevant roles for sensitive access checks
                # The has_sensitive_access() function checks for these specific roles
                roles = [role]
                # Add common sensitive roles that might be implied
                if role in ("admin", "super_admin"):
                    roles.extend(["medical_reviewer", "underwriter", "claims_supervisor", "compliance_auditor"])

        # If no valid auth found, don't set session variables, let RLS block
        if tenant_id is None:
            return await call_next(request)

        # Get a database connection and set session variables
        conn = None
        token = None
        try:
            conn = get_conn(request)
            # Set this connection as the request-scoped connection so endpoints reuse it
            token = set_request_conn(request, conn)

            with conn.cursor() as cur:
                if tenant_id:
                    # Set tenant_id session variable
                    # Use SET (session-scoped) so variables persist for the connection session.
                    cur.execute(
                        "SET app.current_tenant_id = %s",
                        (tenant_id,),
                    )
                    logger.debug(
                        "Set tenant context",
                        extra={"tenant_id": tenant_id, "username": username},
                    )
                else:
                    # Super admin or users without tenant - set to empty UUID
                    # RLS policies should handle this appropriately
                    cur.execute(
                        "SET app.current_tenant_id = '00000000-0000-0000-0000-000000000000'",
                    )

                # Set roles session variable as JSON array
                roles_json = json.dumps(roles)
                cur.execute(
                    "SET app.current_user_roles = %s",
                    (roles_json,),
                )
                logger.debug(
                    "Set user roles context",
                    extra={"roles": roles, "username": username},
                )

            # Commit to make session variables persist on this connection
            conn.commit()

            # Process request - hold connection for request lifetime
            logger.debug("Calling next middleware/endpoint", extra={"tenant_id": tenant_id})
            response = await call_next(request)
            logger.debug("Returning response", extra={"tenant_id": tenant_id})
            return response

        except Exception as exc:
            logger.error(
                "Failed to set tenant context session variables",
                exc_info=exc,
                extra={"tenant_id": tenant_id, "username": username},
            )
            # Don't fail the request - let it proceed without tenant context
            # (RLS will block if tenant context is required)
            if conn:
                release_conn(conn, request)
            return await call_next(request)

        finally:
            # Clear request-scoped connection
            clear_request_conn(request, token)
            if conn:
                release_conn(conn, request)