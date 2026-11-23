"""
telemetry.py — OpenTelemetry + Prometheus wiring (Tier1 observability).

- setup_tracing()    configures the OTLP trace exporter when
                     OTEL_EXPORTER_OTLP_ENDPOINT is set. Idempotent.
- instrument_app(app) attaches FastAPI/httpx auto-instrumentation and the
                     Prometheus /metrics endpoint. Never raises: telemetry
                     must not take down the API.
- add_otel_context() structlog processor that injects trace_id/span_id into
                     every log event for trace<->log correlation.

All imports are lazy so the app still boots when the OTel stack isn't
installed (e.g. minimal dev installs).
"""
from __future__ import annotations

import logging

from structlog.types import EventDict, WrappedLogger

from backend.config import cfg

logger = logging.getLogger("uw_platform")

_tracer_active = False
_trace = None  # set to the opentelemetry.trace module when tracking is on


def setup_tracing() -> bool:
    """Initialize the OTel trace provider iff an exporter endpoint exists."""
    global _tracer_active, _trace
    if _tracer_active or not cfg.otel_exporter_otlp_endpoint:
        return _tracer_active
    try:
        from opentelemetry import trace as _trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

        provider = TracerProvider(
            resource=Resource.create({SERVICE_NAME: cfg.otel_service_name}),
            sampler=ParentBased(TraceIdRatioBased(cfg.otel_sampling_rate)),
        )
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=cfg.otel_exporter_otlp_endpoint, timeout=5))
        )
        _trace.set_tracer_provider(provider)
        _tracer_active = True
        logger.info("OpenTelemetry tracing enabled",
                    extra={"endpoint": cfg.otel_exporter_otlp_endpoint})
    except Exception as exc:  # pragma: no cover - env-dependent
        logger.warning("OpenTelemetry init failed - running without tracing",
                       extra={"error": str(exc)})
    return _tracer_active


def instrument_app(app) -> None:
    """Attach auto-instrumentation + /metrics endpoint. Call once at startup."""
    if cfg.otel_exporter_otlp_endpoint:
        try:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
            from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

            FastAPIInstrumentor.instrument_app(app, excluded_urls="/health,/metrics")
            HTTPXClientInstrumentor().instrument()
        except Exception as exc:  # pragma: no cover - env-dependent
            logger.warning("OTel instrumentation failed",
                           extra={"error": str(exc)})

    if cfg.prometheus_enabled:
        try:
            from prometheus_fastapi_instrumentator import Instrumentator
            from prometheus_client import REGISTRY, generate_latest, CONTENT_TYPE_LATEST
            from fastapi.responses import Response
            from backend.services import metrics as custom_metrics

            # Custom metrics are registered at import time
            # Add a custom /metrics endpoint that includes ALL metrics from REGISTRY
            @app.get("/metrics", include_in_schema=False)
            async def metrics_endpoint():
                return Response(content=generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

            logger.info("Prometheus /metrics enabled with custom metrics")
        except Exception as exc:  # pragma: no cover - env-dependent
            logger.warning("Prometheus instrumentation failed",
                           extra={"error": str(exc)})


def add_otel_context(logger_: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """Inject trace_id/span_id into log events. No-op when tracing is off."""
    if not _tracer_active:
        return event_dict
    try:
        span = _trace.get_current_span()
        ctx = span.get_span_context()
        if span.is_recording() and ctx.trace_id and ctx.trace_id != 0:
            event_dict["trace_id"] = format(ctx.trace_id, "032x")
            event_dict["span_id"] = format(ctx.span_id, "016x")
    except Exception:
        pass  # telemetry must never break logging
    return event_dict