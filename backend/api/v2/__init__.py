"""
RiskUW API v2 Package

This package contains all v2 API routers with enhanced features.
"""
from fastapi import APIRouter

# Create main v2 router
v2_router = APIRouter(prefix="/api/v2", tags=["v2"])

# Import and include all v2 routers
# v2 includes all v1 endpoints plus new features
from routers.auth import router as auth_router
from routers.products import router as products_router
from routers.underwriting import router as uw_router
from routers.queue import router as queue_router
from routers.tenants import router as tenants_router
from routers.users import router as users_router
from routers.compliance import router as compliance_router
from routers.consent import router as consent_router
from routers.rate_limits import router as rate_limits_router
from routers.audit import router as audit_router
from routers.siem_export import router as siem_router
from routers.retention import router as retention_router
from routers.erasure import router as erasure_router
# from routers.feature_flags import router as feature_flags_router  # temporarily disabled
from routers.api_keys import router as api_keys_router
from routers.copilot import router as copilot_router

v2_router.include_router(auth_router)
v2_router.include_router(products_router)
v2_router.include_router(uw_router)
v2_router.include_router(queue_router)
v2_router.include_router(tenants_router)
v2_router.include_router(users_router)
v2_router.include_router(compliance_router)
v2_router.include_router(consent_router)
v2_router.include_router(rate_limits_router)
v2_router.include_router(audit_router)
v2_router.include_router(siem_router)
v2_router.include_router(retention_router)
v2_router.include_router(erasure_router)
# v2_router.include_router(feature_flags_router)  # temporarily disabled
v2_router.include_router(api_keys_router)
v2_router.include_router(copilot_router)

# v2-only endpoints would be added here
# e.g., enhanced analytics, new webhook formats, etc.

__all__ = ["v2_router"]