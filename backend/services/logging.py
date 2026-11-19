"""
logging.py — Structured JSON logging for RiskUW

Configures structlog with:
- JSON renderer (production) or pretty console (dev)
- Contextvars for request_id and tenant_id correlation
- Standard fields: timestamp, level, logger, message
- Sentry breadcrumb integration (optional)
- Dual output: stdout (Docker logs) + file (Promtail/Loki)
"""
import os
import sys
import logging
import logging.handlers
import contextvars
from typing import Any, Dict, Optional

import structlog
from structlog.types import EventDict, WrappedLogger

try:
    from services.telemetry import add_otel_context
except ImportError:  # telemetry not available yet — skip trace correlation
    add_otel_context = None

try:
    from services.redaction import redact_pii
except ImportError:  # redaction module absent — never break logging over it
    redact_pii = None

# ── Context variables for cross-function correlation ────────────────────────────
request_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("request_id", default=None)
tenant_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("tenant_id", default=None)
user_id_var: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("user_id", default=None)


def get_request_id() -> Optional[str]:
    return request_id_var.get()


def set_request_id(request_id: str) -> None:
    request_id_var.set(request_id)


def get_tenant_id() -> Optional[str]:
    return tenant_id_var.get()


def set_tenant_id(tenant_id: str) -> None:
    tenant_id_var.set(tenant_id)


def get_user_id() -> Optional[str]:
    return user_id_var.get()


def set_user_id(user_id: str) -> None:
    user_id_var.set(user_id)


def clear_context() -> None:
    """Clear all contextvars (call at end of request)."""
    request_id_var.set(None)
    tenant_id_var.set(None)
    user_id_var.set(None)


# ── Structlog processors ────────────────────────────────────────────────────────

def add_contextvars(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """Inject contextvars into every log entry."""
    rid = request_id_var.get()
    tid = tenant_id_var.get()
    uid = user_id_var.get()
    if rid:
        event_dict["request_id"] = rid
    if tid:
        event_dict["tenant_id"] = tid
    if uid:
        event_dict["user_id"] = uid
    return event_dict


def add_service_name(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    event_dict["service"] = "riskuw-api"
    return event_dict


def drop_color_message_key(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """Remove structlog's internal color key if present."""
    event_dict.pop("color_message", None)
    return event_dict


# ── Configuration ───────────────────────────────────────────────────────────────

def configure_logging(
    log_level: str = "INFO",
    log_format: str = "json",  # "json" | "console"
    enable_sentry: bool = False,
    sentry_dsn: str = "",
    sentry_environment: str = "",
    traces_sample_rate: float = 0.1,
    profiles_sample_rate: float = 0.1,
) -> None:
    """
    Configure structlog globally. Call once at application startup.

    Args:
        log_level: stdlib logging level (DEBUG, INFO, WARNING, ERROR)
        log_format: "json" for production, "console" for local dev
        enable_sentry: if True, initialize Sentry (requires sentry_sdk + DSN)
        sentry_dsn: Sentry project DSN
        sentry_environment: env tag reported to Sentry
        traces_sample_rate: % of requests with performance traces (0.0–1.0)
        profiles_sample_rate: % of requests with profiles (0.0–1.0)
    """
    # Stdlib logging config — dual output: stdout (Docker) + file (Promtail/Loki)
    handlers = [logging.StreamHandler(sys.stdout)]

    # Also log to file for Promtail/Loki if log directory exists and is writable
    log_dir = "/app/logs"
    if os.path.isdir(log_dir) and os.access(log_dir, os.W_OK):
        try:
            file_handler = logging.handlers.RotatingFileHandler(
                os.path.join(log_dir, "app.log"),
                maxBytes=10 * 1024 * 1024,  # 10MB
                backupCount=5,
            )
            file_handler.setFormatter(logging.Formatter("%(message)s"))
            handlers.append(file_handler)
        except PermissionError:
            # Fall back to stdout only if file logging fails
            pass

    # Remove any existing handlers (uvicorn may have added them)
    root_logger = logging.getLogger()
    for h in root_logger.handlers[:]:
        root_logger.removeHandler(h)

    # Add our handlers
    for h in handlers:
        root_logger.addHandler(h)
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Shared processors (run on every log call)
    shared_processors: list = [
        structlog.contextvars.merge_contextvars,
        add_contextvars,
        add_service_name,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        drop_color_message_key,
    ]
    if add_otel_context is not None:
        shared_processors.append(add_otel_context)  # trace_id/span_id on every line
    if redact_pii is not None:
        # Mask PII in every log line before it can reach disk/stdout.
        shared_processors.append(redact_pii)

    if enable_sentry and sentry_dsn:
        try:
            import sentry_sdk
            from sentry_sdk.integrations.structlog import StructlogIntegration
            # structlog integration adds log events as breadcrumbs automatically;
            # the API exception handler captures errors server-side.
            sentry_sdk.init(
                dsn=sentry_dsn,
                environment=sentry_environment,
                traces_sample_rate=traces_sample_rate,
                profiles_sample_rate=profiles_sample_rate,
                integrations=[StructlogIntegration()],
                send_default_pii=False,  # no emails/names by default
            )
        except ImportError:
            pass

    # Output formatter
    if log_format == "json":
        renderer = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    # Use stdlib logging as the sink (so both stdout and file get the logs)
    structlog.configure(
        processors=shared_processors + [
            structlog.processors.dict_tracebacks,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, log_level.upper(), logging.INFO)),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Silence noisy third-party loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("psycopg2").setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.BoundLogger:
    """Get a structlog logger instance for a module."""
    return structlog.get_logger(name)


# ── Convenience helpers for common log patterns ─────────────────────────────────

class LogContext:
    """Context manager to temporarily bind contextvars."""

    def __init__(
        self,
        request_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        user_id: Optional[str] = None,
    ):
        self.tokens: list[tuple[contextvars.ContextVar[Optional[str]], Any]] = []
        self.values = {"request_id": request_id, "tenant_id": tenant_id, "user_id": user_id}

    def __enter__(self):
        for var, val in self.values.items():
            if val is not None:
                if var == "request_id":
                    self.tokens.append((request_id_var, request_id_var.set(val)))
                elif var == "tenant_id":
                    self.tokens.append((tenant_id_var, tenant_id_var.set(val)))
                elif var == "user_id":
                    self.tokens.append((user_id_var, user_id_var.set(val)))
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        for var, token in reversed(self.tokens):
            var.reset(token)


# Quick access
log = get_logger("riskuw")