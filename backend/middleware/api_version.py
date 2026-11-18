"""
RiskUW API Version Middleware

Handles API version extraction from URL path and headers,
adds deprecation headers, and provides version negotiation.
"""

import re
from typing import Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


class APIVersionMiddleware(BaseHTTPMiddleware):
    """
    Middleware for API version handling.

    Version detection priority:
    1. URL path (/api/v1/, /api/v2/)
    2. Accept header (application/vnd.riskuw.v1+json)
    3. Custom header (X-API-Version)
    4. Default to latest version
    """

    # Supported versions
    SUPPORTED_VERSIONS = ["1", "2"]
    DEFAULT_VERSION = "2"
    DEPRECATED_VERSIONS = {"1": "2026-12-31"}  # Version -> Sunset date

    # Regex for version in URL path
    VERSION_PATH_PATTERN = re.compile(r"^/api/v(\d+)(/.*)?$")

    async def dispatch(self, request: Request, call_next):
        # Extract version from request
        version = self._extract_version(request)
        request.state.api_version = version

        # Check if version is supported
        if version not in self.SUPPORTED_VERSIONS:
            return JSONResponse(
                status_code=400,
                content={
                    "detail": f"Unsupported API version: {version}. Supported versions: {', '.join(self.SUPPORTED_VERSIONS)}"
                }
            )

        # Add version to request path for routing
        request.state.api_version_prefix = f"/api/v{version}"

        # Process request
        response = await call_next(request)

        # Add version headers to response
        self._add_version_headers(response, version, request)

        return response

    def _extract_version(self, request: Request) -> str:
        """Extract API version from request."""
        # 1. Check URL path
        path_version = self._extract_from_path(request.url.path)
        if path_version:
            return path_version

        # 2. Check Accept header (application/vnd.riskuw.v1+json)
        accept_version = self._extract_from_accept_header(request.headers.get("accept", ""))
        if accept_version:
            return accept_version

        # 3. Check custom header
        header_version = request.headers.get("X-API-Version")
        if header_version and header_version in self.SUPPORTED_VERSIONS:
            return header_version

        # 4. Default to latest
        return self.DEFAULT_VERSION

    def _extract_from_path(self, path: str) -> Optional[str]:
        """Extract version from URL path."""
        match = self.VERSION_PATH_PATTERN.match(path)
        if match:
            version = match.group(1)
            if version in self.SUPPORTED_VERSIONS:
                return version
        return None

    def _extract_from_accept_header(self, accept: str) -> Optional[str]:
        """Extract version from Accept header."""
        # Format: application/vnd.riskuw.v1+json
        match = re.search(r"application/vnd\.riskuw\.v(\d+)\+json", accept)
        if match:
            version = match.group(1)
            if version in self.SUPPORTED_VERSIONS:
                return version
        return None

    def _add_version_headers(self, response: Response, version: str, request: Request) -> None:
        """Add version-related headers to response."""
        # Current version
        response.headers["X-API-Version"] = version
        response.headers["X-API-Supported-Versions"] = ", ".join(self.SUPPORTED_VERSIONS)

        # Deprecation headers for deprecated versions
        if version in self.DEPRECATED_VERSIONS:
            sunset_date = self.DEPRECATED_VERSIONS[version]
            response.headers["Deprecation"] = "true"
            response.headers["Sunset"] = sunset_date
            response.headers["Link"] = f'<{request.url.scheme}://{request.url.netloc}/api/v{self.DEFAULT_VERSION}{request.url.path}>; rel="successor-version"'

        # Add warning header for deprecated versions
        if version in self.DEPRECATED_VERSIONS:
            response.headers["Warning"] = f'299 - "API version {version} is deprecated and will be retired on {self.DEPRECATED_VERSIONS[version]}. Please migrate to version {self.DEFAULT_VERSION}."'


def get_api_version(request: Request) -> str:
    """Get the API version from request state."""
    return getattr(request.state, "api_version", "2")


def get_api_version_prefix(request: Request) -> str:
    """Get the API version prefix from request state."""
    return getattr(request.state, "api_version_prefix", "/api/v2")