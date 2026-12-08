"""
backend/main.py
────────────────
FastAPI application entry point.

Start with:
    uvicorn main:app --host 127.0.0.1 --port 8000 --reload   (dev)
    (production via systemd/riskuw-api.service)
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import cfg
from database import close_pool, health_check, _init_pool
from routers.audit import router as audit_router
from routers.siem_export import router as siem_router
from services.logging import configure_logging, get_logger
from services.telemetry import instrument_app, setup_tracing
from backend.middleware.request_id import RequestIDMiddleware
from backend.middleware.rate_limit import RateLimitMiddleware
from backend.middleware.tenant_context import TenantContextMiddleware
from backend.middleware.api_version import APIVersionMiddleware

# ── Structured logging setup ──────────────────────────────────────────────────
configure_logging(
    log_level=cfg.log_level,
    log_format=cfg.log_format,
    enable_sentry=bool(cfg.sentry_dsn),
    sentry_dsn=cfg.sentry_dsn,
    sentry_environment=cfg.sentry_environment or cfg.environment,
    traces_sample_rate=cfg.sentry_traces_sample_rate,
    profiles_sample_rate=cfg.sentry_profiles_sample_rate,
)
logger = get_logger("uw_platform")


# ── Lifespan (startup / shutdown) ─────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("RiskUW API starting up", extra={"env": cfg.environment})
    cfg.validate_production_config()  # fail fast on misconfigured secrets
    _init_pool()          # pre-warm the connection pool
    setup_tracing()       # OTel trace provider (no-op without OTEL endpoint)
    cfg.log_startup_summary()

    # Start Vault AppRole token rotation (after successful init)
    from vaultmgr.approle_rotation import start_token_rotation, stop_token_rotation
    start_token_rotation()

    try:
        yield
    finally:
        # Stop Vault AppRole token rotation on shutdown
        stop_token_rotation()
        logger.info("RiskUW API shutting down")
        close_pool()


# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="RiskUW Underwriting API",
    description="Automated underwriting engine for Indian insurance carriers.",
    version="1.0.0",
    docs_url="/docs" if not cfg.is_production else None,
    redoc_url="/redoc" if not cfg.is_production else None,
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────────────────
# In production nginx strips the origin header so only localhost matters here.
# Add your actual domain if calling the API directly from the browser.
# Include both HTTP and HTTPS since the site may be accessed via either.
_origins = [
    "http://localhost:5173",     # Vite dev server
    "http://localhost:3000",
    "http://localhost:3002",     # Docker frontend port
    "http://riskuw.online",
    "http://www.riskuw.online",
    "https://riskuw.online",
    "https://www.riskuw.online",
]
if not cfg.is_production:
    _origins.append("*")         # wide open in dev


# ─────────────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Force HTTPS scheme for redirect URLs when behind SSL-terminating proxy
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

class ForceHTTPSRedirectMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Trust X-Forwarded-Proto from nginx (SSL termination at host nginx)
        forwarded_proto = request.headers.get("x-forwarded-proto")
        if forwarded_proto:
            request.scope["scheme"] = forwarded_proto
        response = await call_next(request)
        return response

app.add_middleware(ForceHTTPSRedirectMiddleware)

# ── Request ID / Correlation ID middleware ──────────────────────────────────
# Must come after CORS but before other middleware that might need request_id
app.add_middleware(RequestIDMiddleware)

# ── API Version Middleware (Tier 3) ──────────────────────────────────────
# Extracts version from URL path, Accept header, or X-API-Version header
# Adds deprecation headers (Sunset, Link, Deprecation, Warning)
app.add_middleware(APIVersionMiddleware)

# ── Rate limiting middleware (Tier1) ─────────────────────────────────────
# Per-subject sliding window + per-tenant daily quota
app.add_middleware(RateLimitMiddleware)

# ── Tenant context middleware (Tier1) ────────────────────────────────────
# Extracts tenant_id and roles from JWT, sets PostgreSQL session variables for RLS
app.add_middleware(TenantContextMiddleware)


# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health", tags=["ops"], include_in_schema=False)
def health():
    db_ok = health_check()
    status = "ok" if db_ok else "degraded"
    return JSONResponse(
        content={"status": status, "db": "ok" if db_ok else "error"},
        status_code=200 if db_ok else 503,
    )


# ── Routers ───────────────────────────────────────────────────────────────────
# Versioned API routers (Tier 3)
from api.v1 import v1_router
from api.v2 import v2_router

# Legacy routers for backwards compatibility (mounted at /api)
from routers.auth          import router as auth_router
from routers.sso           import router as sso_router                    # ← SSO (OIDC + LDAP)
from routers.products      import router as products_router
from routers.underwriting  import router as uw_router
from routers.queue         import router as queue_router
from routers.batch         import router as batch_router
from routers.tenants       import router as tenants_router
from routers.tenant_branding import router as tenant_branding_router
from routers.tenant_users  import router as tenant_users_router
from routers.tenant_api_keys import router as tenant_api_keys_router
from routers.tenant_audit  import router as tenant_audit_router
from routers.product_versions import router as product_versions_router
from routers.users         import router as users_router
from routers.aps           import router as aps_router
from routers.system        import router as system_router
from routers.uw_scales        import router as uw_scales_router        # ← NEW
from routers.rules            import router as rules_router              # ← NEW
from routers.premium_formula  import router as premium_formula_router
from routers.gst_modal        import router as gst_modal_router
from routers.members          import router as members_router
from routers.user_labels      import router as user_labels_router        # ← NEW
from routers.ocr_extract      import router as ocr_router                   # ← OCR
from routers.analytics        import router as analytics_router             # ← ANALYTICS
from routers.icd10            import router as icd10_router                 # ← ICD10
from routers.agent_portal     import router as agent_router                 # ← AGENT
from routers.policy_admin     import router as policy_router                # ← POLICY
from routers.outbox           import router as outbox_router                # ← OUTBOX ADMIN
from routers.formula          import router as formula_router               # ← FORMULA ENGINE (system-level)
from routers.sar_config       import router as sar_config_router            # ← SAR CONFIG
from routers.medical_standards import router as medical_standards_router    # ← MEDICAL STANDARDS (Phase 2)
from routers.bundles          import router as bundles_router               # ← RULE BUNDLES
from routers.compliance       import router as compliance_router            # ← DPDP/IRDAI COMPLIANCE
from routers.medical_documents import router as medical_documents_router    # ← MEDICAL DOCUMENT INTELLIGENCE
from routers.claims_transparency import router as claims_transparency_router  # ← CLAIMS TRANSPARENCY
from routers.retention        import router as retention_router             # ← RETENTION ENGINE (Task 6)
from routers.erasure          import router as erasure_router               # ← ERASURE ENGINE (Task 7)
from routers.consent          import router as consent_router               # ← CONSENT MANAGEMENT (Task 8)
from routers.rate_limits      import router as rate_limits_router           # ← RATE LIMITS (Tier1)
from routers.workbench        import router as workbench_router             # ← WORKBENCH
from routers.notifications    import router as notifications_router          # ← NOTIFICATIONS
# from routers.feature_flags    import router as feature_flags_router         # ← FEATURE FLAGS (Tier 3) - temporarily disabled
from routers.copilot          import router as copilot_router               # ← COPILOT

# Mount versioned API routers
app.include_router(v1_router)  # /api/v1/*
app.include_router(v2_router)  # /api/v2/*

# Legacy support: mount at /api (defaults to v2 behavior)
legacy_router = APIRouter(prefix="/api", tags=["legacy"])
legacy_router.include_router(auth_router)
legacy_router.include_router(sso_router)
legacy_router.include_router(products_router)
legacy_router.include_router(uw_router)
legacy_router.include_router(queue_router)
legacy_router.include_router(batch_router, prefix="/batch", tags=["Batch"])
legacy_router.include_router(tenants_router)
legacy_router.include_router(tenant_branding_router)
legacy_router.include_router(tenant_users_router)
legacy_router.include_router(tenant_api_keys_router)
legacy_router.include_router(tenant_audit_router)
legacy_router.include_router(product_versions_router)
legacy_router.include_router(users_router)
legacy_router.include_router(aps_router)
legacy_router.include_router(system_router)
legacy_router.include_router(audit_router)
legacy_router.include_router(siem_router)
legacy_router.include_router(uw_scales_router,       prefix="/uw-scales",       tags=["UW Scales"])
legacy_router.include_router(policy_router)
legacy_router.include_router(rules_router)
legacy_router.include_router(premium_formula_router)
legacy_router.include_router(gst_modal_router)
legacy_router.include_router(members_router)
legacy_router.include_router(user_labels_router)
legacy_router.include_router(formula_router)
legacy_router.include_router(sar_config_router)
legacy_router.include_router(medical_standards_router)
legacy_router.include_router(bundles_router)
legacy_router.include_router(compliance_router)
legacy_router.include_router(medical_documents_router)
legacy_router.include_router(claims_transparency_router)
legacy_router.include_router(retention_router)
legacy_router.include_router(erasure_router)
legacy_router.include_router(consent_router)
legacy_router.include_router(rate_limits_router)
legacy_router.include_router(copilot_router)
legacy_router.include_router(analytics_router)
legacy_router.include_router(notifications_router)
legacy_router.include_router(workbench_router)  # already has prefix="/workbench"
# legacy_router.include_router(feature_flags_router)  # temporarily disabled

app.include_router(legacy_router)

# Test-only: mount legacy routes at root level for backwards compatibility with tests
if os.environ.get("ENVIRONMENT") == "test":
    test_legacy_router = APIRouter(tags=["test-legacy"])
    test_legacy_router.include_router(auth_router)
    test_legacy_router.include_router(sso_router)
    test_legacy_router.include_router(products_router)
    test_legacy_router.include_router(uw_router)
    test_legacy_router.include_router(queue_router)
    test_legacy_router.include_router(batch_router, prefix="/batch", tags=["Batch"])
    test_legacy_router.include_router(tenants_router)
    test_legacy_router.include_router(tenant_branding_router)
    test_legacy_router.include_router(tenant_users_router)
    test_legacy_router.include_router(tenant_api_keys_router)
    test_legacy_router.include_router(tenant_audit_router)
    test_legacy_router.include_router(product_versions_router)
    test_legacy_router.include_router(users_router)
    test_legacy_router.include_router(aps_router)
    test_legacy_router.include_router(system_router)
    test_legacy_router.include_router(audit_router)
    test_legacy_router.include_router(siem_router)
    test_legacy_router.include_router(uw_scales_router,       prefix="/uw-scales",       tags=["UW Scales"])
    test_legacy_router.include_router(rules_router)
    test_legacy_router.include_router(premium_formula_router)
    test_legacy_router.include_router(gst_modal_router)
    test_legacy_router.include_router(members_router)
    test_legacy_router.include_router(user_labels_router)
    test_legacy_router.include_router(formula_router)
    test_legacy_router.include_router(sar_config_router)
    test_legacy_router.include_router(medical_standards_router)
    test_legacy_router.include_router(bundles_router)
    test_legacy_router.include_router(compliance_router)
    test_legacy_router.include_router(medical_documents_router)
    test_legacy_router.include_router(claims_transparency_router)
    test_legacy_router.include_router(retention_router)
    test_legacy_router.include_router(erasure_router)
    test_legacy_router.include_router(consent_router)
    test_legacy_router.include_router(rate_limits_router)
    test_legacy_router.include_router(copilot_router)
    test_legacy_router.include_router(notifications_router)
    test_legacy_router.include_router(workbench_router)
    test_legacy_router.include_router(outbox_router)
    app.include_router(test_legacy_router)

# Optional: reinsurance router (stub until V002 trigger is live)
try:
    from routers.reinsurance import router as ri_router
    app.include_router(ri_router)
except ImportError:
    logger.warning("routers/reinsurance.py not found — RI endpoints disabled")

# Additional routers that don't fit in versioned API
try:
    from routers.integrations import router as integrations_router
    app.include_router(integrations_router)
except ImportError:
    logger.warning("routers/integrations.py not found — Integration endpoints disabled")

try:
    from routers.api_keys import router as api_keys_router
    app.include_router(api_keys_router)
except ImportError:
    logger.warning("routers/api_keys.py not found — API key management disabled")

# Optional: reinsurance router (stub until V002 trigger is live)
try:
    from routers.reinsurance import router as ri_router
    app.include_router(ri_router)
except ImportError:
    logger.warning("routers/reinsurance.py not found — RI endpoints disabled")

app.include_router(ocr_router)
app.include_router(icd10_router)
app.include_router(agent_router)
app.include_router(outbox_router)

try:
    from routers.api_keys import router as api_keys_router
    app.include_router(api_keys_router)
except ImportError:
    logger.warning("routers/api_keys.py not found — API key management disabled")

# ── Global exception handler ──────────────────────────────────────────────────
from fastapi import Request
from fastapi.responses import JSONResponse as _JSONResponse


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception):
    import traceback, sys
    from fastapi import HTTPException as _HTTPEx
    # ✅ Do NOT swallow HTTPExceptions — let FastAPI handle them normally
    if isinstance(exc, _HTTPEx):
        return _JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )
    tb = traceback.format_exc()
    print(f"[UNHANDLED ERROR] path={request.url} error={tb}", flush=True, file=sys.stdout)
    logger.error(
        "Unhandled exception",
        exc_info=exc,
        extra={"path": str(request.url)},
    )
    # Push to Sentry when enabled — this is what triggers Sentry's alert rules.
    if cfg.sentry_dsn:
        try:
            import sentry_sdk
            sentry_sdk.capture_exception(exc)
        except ImportError:
            pass
    return _JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


# ── Observability: attach auto-instrumentation + /metrics ─────────────────────
# Must run after every router is registered so all routes get spans/metrics.
instrument_app(app)
