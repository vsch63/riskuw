# Sprint 1: Observability Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Loki log aggregation, Tempo distributed tracing, SLO dashboards, and alert runbooks to the RiskUW monitoring stack — proving reliability/SLA posture for POC demos.

**Architecture:** Extend existing docker-compose.yml with Loki (3100), Promtail (9095), Tempo (4317/4318) services in single-binary mode. Configure Grafana datasources via provisioning. Add structured JSON logging + OTel tracing to FastAPI. Create custom Prometheus metrics for extraction/queue operations. Provision SLO dashboard and 8 alert runbooks as Markdown.

**Tech Stack:** Loki 2.9, Promtail 2.9, Tempo 2.4, Grafana 11.2, Prometheus 2.54, FastAPI + OTel SDK, prometheus-client, structlog

**Spec:** /opt/riskuw/docs/superpowers/specs/2026-11-19-enterprise-readiness-sprints-design.md (Sprint 1 section)

## Global Constraints

- Stack: FastAPI + React + PostgreSQL + Redis + Grafana/Prometheus/Loki/Tempo
- Multi-tenancy: Row-level security via `tenant_id` — all new tables must include it
- Auth: JWT + optional MFA, roles: super_admin > admin > underwriter > agent
- Database: Migrations only (no raw SQL in code), pgvector for embeddings
- Frontend: Ant Design, React 18, Vite, TypeScript
- No new external dependencies without justification
- Docker ports must not conflict with DNB stack (DNB owns: 80, 443, 3000, 3001, 5432, 6379, 8000, 9000-9001, 9090, 11434)
- RiskUW ports: 3002, 5433, 6380, 8001, 9091, 3004, 8200-8201
- New ports reserved: 3100 (Loki), 9095 (Promtail), 4317/4318 (Tempo OTLP)
- Loki/Tempo single-binary mode (dev): boltdb-shipper + filesystem, local blocks + filesystem
- SLO targets: 99.9% avail, 500ms p99 latency, 99% extraction success, <60s p95 queue processing
- Runbooks: Markdown in `monitoring/runbooks/*.md`, linked in Grafana alert annotations
- Just runbooks in Grafana (no Alertmanager/Slack/email for MVP)

## Review Focus

1. **Loki port conflict with DNB** — If DNB stack uses port 3100, Loki fails to start. Test: `docker compose up loki` and verify health endpoint.
2. **Tempo OTLP endpoint not reachable from FastAPI** — FastAPI needs `OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4318/v1/traces`. Test: Send request to FastAPI, verify trace appears in Grafana Tempo datasource.
3. **Structured JSON logs missing `tenant_id`/`trace_id`** — Promtail scrapes but labels are empty. Test: Check Loki log query `{service="riskuw-api"}` has tenant_id label populated.
4. **SLO dashboard queries return no data** — Custom metrics (extractions, queue) not registered. Test: Query `product_extractions_total` in Prometheus after extraction request.
5. **Runbook links broken in Grafana alerts** — Annotation `runbook_url` points to non-existent file. Test: Create alert rule, verify annotation links to `monitoring/runbooks/<alert>.md`.

---

### Task 1: Add Loki + Promtail + Tempo to docker-compose.yml

**Files:**
- Modify: `docker-compose.yml` (add 3 services + port reservations)
- Create: `monitoring/loki/config.yml`
- Create: `monitoring/promtail/config.yml`
- Create: `monitoring/tempo/config.yml`

**Interfaces:**
- Produces: Loki HTTP endpoint at `http://loki:3100`, Promtail at `http://promtail:9095`, Tempo OTLP at `http://tempo:4318/v1/traces`

- [ ] **Step 1: Write the failing test**

