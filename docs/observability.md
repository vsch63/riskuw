# RiskUW — Observability (metrics, logs, traces)

End-to-end observability for the platform: what runs, which ports, how the
pieces connect, and how to query them. Alerting rules that act on these streams
live in `docs/slos.md`; backup/restore alerting in `docs/backup-restore.md`.

---

## 1. The pipeline at a glance

```text
FastAPI ──┬─ /metrics  (prometheus client, port 8001) ──▶ Prometheus (:9091) ──▶ Grafana (:3004) ─ rules → webhook/Sentry
          ├─ OTLP/HTTP trace export ──▶ any OTLP collector (Tempo/Jaeger/Honeycomb)
          └─ structlog JSON (stdout ← traced via Docker) ──▶ logs driver

Sentry ── captures unhandled 500s + structured traces (opt-in via SENTRY_DSN)
```

| Signal  | Where it lands        | Port / path | Owner / component |
| ------- | --------------------- | ----------- | ----------------- |
| Metrics | Prometheus            | 9091 → 9090 | `prometheus` container |
| Alerting| Grafana               | 3004 → 3000 | `grafana` container (provisioned) |
| Traces  | user's OTLP endpoint  | —           | `backend/services/telemetry.py` |
| Logs    | container stdout      | —           | structlog JSON renderer |
| Errors  | Sentry (optional)     | —           | `sentry_sdk` + global exception handler |

> Ports purposely avoid the host's DNB stack: Prometheus is **9091** (DNB owns
> 9090), Grafana is **3004** (DNB owns 3000/3001).

---

## 2. Metrics (Prometheus)

The FastAPI app exposes Prometheus metrics at `/metrics` (excluded from
instrumentation's own site list along with `/health`). Metrics come from
`prometheus-fastapi-instrumentator`:

| Metric | Meaning |
| ------ | ------- |
| `http_requests_total{status=~"5.."}` | HTTP error rate (drives the 5xx SLO) |
| `http_request_duration_seconds_bucket` | latency histogram (drives the p99 SLO) |
| `http_requests_total{status="429"}` | rate-limit rejections (drives the 429 SLO) |

Enable/disable with `PROMETHEUS_ENABLED` (default `true`; set `false` only in
air-gapped deploys). Prometheus scrapes the backend on a 15 s interval and
retains 30 days.

Useful ad-hoc queries in Grafana Explore:

```promql
# availability (up)
up{job="riskuw-api"}

# error budget burn
sum(rate(http_requests_total{status=~"5.."}[5m]))
/ sum(rate(http_requests_total[5m]))
```

---

## 3. Traces (OpenTelemetry)

`backend/services/telemetry.py.setup_tracing()`:
- `TracerProvider` with `ParentBased(TraceIdRatioBased(OTEL_SAMPLING_RATE))`,
- `BatchSpanProcessor` exporting via OTLP/HTTP to
  `OTEL_EXPORTER_OTLP_ENDPOINT` (default off),
- HTTPX + FastAPI instrumentation.

Each span's `trace_id`/`span_id` are injected into the structlog JSON as hex
via `add_otel_context()`, so a log line can be correlated to its trace in the
tracing backend.

Set env vars:

```bash
OTEL_SERVICE_NAME=riskuw-api
OTEL_EXPORTER_OTLP_ENDPOINT=https://your-collector:4318   # OTLP/HTTP
OTEL_SAMPLING_RATE=1.0        # 0.1 = 10% head sampling
```

---

## 4. Logs (structlog JSON)

`backend/services/logging.py` configures structlog:
- JSON renderer in production (`LOG_FORMAT=json`), pretty console in dev,
- `request_id`, `tenant_id`, `user_id` correlated via ContextVars,
- `trace_id` / `span_id` appended per line when tracing is on,
- **PII redaction** (`redact_pii`) masks emails/phones/PAN/etc. in every line
  before output — see `docs/compliance.md` §1.

Logs are streamed to container stdout and persist via the Docker volume
`riskuw_fastapi_logs` / `riskuw_worker_logs`.

```bash
docker compose logs -f fastapi        # live tail
docker compose logs --tail=200 worker
```

---

## 5. Errors (Sentry, optional)

If `SENTRY_DSN` is set, the global exception handler calls
`sentry_sdk.capture_exception()` for unhandled 500s, and structlog events are
used as breadcrumbs via `StructlogIntegration`. `send_default_pii=False` keeps
PII out of Sentry by default. Configure:

```bash
SENTRY_DSN=https://<key>@o<org>.ingest.sentry.io/<project>
SENTRY_ENVIRONMENT=production
SENTRY_TRACES_SAMPLE_RATE=0.1
```

---

## 6. Alerting rules (Grafana)

Rules are *provisioned* — read definitions at
`monitoring/grafana/provisioning/alerting/`:

| Rule | Severity | Condition |
| ---- | -------- | --------- |
| `riskuw-api-down` | critical | API unscrapable for 10 m |
| `riskuw-5xx-rate` | critical | > 5% 5xx over 5 m |
| `riskuw-p99-latency` | warning | p99 > 2 s |
| `riskuw-429-burst` | warning | > 50 × 429 per 5 m |

They POST to the `ops-webhook` contact point (`contact-points.yml`). **Replace
the placeholder `url`** with the real Slack/Teams/Opsgenie webhook, then
`docker compose up -d grafana`.

Full chapter — SLOs, budgets, response playbooks: `docs/slos.md`.

---

## 7. Verify it's live

```bash
# metrics exposed
curl -s http://127.0.0.1:8001/metrics | head

# prometheus sees the target
curl -s 'http://127.0.0.1:9091/api/v1/targets' | jq '.data.activeTargets[0].scrapeUrl'

# grafana healthy
curl -I http://127.0.0.1:3004
```

Or open Grafana (`https://riskuw.online/grafana` or `:3004`), dashboards →
`RiskUW`, Explore → Prometheus, Federate the four alert frames.