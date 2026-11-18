"""
RiskUW API v1 Package

This package contains all v1 API routers.
"""
from fastapi import APIRouter

# Create main v1 router
v1_router = APIRouter(prefix="/api/v1", tags=["v1"])

# Import and include all v1 routers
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
from routers.copilot import router as copilot_router
from routers.copilot_guidelines import router as copilot_guidelines_router

v1_router.include_router(auth_router)
v1_router.include_router(products_router)
v1_router.include_router(uw_router)
v1_router.include_router(queue_router)
v1_router.include_router(tenants_router)
v1_router.include_router(users_router)
v1_router.include_router(compliance_router)
v1_router.include_router(consent_router)
v1_router.include_router(rate_limits_router)
v1_router.include_router(audit_router)
v1_router.include_router(siem_router)
v1_router.include_router(retention_router)
v1_router.include_router(erasure_router)
v1_router.include_router(copilot_router)
v1_router.include_router(copilot_guidelines_router)

__all__ = ["v1_router"]