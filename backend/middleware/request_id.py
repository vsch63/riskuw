"""
request_id.py — FastAPI middleware for request correlation IDs

Extracts or generates X-Request-ID header and binds it to structlog contextvars.
Also extracts tenant_id from JWT claims for multi-tenant correlation.
"""
import uuid
from typing import Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from services.logging import (
    get_request_id,
    set_request_id,
    clear_context,
    get_tenant_id,
    set_tenant_id,
    get_user_id,
    set_user_id,
    request_id_var,
    tenant_id_var,
    user_id_var,
)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """
    Middleware that:
    1. Reads X-Request-ID from incoming headers (or generates new UUID)
    2. Sets request_id in contextvars for the request duration
    3. Attempts to extract tenant_id and user_id from JWT auth
    4. Adds X-Request-ID to response headers for client-side correlation
    5. Clears contextvars after request completes using proper token reset
    """

    def __init__(
        self,
        app: ASGIApp,
        header_name: str = "X-Request-ID",
        generate_if_missing: bool = True,
    ):
        super().__init__(app)
        self.header_name = header_name
        self.generate_if_missing = generate_if_missing

    async def dispatch(self, request: Request, call_next):
        # 1. Get or generate request ID
        request_id = request.headers.get(self.header_name)
        if not request_id and self.generate_if_missing:
            request_id = str(uuid.uuid4())

        # 2. Bind to contextvars using tokens for proper reset
        token_req = request_id_var.set(request_id) if request_id else None

        # 3. Try to extract tenant/user from JWT (if auth middleware ran first)
        # The auth dependency sets request.state.user / request.state.tenant
        tenant_id = getattr(request.state, "tenant_id", None)
        user_id = getattr(request.state, "user_id", None)

        token_tenant = tenant_id_var.set(tenant_id) if tenant_id else None
        token_user = user_id_var.set(user_id) if user_id else None

        try:
            # 4. Process request
            response = await call_next(request)

            # 5. Echo request ID back to client
            if request_id:
                response.headers[self.header_name] = request_id

            return response

        finally:
            # 6. Always clear contextvars using proper token reset
            # This ensures nested context managers (LogContext) work correctly
            if token_req is not None:
                request_id_var.reset(token_req)
            else:
                request_id_var.set(None)

            if token_tenant is not None:
                tenant_id_var.reset(token_tenant)
            else:
                tenant_id_var.set(None)

            if token_user is not None:
                user_id_var.reset(token_user)
            else:
                user_id_var.set(None)


def get_request_id_header(request: Request, header_name: str = "X-Request-ID") -> str:
    """
    Dependency to get the request ID for use in route handlers.
    Returns existing header value or generates a new one.
    """
    rid = request.headers.get(header_name)
    if not rid:
        rid = str(uuid.uuid4())
    return rid