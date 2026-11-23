# RiskUW — SLOs & Alerting

Operational contract for RiskUW, the alert rules that enforce it, and the
response playbooks. Read `docs/backup-restore.md` for the backup/threat loop,
`docs/observability.md` for the telemetry pipeline, and `docs/security.md` for
Vault/rate-limiter context.

## 1. Service Level Objectives

| SLO | Target | Measurement | Window |
| --- | ----- | ----------- | ------ |
| **Availability** | ≥ 99.9% (the API is up & scrapable) | `up{job="riskuw-api"} == 0` for 10m = down | rolling 30d |
| **Error rate** | ≤ 5% of requests return 5xx | `sum(rate(http_requests_total{status=~"5.."})) / sum(rate(http_requests_total))` | 5m window |
| **Latency** | p99 ≤ 2 s | `histogram_quantile(0.99, sum(rate(http_request_duration_seconds_bucket)) by (le))` | 5m window |
| **No abuse storms** | < 50 rate-limit rejections (429) per 5m | `sum(increase(http_requests_total{status="429"}[5m]))` | 5m window |
| **Extraction success rate** | ≥ 99% | `sum(rate(product_extractions_total{status="success"}[5m])) / sum(rate(product_extractions_total[5m]))` | 7d window |
| **Worker queue processing** | p95 < 60s | `histogram_quantile(0.95, rate(job_queue_job_duration_seconds_bucket[5m]))` | 7d window |
| **DB connection availability** | ≥ 99.99% | `up{job="postgres"}` | 30d window |

Backup SLO (see `docs/backup-restore.md`): a backup must be produced daily and
successfully restored at least monthly (restore drill). Backup **failure**
alerts immediately via webhook (below).

## 2. How alerting is wired

```text
FastAPI /metrics ──▶ Prometheus (:9091) ──▶ Grafana (:3004)
       │                                     │  provisioned alert rules (RiskUW folder)
       │                                     ▼
       │                        webhook contact point → your ops endpoint
Sentry (error events for 500s)
```

- **Grafana alert rules** — `monitoring/grafana/provisioning/alerting/rules.yml`
  - `riskuw-api-down` (severity **critical**) — API unscrapable for 10m.
  - `riskuw-5xx-rate` (severity **critical**) — >5% 5xx over 5m.
  - `riskuw-p99-latency` (severity **warning**) — p99 > 2 s.
  - `riskuw-429-burst` (severity **warning**) — >50 rate-limit rejections/5m.
  - `riskuw-extraction-failure-rate` (severity **critical**) — >5% extraction failures over 15m.
  - `riskuw-worker-queue-backlog` (severity **warning**) — >100 pending jobs for >10m.
  - `riskuw-db-connections-high` (severity **warning**) — >80% pool utilization.
  - `riskuw-db-replication-lag` (severity **warning**) — >30s replication lag.
  - `riskuw-disk-space-low` (severity **warning**) — >85% disk usage.
  - `riskuw-vault-sealed` (severity **critical**) — Vault sealed.
- **Notification policy** — `policies.yml` routes everything to the `ops-webhook`
  contact point, groups by alert name, and repeats every 4h until resolved.
- **Contact point** — `contact-points.yml` POSTs a JSON webhook (Slack / Teams /
  Opsgenie). **You must replace the placeholder URL.**

  ```sh
  # edit: monitoring/grafana/provisioning/alerting/contact-points.yml
  url: <your real webhook URL>      # then:
  docker compose up -d grafana      # provisioning applies on container start
  ```

- **Sentry** — the API's global exception handler calls
  `sentry_sdk.capture_exception()` for every unhandled 500 when `SENTRY_DSN` is
  set, so Sentry's own alert rules (error spike, new issue) fire in the Sentry
  dashboard.

- **Backup failures** — `scripts/db/backup.sh` POSTs to `ALERT_WEBHOOK_URL` on
  failure (and optionally on success with `NOTIFY_ON_SUCCESS=true`).

## 3. Verify it's working

1. Grafana → Alerting → Alert rules: four `RiskUW-SLOs` rules listed, no
   evaluation errors, green on a healthy stack.
2. Break it softly: `docker compose stop fastapi` → within ~11 min a
   `riskuw-api-down` firing; start it again → auto-resolves.
3. `export ALERT_WEBHOOK_URL=... && make backup` and kill the DB mid-backup →
   webhook fires with `RiskUW backup FAILED`.

## 4. Response playbooks

| Rule | First action |
| ---- | ------------ |
| `riskuw-api-down` | `docker compose ps`, check fastapi container + `make logs`; revert last deploy if rollback is safe. |
| `riskuw-5xx-rate` | Open Sentry for the spike; check DB pool (`db_pool_max`), the AI engine, and `make logs`. |
| `riskuw-p99-latency` | Profile slow routes; check Redis availability (rate limiter falls back to memory, adding tail latency), OLLAMA response time. |
| `riskuw-429-burst` | Identify the client/token from logs (`request_id` correlation); possibly a bad integration hitting a hard quota. |
| `riskuw-extraction-failure-rate` | Check extraction job logs in Loki; verify ANTHROPIC_API_KEY/OLLAMA_HOST; check provider quota. |
| `riskuw-worker-queue-backlog` | Check worker container health (`docker compose ps worker`); scale workers; check for stuck jobs in Redis. |
| `riskuw-db-connections-high` | Check connection pool settings (`DB_POOL_MAX`); look for connection leaks; consider read replicas. |
| `riskuw-db-replication-lag` | Check replica status; pause heavy writes; verify WAL archiving. |
| `riskuw-disk-space-low` | Run `docker system df`; clean unused images/volumes; expand volume if persistent. |
| `riskuw-vault-sealed` | Run `make vault-unseal`; check Vault HA status; verify unseal keys. |

## 5. Where to tighten later

- Add PagerDuty/Opsgenie receiver for `severity: critical` routes.
- ~~Add a `security` SLO: alert on any Trivy **CRITICAL** that ships to
  `main`.~~ **Done** — CI blocks HIGH/CRITICAL on every push and runs a nightly
  MEDIUM+ scan (`docs/ci-cd.md`).
- Add error-budget burn-rate rules (fast burn: 30m, slow burn: 6h) once you have
  a measured 30-day baseline.