```bash
# Test: Verify docker-compose.yml has all 3 new services with correct ports
docker compose config --services | grep -E "^(loki|promtail|tempo)$" | wc -l
# Expected: 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `docker compose config --services | grep -E "^(loki|promtail|tempo)$" | wc -l`
Expected: FAIL (outputs 0)

- [ ] **Step 3: Implement Loki, Promtail, Tempo services in `docker-compose.yml`**

Add after `grafana` service (before `backup-cron`):
```yaml
  # ── Observability: Loki (3100) ────────────────────────────────────────────────
  loki:
    image: grafana/loki:2.9.8
    container_name: riskuw_loki
    restart: unless-stopped
    command: -config.file=/etc/loki/local-config.yaml
    volumes:
      - ./monitoring/loki/config.yml:/etc/loki/local-config.yaml:ro
      - riskuw_loki_data:/loki
    ports:
      - "3100:3100"
    healthcheck:
      test: ["CMD-SHELL", "wget -q --spider http://localhost:3100/ready || exit 1"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - riskuw-network

  # ── Observability: Promtail (9095) ────────────────────────────────────────────
  promtail:
    image: grafana/promtail:2.9.8
    container_name: riskuw_promtail
    restart: unless-stopped
    command: -config.file=/etc/promtail/config.yml
    volumes:
      - ./monitoring/promtail/config.yml:/etc/promtail/config.yml:ro
      - riskuw_fastapi_logs:/app/logs:ro
      - riskuw_worker_logs:/app/worker_logs:ro
    ports:
      - "9095:9080"
    healthcheck:
      test: ["CMD-SHELL", "wget -q --spider http://localhost:9080/ready || exit 1"]
      interval: 10s
      timeout: 5s
      retries: 5
    depends_on:
      loki:
        condition: service_healthy
    networks:
      - riskuw-network

  # ── Observability: Tempo (4317/4318) ──────────────────────────────────────────
  tempo:
    image: grafana/tempo:2.4.1
    container_name: riskuw_tempo
    restart: unless-stopped
    command: -config.file=/etc/tempo/config.yml
    volumes:
      - ./monitoring/tempo/config.yml:/etc/tempo/config.yml:ro
      - riskuw_tempo_data:/tempo
    ports:
      - "4317:4317"   # OTLP gRPC
      - "4318:4318"   # OTLP HTTP
      - "3200:3200"   # Tempo HTTP
    healthcheck:
      test: ["CMD-SHELL", "wget -q --spider http://localhost:3200/ready || exit 1"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - riskuw-network
```

Add volumes at bottom:
```yaml
  riskuw_loki_data:
    name: riskuw_loki_data
  riskuw_tempo_data:
    name: riskuw_tempo_data
```

Create `monitoring/loki/config.yml`:
```yaml
auth_enabled: false
server:
  http_listen_port: 3100
  grpc_listen_port: 9096
common:
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    instance_addr: 127.0.0.1
    kvstore:
      store: inmemory
schema_config:
  configs:
    - from: 2024-01-01
      store: boltdb-shipper
      object_store: filesystem
      schema: v11
      index:
        prefix: index_
        period: 24h
limits_config:
  reject_old_samples: true
  reject_old_samples_max_age: 168h  # 7 days retention dev
  ingestion_rate_mb: 10
  ingestion_burst_size_mb: 20
```

Create `monitoring/promtail/config.yml`:
```yaml
server:
  http_listen_port: 9080
  grpc_listen_port: 0
positions:
  filename: /tmp/positions.yaml
clients:
  - url: http://loki:3100/loki/api/v1/push
scrape_configs:
  - job_name: riskuw-api
    static_configs:
      - targets:
          - localhost
        labels:
          service: riskuw-api
          __path__: /app/logs/*.log
    pipeline_stages:
      - json:
          expressions:
            level: level
            logger: logger
            tenant_id: tenant_id
            trace_id: trace_id
            span_id: span_id
      - labels:
          level:
          logger:
          tenant_id:
          trace_id:
          span_id:
  - job_name: riskuw-worker
    static_configs:
      - targets:
          - localhost
        labels:
          service: riskuw-worker
          __path__: /app/worker_logs/*.log
    pipeline_stages:
      - json:
          expressions:
            level: level
            logger: logger
            tenant_id: tenant_id
            trace_id: trace_id
            span_id: span_id
      - labels:
          level:
          logger:
          tenant_id:
          trace_id:
          span_id:
```

Create `monitoring/tempo/config.yml`:
```yaml
server:
  http_listen_port: 3200
  grpc_listen_port: 4317
distributor:
  receivers:
    otlp:
      protocols:
        http:
          endpoint: 0.0.0.0:4318
        grpc:
          endpoint: 0.0.0.0:4317
ingester:
  trace_idle_period: 10s
  max_block_duration: 5m
compactor:
  compaction:
    block_retention: 7d  # dev retention
storage:
  trace:
    backend: local
    local:
      path: /tempo
    pool:
      max_workers: 100
      queue_depth: 10000
```

- [ ] **Step 4: Run test to verify it passes**

Run: `docker compose config --services | grep -E "^(loki|promtail|tempo)$" | wc -l`
Expected: PASS (outputs 3)

- [ ] **Step 5: Start services and verify health**

Run: `docker compose up -d loki promtail tempo && sleep 10 && docker compose ps loki promtail tempo`
Expected: All three show "healthy" status

- [ ] **Step 6: Commit**

```bash
git add docker-compose.yml monitoring/loki/config.yml monitoring/promtail/config.yml monitoring/tempo/config.yml
git commit -m "feat(observability): add Loki, Promtail, Tempo services to docker-compose"
```

---

### Task 2: Add Grafana datasource provisioning for Loki + Tempo

**Files:**
- Create: `monitoring/grafana/provisioning/datasources/loki.yml`
- Create: `monitoring/grafana/provisioning/datasources/tempo.yml`

**Interfaces:**
- Consumes: Loki at `http://loki:3100`, Tempo at `http://tempo:3200`
- Produces: Grafana datasources with UIDs `loki` and `tempo`

- [ ] **Step 1: Write the failing test**

```bash
# Test: Verify both datasource files exist and have correct UIDs
grep -r "uid: loki" monitoring/grafana/provisioning/datasources/loki.yml && \
grep -r "uid: tempo" monitoring/grafana/provisioning/datasources/tempo.yml
```

- [ ] **Step 2: Run test to verify it fails**

Run: above command
Expected: FAIL (files don't exist)

- [ ] **Step 3: Implement `monitoring/grafana/provisioning/datasources/loki.yml`**

```yaml
apiVersion: 1
datasources:
  - name: Loki
    type: loki
    uid: loki
    access: proxy
    url: http://loki:3100
    isDefault: true
    jsonData:
      maxLines: 1000
      derivedFields:
        - name: traceID
          matcherRegex: "trace_id=([a-f0-9]+)"
          url: "http://localhost:3004/explore?orgId=1&left=%5B%22now-1h%22%2C%22now%22%2C%22tempo%22%2C%7B%22traceID%22%3A%22%24%7B%5C%5C1%7D%22%7D%5D"
          datasourceUid: tempo
```

- [ ] **Step 4: Implement `monitoring/grafana/provisioning/datasources/tempo.yml`**

```yaml
apiVersion: 1
datasources:
  - name: Tempo
    type: tempo
    uid: tempo
    access: proxy
    url: http://tempo:3200
    jsonData:
      serviceMap:
        datasourceUid: prometheus
      search:
        hide: false
      lokiSearch:
        datasourceUid: loki
      tracesToLogs:
        datasourceUid: loki
        tags: ['service', 'tenant_id']
        spanStartTimeShift: -1h
        spanEndTimeShift: 1h
        filterByTraceID: true
        filterBySpanID: false
```

- [ ] **Step 5: Run test to verify it passes**

Run: same grep command from Step 1
Expected: PASS (both UIDs found)

- [ ] **Step 6: Restart Grafana and verify datasources**

Run: `docker compose restart grafana && sleep 10 && curl -s http://admin:@Meghana95@localhost:3004/api/datasources | jq '.[] | select(.uid=="loki" or .uid=="tempo") | {name: .name, uid: .uid}'`
Expected: Both datasources listed

- [ ] **Step 7: Commit**

```bash
git add monitoring/grafana/provisioning/datasources/loki.yml monitoring/grafana/provisioning/datasources/tempo.yml
git commit -m "feat(observability): add Loki and Tempo Grafana datasource provisioning"
```

---

### Task 3: Add structured JSON logging + OTel tracing to FastAPI

**Files:**
- Modify: `backend/main.py` (add logging middleware, setup tracing)
- Modify: `backend/config.py` (ensure OTEL_EXPORTER_OTLP_ENDPOINT default)
- Modify: `backend/services/telemetry.py` (verify OTel setup)
- Create: `backend/services/logging_middleware.py`

**Interfaces:**
- Consumes: `cfg.otel_exporter_otlp_endpoint`, `cfg.otel_service_name`
- Produces: Structured JSON logs with `tenant_id`, `trace_id`, `span_id`; OTel traces exported to Tempo

- [ ] **Step 1: Write the failing test**

```python
# Test: Verify JSON log output contains trace_id, span_id, tenant_id
import json, logging
from backend.services.logging_middleware import LoggingMiddleware

# After middleware processes a request, log record should have these fields
# This is tested via integration test in Task 5
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_logging.py::test_json_logs_have_trace_context -v`
Expected: FAIL (test file doesn't exist)

- [ ] **Step 3: Implement `backend/services/logging_middleware.py`**

```python
"""
Structured JSON logging middleware for FastAPI.
Injects tenant_id, trace_id, span_id into log context.
"""
import json
import logging
import sys
import time
import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

import structlog

# Configure structlog for JSON output
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    context_class=dict,
    logger_factory=structlog.WriteLoggerFactory(file=sys.stdout),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger("uw_platform")

class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware that binds request context to structlog for structured logging."""
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Extract or generate trace context
        trace_id = request.headers.get("x-b3-traceid") or request.headers.get("traceparent", "").split("-")[1] if "traceparent" in request.headers else format(uuid.uuid4().int, "032x")
        span_id = request.headers.get("x-b3-spanid") or format(uuid.uuid4().int & 0xFFFFFFFFFFFFFFFF, "016x")
        
        # Get tenant_id from request state (set by auth middleware) or default
        tenant_id = getattr(request.state, "tenant_id", "") or ""
        
        # Bind context for this request
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            trace_id=trace_id,
            span_id=span_id,
            tenant_id=tenant_id,
            service="riskuw-api",
            method=request.method,
            path=request.url.path,
        )
        
        start_time = time.time()
        response = await call_next(request)
        duration_ms = int((time.time() - start_time) * 1000)
        
        # Log request completion
        logger.info(
            "http_request",
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        
        # Add trace headers to response for downstream correlation
        response.headers["x-trace-id"] = trace_id
        response.headers["x-span-id"] = span_id
        
        return response
```

- [ ] **Step 4: Modify `backend/main.py` to add middleware and call `setup_tracing()`**

```python
# In backend/main.py, after imports:
from backend.services.logging_middleware import LoggingMiddleware
from backend.services.telemetry import setup_tracing, instrument_app

# In create_app() function, before instrument_app(app):
app.add_middleware(LoggingMiddleware)

# Call setup_tracing() at module level (before create_app)
setup_tracing()
```

- [ ] **Step 5: Verify `backend/config.py` has `otel_exporter_otlp_endpoint` default**

```python
# In Settings class, ensure this field exists (already present at line 57):
otel_exporter_otlp_endpoint: str = ""
```

- [ ] **Step 6: Add env var to fastapi service in docker-compose.yml**

```yaml
# In fastapi service environment section, add:
OTEL_EXPORTER_OTLP_ENDPOINT: "http://tempo:4318/v1/traces"
OTEL_SERVICE_NAME: "riskuw-api"
```

- [ ] **Step 7: Run test to verify it passes**

Run: `pytest backend/tests/test_logging.py::test_json_logs_have_trace_context -v`
Expected: PASS (after writing integration test in Task 5)

- [ ] **Step 8: Commit**

```bash
git add backend/main.py backend/services/logging_middleware.py backend/services/telemetry.py docker-compose.yml
git commit -m "feat(observability): add structured JSON logging + OTel tracing to FastAPI"
```

---

### Task 4: Add custom Prometheus metrics for extraction + job queue

**Files:**
- Modify: `backend/services/metrics.py` (add custom counters/histograms)
- Modify: `backend/services/product_extraction.py` (emit extraction metrics)
- Modify: `backend/services/job_queue.py` (emit queue metrics)
- Modify: `backend/services/telemetry.py` (import metrics for registration)

**Interfaces:**
- Consumes: Existing `metrics.py` counters
- Produces: `product_extractions_total`, `product_extraction_duration_seconds_bucket`, `job_queue_jobs_processed_total`, `job_queue_jobs_failed_total`, `job_queue_job_duration_seconds_bucket`, `job_queue_pending_jobs`, `job_queue_processing_jobs`, `job_queue_worker_last_heartbeat_timestamp`

- [ ] **Step 1: Write the failing test**

```python
# Test: Verify custom metrics are exposed at /metrics
import requests
resp = requests.get("http://localhost:8001/metrics")
assert "product_extractions_total" in resp.text
assert "job_queue_jobs_processed_total" in resp.text
assert "job_queue_job_duration_seconds_bucket" in resp.text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_metrics.py::test_custom_metrics_exposed -v`
Expected: FAIL (metrics not yet implemented)

- [ ] **Step 3: Modify `backend/services/metrics.py` to add extraction + queue metrics**

```python
# Add to existing metrics.py (after existing metrics):
from prometheus_client import Counter, Histogram, Gauge

# Product Extraction metrics
product_extractions_total = Counter(
    "product_extractions_total",
    "Total number of product extraction attempts",
    ["status"]  # success, error
)

product_extraction_duration_seconds = Histogram(
    "product_extraction_duration_seconds",
    "Product extraction duration in seconds",
    buckets=[1, 5, 10, 30, 60, 120, 300]
)

product_extraction_field_confidence = Gauge(
    "product_extraction_field_confidence",
    "Average confidence score per extracted field",
    ["field"]
)

# Job Queue metrics
job_queue_jobs_processed_total = Counter(
    "job_queue_jobs_processed_total",
    "Total jobs processed by type",
    ["job_type", "status"]  # success, failed
)

job_queue_jobs_failed_total = Counter(
    "job_queue_jobs_failed_total",
    "Total jobs failed by type",
    ["job_type"]
)

job_queue_job_duration_seconds = Histogram(
    "job_queue_job_duration_seconds",
    "Job processing duration in seconds",
    ["job_type"],
    buckets=[1, 5, 10, 30, 60, 120, 300]
)

job_queue_pending_jobs = Gauge(
    "job_queue_pending_jobs",
    "Number of pending jobs in queue"
)

job_queue_processing_jobs = Gauge(
    "job_queue_processing_jobs",
    "Number of jobs currently being processed"
)

job_queue_worker_last_heartbeat_timestamp = Gauge(
    "job_queue_worker_last_heartbeat_timestamp",
    "Unix timestamp of last worker heartbeat",
    ["worker_id"]
)

# Functions to update gauges
def set_pending_jobs(count: int):
    job_queue_pending_jobs.set(count)

def set_processing_jobs(count: int):
    job_queue_processing_jobs.set(count)

def set_worker_heartbeat(worker_id: str, timestamp: float):
    job_queue_worker_last_heartbeat_timestamp.labels(worker_id=worker_id).set(timestamp)

def record_extraction_attempt(status: str):
    product_extractions_total.labels(status=status).inc()

def record_extraction_duration(duration: float):
    product_extraction_duration_seconds.observe(duration)

def set_field_confidence(field: str, confidence: float):
    product_extraction_field_confidence.labels(field=field).set(confidence)

def record_job_processed(job_type: str, status: str):
    job_queue_jobs_processed_total.labels(job_type=job_type, status=status).inc()

def record_job_failed(job_type: str):
    job_queue_jobs_failed_total.labels(job_type=job_type).inc()

def record_job_duration(job_type: str, duration: float):
    job_queue_job_duration_seconds.labels(job_type=job_type).observe(duration)
```

- [ ] **Step 4: Modify `backend/services/product_extraction.py` to emit metrics**

```python
# At top of file, add imports:
from backend.services.metrics import (
    record_extraction_attempt,
    record_extraction_duration,
    set_field_confidence,
)

# In extract_product_from_brochure() function, wrap with metrics:
async def extract_product_from_brochure(...):
    start = time.time()
    try:
        # ... existing extraction logic ...
        record_extraction_attempt("success")
        # After getting field confidences:
        for field, confidence in field_confidences.items():
            set_field_confidence(field, confidence)
        return result
    except Exception as e:
        record_extraction_attempt("error")
        raise
    finally:
        record_extraction_duration(time.time() - start)
```

- [ ] **Step 5: Modify `backend/services/job_queue.py` to emit metrics**

```python
# At top of file, add imports:
from backend.services.metrics import (
    record_job_processed,
    record_job_failed,
    record_job_duration,
    set_pending_jobs,
    set_processing_jobs,
    set_worker_heartbeat,
)

# In process_job() function:
async def process_job(job: Job) -> None:
    start = time.time()
    try:
        # ... existing processing ...
        record_job_processed(job.job_type, "success")
    except Exception as e:
        record_job_processed(job.job_type, "error")
        record_job_failed(job.job_type)
        raise
    finally:
        record_job_duration(job.job_type, time.time() - start)

# In worker loop, update gauges:
set_pending_jobs(pending_count)
set_processing_jobs(processing_count)
set_worker_heartbeat(worker_id, time.time())
```

- [ ] **Step 6: Run test to verify it passes**

Run: `pytest backend/tests/test_metrics.py::test_custom_metrics_exposed -v`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add backend/services/metrics.py backend/services/product_extraction.py backend/services/job_queue.py
git commit -m "feat(observability): add custom Prometheus metrics for extraction and job queue"
```

---

### Task 5: Provision SLO dashboard (riskuw-slo.json)

**Files:**
- Create: `monitoring/grafana/provisioning/dashboards/riskuw-slo.json`
- Modify: `monitoring/grafana/provisioning/dashboards/dashboard-provider.yml` (add to list)

**Interfaces:**
- Consumes: Prometheus metrics (http_requests_total, http_request_duration_seconds_bucket, product_extractions_total, job_queue_job_duration_seconds_bucket, up{job="postgres"})
- Produces: Grafana dashboard with 5 SLI panels + burn rate alerts

- [ ] **Step 1: Write the failing test**

```bash
# Test: Verify dashboard file exists and has correct title/UID
grep -E '"title": "RiskUW SLO"|"uid": "riskuw-slo"' monitoring/grafana/provisioning/dashboards/riskuw-slo.json
```

- [ ] **Step 2: Run test to verify it fails**

Run: above command
Expected: FAIL (file doesn't exist)

- [ ] **Step 3: Implement `monitoring/grafana/provisioning/dashboards/riskuw-slo.json`**

```json
{
  "title": "RiskUW SLO",
  "uid": "riskuw-slo",
  "tags": ["riskuw", "slo", "sli", "reliability"],
  "timezone": "browser",
  "panels": [
    {
      "id": 1,
      "title": "API Availability (30d)",
      "type": "stat",
      "gridPos": {"x": 0, "y": 0, "w": 6, "h": 4},
      "targets": [
        {
          "expr": "sum(rate(http_requests_total{status!~\"5..\"}[5m])) / sum(rate(http_requests_total[5m])) * 100",
          "legendFormat": "Availability %",
          "refId": "A"
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "percent",
          "min": 0,
          "max": 100,
          "thresholds": {
            "mode": "absolute",
            "steps": [
              {"color": "red", "value": 0},
              {"color": "yellow", "value": 99.5},
              {"color": "green", "value": 99.9}
            ]
          }
        }
      }
    },
    {
      "id": 2,
      "title": "API Latency p99 (30d)",
      "type": "stat",
      "gridPos": {"x": 6, "y": 0, "w": 6, "h": 4},
      "targets": [
        {
          "expr": "histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[5m])) * 1000",
          "legendFormat": "p99 ms",
          "refId": "A"
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "ms",
          "thresholds": {
            "mode": "absolute",
            "steps": [
              {"color": "green", "value": 0},
              {"color": "yellow", "value": 300},
              {"color": "red", "value": 500}
            ]
          }
        }
      }
    },
    {
      "id": 3,
      "title": "Extraction Success Rate (7d)",
      "type": "stat",
      "gridPos": {"x": 12, "y": 0, "w": 6, "h": 4},
      "targets": [
        {
          "expr": "sum(rate(product_extractions_total{status=\"success\"}[5m])) / sum(rate(product_extractions_total[5m])) * 100",
          "legendFormat": "Success %",
          "refId": "A"
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "percent",
          "min": 0,
          "max": 100,
          "thresholds": {
            "mode": "absolute",
            "steps": [
              {"color": "red", "value": 0},
              {"color": "yellow", "value": 95},
              {"color": "green", "value": 99}
            ]
          }
        }
      }
    },
    {
      "id": 4,
      "title": "Worker Queue Processing p95 (7d)",
      "type": "stat",
      "gridPos": {"x": 18, "y": 0, "w": 6, "h": 4},
      "targets": [
        {
          "expr": "histogram_quantile(0.95, rate(job_queue_job_duration_seconds_bucket[5m]))",
          "legendFormat": "p95 seconds",
          "refId": "A"
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "s",
          "thresholds": {
            "mode": "absolute",
            "steps": [
              {"color": "green", "value": 0},
              {"color": "yellow", "value": 30},
              {"color": "red", "value": 60}
            ]
          }
        }
      }
    },
    {
      "id": 5,
      "title": "DB Connection Availability (30d)",
      "type": "stat",
      "gridPos": {"x": 0, "y": 4, "w": 6, "h": 4},
      "targets": [
        {
          "expr": "up{job=\"postgres\"}",
          "legendFormat": "Postgres Up",
          "refId": "A"
        }
      ],
      "fieldConfig": {
        "defaults": {
          "unit": "short",
          "thresholds": {
            "mode": "absolute",
            "steps": [
              {"color": "red", "value": 0},
              {"color": "green", "value": 1}
            ]
          }
        }
      }
    },
    {
      "id": 6,
      "title": "API Availability Burn Rate (1h/6h windows)",
      "type": "graph",
      "gridPos": {"x": 6, "y": 4, "w": 18, "h": 8},
      "targets": [
        {
          "expr": "sum(rate(http_requests_total{status=~\"5..\"}[5m])) / sum(rate(http_requests_total[5m]))",
          "legendFormat": "5m error rate",
          "refId": "A"
        },
        {
          "expr": "sum(rate(http_requests_total{status=~\"5..\"}[1h])) / sum(rate(http_requests_total[1h]))",
          "legendFormat": "1h error rate",
          "refId": "B"
        },
        {
          "expr": "sum(rate(http_requests_total{status=~\"5..\"}[6h])) / sum(rate(http_requests_total[6h]))",
          "legendFormat": "6h error rate",
          "refId": "C"
        }
      ],
      "xaxis": {"mode": "time"},
      "yaxis": {"format": "percentunit", "min": 0, "max": 0.05}
    }
  ],
  "time": {"from": "now-30d", "to": "now"},
  "refresh": "30s"
}
```

- [ ] **Step 4: Update `monitoring/grafana/provisioning/dashboards/dashboard-provider.yml`**

```yaml
apiVersion: 1
providers:
  - name: 'RiskUW'
    orgId: 1
    folder: 'RiskUW'
    type: file
    disableDeletion: false
    updateIntervalSeconds: 10
    allowUiUpdates: true
    options:
      path: /etc/grafana/provisioning/dashboards
      foldersFromFilesStructure: true
```

(Note: The existing file already has this structure; just ensure the new dashboard is in the same directory.)

- [ ] **Step 5: Run test to verify it passes**

Run: same grep from Step 1
Expected: PASS

- [ ] **Step 6: Restart Grafana and verify dashboard appears**

Run: `docker compose restart grafana && sleep 5 && curl -s http://admin:@Meghana95@localhost:3004/api/search?folderIds=1 | jq '.[] | select(.uid=="riskuw-slo") | {title: .title, uid: .uid}'`
Expected: Dashboard found

- [ ] **Step 7: Commit**

```bash
git add monitoring/grafana/provisioning/dashboards/riskuw-slo.json
git commit -m "feat(observability): add RiskUW SLO dashboard provisioning"
```

---

### Task 6: Create 8 alert runbooks as Markdown

**Files:**
- Create: `monitoring/runbooks/RiskUWAPIHighErrorRate.md`
- Create: `monitoring/runbooks/RiskUWAPIHighLatency.md`
- Create: `monitoring/runbooks/RiskUWExtractionFailureRate.md`
- Create: `monitoring/runbooks/RiskUWWorkerQueueBacklog.md`
- Create: `monitoring/runbooks/RiskUWDatabaseConnectionsHigh.md`
- Create: `monitoring/runbooks/RiskUWDatabaseReplicationLag.md`
- Create: `monitoring/runbooks/RiskUWDiskSpaceLow.md`
- Create: `monitoring/runbooks/RiskUWVaultUnsealed.md`

**Interfaces:**
- Consumes: Alert rule names from design doc
- Produces: Markdown runbooks linked in Grafana alert annotations

- [ ] **Step 1: Write the failing test**

```bash
# Test: Verify all 8 runbook files exist
ls monitoring/runbooks/RiskUW*.md | wc -l
# Expected: 8
```

- [ ] **Step 2: Run test to verify it fails**

Run: above command
Expected: FAIL (directory/files don't exist)

- [ ] **Step 3: Create `monitoring/runbooks/` directory and 8 runbook files**

Example template for `RiskUWAPIHighErrorRate.md`:
```markdown
# Runbook: RiskUWAPIHighErrorRate

## Alert Rule
- **Name:** `RiskUWAPIHighErrorRate`
- **Expression:** `rate(http_requests_total{status=~"5.."}[5m]) > 0.01`
- **Threshold:** >1% 5xx errors over 5 minutes
- **Severity:** Critical

## What does this mean? (User Impact)
API is returning 5xx errors for >1% of requests. Users experience failed operations (product extraction, evaluations, case creation). POC demos will fail visibly.

## Likely Causes (Ranked)
1. **FastAPI unhandled exception** — Check logs for traceback
2. **Database connection pool exhausted** — Check `pg_stat_database_numbackends` vs pool size
3. **Vault sealed/unreachable** — Secrets unavailable, JWT signing fails
4. **Ollama/LLM timeout** — AI extraction calls hang
5. **Redis unavailable** — Rate limiting/cache failures

## Diagnostic Steps
1. Check FastAPI logs: `docker compose logs fastapi --tail=100 | grep -i error`
2. Check active DB connections: `curl -s http://localhost:9091/api/v1/query?query=pg_stat_database_numbackends`
3. Check Vault status: `docker compose exec vault vault status`
4. Check Ollama: `curl -s http://dnb_ollama:11434/api/tags`
5. Check Redis: `docker compose exec redis redis-cli ping`

## Resolution Steps
1. **If FastAPI exception:** Fix code, deploy hotfix
2. **If DB pool exhausted:** Increase `db_pool_max` in .env, restart fastapi
3. **If Vault sealed:** Unseal with `docker compose exec vault vault operator unseal <key>`
4. **If Ollama timeout:** Restart Ollama container, check GPU memory
5. **If Redis down:** Restart Redis container

## Escalation Contact
- Primary: Platform team on-call (Slack #riskuw-alerts)
- Secondary: VSch (vsch@riskuw.online)
```

Create remaining 7 files following same template with alert-specific details.

- [ ] **Step 4: Run test to verify it passes**

Run: `ls monitoring/runbooks/RiskUW*.md | wc -l`
Expected: PASS (outputs 8)

- [ ] **Step 5: Verify runbook content**

Run: `head -20 monitoring/runbooks/RiskUWAPIHighErrorRate.md`
Expected: Contains all 5 sections

- [ ] **Step 6: Commit**

```bash
git add monitoring/runbooks/
git commit -m "feat(observability): add 8 alert runbooks for RiskUW"
```

---

### Task 7: Integration test — verify full observability stack

**Files:**
- Create: `backend/tests/test_observability_integration.py`

**Interfaces:**
- Consumes: All previous tasks
- Produces: Verified end-to-end observability

- [ ] **Step 1: Write the failing test**

```python
# Test: Full stack integration
import requests
import json

def test_loki_receives_structured_logs():
    # Make request to FastAPI
    resp = requests.get("http://localhost:8001/health")
    assert resp.status_code == 200
    
    # Query Loki for the log
    import time; time.sleep(2)  # wait for Promtail scrape
    loki_resp = requests.get(
        "http://localhost:3100/loki/api/v1/query_range",
        params={"query": '{service="riskuw-api"}', "limit": 10}
    )
    data = loki_resp.json()
    assert data["status"] == "success"
    # Verify log has trace_id, tenant_id labels
    for stream in data["data"]["result"]:
        assert "trace_id" in stream["stream"]
        assert "tenant_id" in stream["stream"]

def test_tempo_receives_traces():
    # Make request to FastAPI
    requests.get("http://localhost:8001/health")
    import time; time.sleep(2)
    
    # Query Tempo for trace
    tempo_resp = requests.get(
        "http://localhost:3200/api/search",
        params={"q": '{service.name="riskuw-api"}', "limit": 10}
    )
    assert tempo_resp.status_code == 200

def test_custom_metrics_exposed():
    # Trigger extraction (or mock)
    resp = requests.get("http://localhost:8001/metrics")
    assert "product_extractions_total" in resp.text
    assert "job_queue_jobs_processed_total" in resp.text

def test_slo_dashboard_queries_return_data():
    # Query each SLI
    queries = [
        'sum(rate(http_requests_total{status!~"5.."}[5m])) / sum(rate(http_requests_total[5m]))',
        'histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[5m]))',
        'sum(rate(product_extractions_total{status="success"}[5m])) / sum(rate(product_extractions_total[5m]))',
        'histogram_quantile(0.95, rate(job_queue_job_duration_seconds_bucket[5m]))',
        'up{job="postgres"}'
    ]
    for q in queries:
        resp = requests.get("http://localhost:9091/api/v1/query", params={"query": q})
        assert resp.json()["status"] == "success"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest backend/tests/test_observability_integration.py -v`
Expected: FAIL (stack not fully working)

- [ ] **Step 3: Start full stack and debug**

Run: `docker compose up -d && sleep 30`
Then run tests and fix any issues.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest backend/tests/test_observability_integration.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_observability_integration.py
git commit -m "test(observability): add integration tests for full observability stack"
```

---

## Execution Recommendation

**Plan complete and saved to `docs/superpowers/plans/2026-11-19-sprint1-observability-hardening.md`. Please review the plan. Which execution approach would you prefer?**

- **Subagent-driven** - A fresh subagent implements each task and a fresh reviewer checks it before the next one starts, then a whole-branch review at the end. Most thorough; costs a fresh context per task and per review.
- **Native** - I implement every task myself in this session, the way this harness runs work, then one fresh reviewer on the most capable model checks the whole branch. Cheapest and fastest; no independent review until the end. Runs well with a mid-tier session model, since the plan carries the design.

**For this plan I recommend Native**, because the tasks are highly sequential (each depends on the previous task's infrastructure) and the implementer needs full context of the docker-compose, logging, and metrics changes to debug integration issues. A single session carrying all context will be faster than 7 context switches.

**Does the plan capture what you want, and which approach should we use?**