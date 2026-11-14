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

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import cfg
from database import close_pool, health_check, _init_pool
from routers.audit import router as audit_router
from routers.siem_export import router as siem_router
from services.logging import configure_logging, get_logger
from services.telemetry import instrument_app, setup_tracing
from middleware.request_id import RequestIDMiddleware
from middleware.rate_limit import RateLimitMiddleware
from middleware.tenant_context import TenantContextMiddleware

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
    yield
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
_origins = [
    "http://localhost:5173",     # Vite dev server
    "http://localhost:3000",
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

# ── Request ID / Correlation ID middleware ──────────────────────────────────
# Must come after CORS but before other middleware that might need request_id
app.add_middleware(RequestIDMiddleware)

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
from routers.auth          import router as auth_router
from routers.sso           import router as sso_router                    # ← SSO (OIDC + LDAP)
from routers.products      import router as products_router
from routers.underwriting  import router as uw_router
from routers.queue         import router as queue_router
from routers.batch         import router as batch_router
from routers.tenants       import router as tenants_router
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
from routers.formula          import router as formula_router               # ← FORMULA ENGINE (system-level)
from routers.sar_config       import router as sar_config_router            # ← SAR CONFIG
from routers.medical_standards import router as medical_standards_router    # ← MEDICAL STANDARDS (Phase 2)
from routers.bundles          import router as bundles_router               # ← RULE BUNDLES
from routers.compliance       import router as compliance_router            # ← DPDP/IRDAI COMPLIANCE
from routers.medical_documents import router as medical_documents_router    # ← MEDICAL DOCUMENT INTELLIGENCE
from routers.claims_transparency import router as claims_transparency_router  # ← CLAIMS TRANSPARENCY
from routers.retention        import router as retention_router             # ← RETENTION ENGINE (Task 6)
from routers.erasure          import router as erasure_router               # ← ERASURE ENGINE (Task 7)

app.include_router(auth_router)
app.include_router(sso_router)
app.include_router(products_router)
app.include_router(uw_router)
app.include_router(queue_router)
app.include_router(batch_router, prefix="/batch", tags=["Batch"])
app.include_router(tenants_router)
app.include_router(users_router)
app.include_router(aps_router)
app.include_router(system_router)
app.include_router(audit_router)
app.include_router(siem_router)
app.include_router(uw_scales_router,       prefix="/uw-scales",       tags=["UW Scales"])       # ← NEW
app.include_router(rules_router)                                                                 # ← NEW
app.include_router(premium_formula_router)
app.include_router(gst_modal_router)
app.include_router(members_router)
app.include_router(user_labels_router)                                                           # ← NEW
app.include_router(formula_router)                                                               # ← FORMULA ENGINE
app.include_router(sar_config_router)                                                            # ← SAR CONFIG
app.include_router(medical_standards_router)                                                     # ← MEDICAL STANDARDS (Phase 2)
app.include_router(bundles_router)                                                               # ← RULE BUNDLES
app.include_router(compliance_router)                                                            # ← DPDP/IRDAI COMPLIANCE
app.include_router(medical_documents_router)                                                     # ← MDIS /v1
app.include_router(claims_transparency_router)                                                   # ← CLAIMS TRANSPARENCY
app.include_router(retention_router)                                                             # ← RETENTION ENGINE (Task 6)
app.include_router(erasure_router)                                                               # ← ERASURE ENGINE (Task 7)

# Optional: reinsurance router (stub until V002 trigger is live)
try:
    from routers.reinsurance import router as ri_router
    app.include_router(ri_router)
except ImportError:
    logger.warning("routers/reinsurance.py not found — RI endpoints disabled")

app.include_router(ocr_router)
app.include_router(analytics_router)
app.include_router(icd10_router)
app.include_router(agent_router)
app.include_router(policy_router)

try:
    from routers.workbench import router as workbench_router
    app.include_router(workbench_router)
except ImportError:
    logger.warning("routers/workbench.py not found — Workbench endpoints disabled")

try:
    from routers.notifications import router as notifications_router
    app.include_router(notifications_router)
except ImportError:
    logger.warning("routers/notifications.py not found — Notifications endpoints disabled")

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
