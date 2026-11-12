"""
backend/middleware/tenant_context.py
──────────────────────────────────────
FastAPI middleware that sets PostgreSQL session variables for RLS tenant isolation.

Extracts tenant_id and roles from validated JWT token (set by auth dependency)
and sets app.current_tenant_id and app.current_user_roles session variables
on the database connection for the request lifetime.

Must run AFTER authentication middleware so JWT is already validated.
"""
import json
import logging

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from deps import TokenData, decode_token
from database import get_conn, release_conn

logger = logging.getLogger("uw_platform")


class TenantContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware that:
    1. Extracts JWT token from Authorization header
    2. Decodes token to get tenant_id and role
    3. Sets PostgreSQL session variables:
       - app.current_tenant_id = '<uuid>'
       - app.current_user_roles = '["role1", "role2"]'
    4. Handles public endpoints (no JWT) - doesn't set variables, lets RLS block
    """

    def __init__(self, app: ASGIApp):
        super().__init__(app)

    async def dispatch(self, request: Request, call_next):
        # Skip tenant context for health checks and docs
        if request.url.path in ("/health", "/docs", "/redoc", "/openapi.json"):
            return await call_next(request)

        # Extract token from Authorization header
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            # No token - don't set session variables, let RLS block tenant-scoped queries
            return await call_next(request)

        token = auth_header[7:]  # Remove "Bearer " prefix

        # Decode and validate token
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

        # Get a database connection and set session variables
        conn = None
        try:
            conn = get_conn()
            with conn.cursor() as cur:
                if tenant_id:
                    # Set tenant_id session variable
                    cur.execute(
                        "SET LOCAL app.current_tenant_id = %s",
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
                        "SET LOCAL app.current_tenant_id = '00000000-0000-0000-0000-000000000000'",
                    )

                # Set roles session variable as JSON array
                roles_json = json.dumps(roles)
                cur.execute(
                    "SET LOCAL app.current_user_roles = %s",
                    (roles_json,),
                )
                logger.debug(
                    "Set user roles context",
                    extra={"roles": roles, "username": username},
                )

            # Process request
            response = await call_next(request)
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
                release_conn(conn)
            return await call_next(request)

        finally:
            if conn:
                release_conn(conn)