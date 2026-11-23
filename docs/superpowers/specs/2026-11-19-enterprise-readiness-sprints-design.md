# Enterprise Readiness Sprints — Design Document

**Date:** 2026-11-19
**Status:** Draft for review
**Author:** RiskUW Team

---

## Intent & Why

RiskUW is pre-revenue with zero clients. The goal is to be **POC-ready** for the first enterprise prospect. The POC flow: prospect provides a product brochure → we extract config via AI → they configure/validate via self-service admin → we demonstrate versioning/rollback/audit.

Three sprints unblock this:

1. **Sprint 1: Observability Hardening** — Prove reliability/SLA posture during POC
2. **Sprint 2: Tenant Self-Service** — Prospect configures their own product in POC
3. **Sprint 3: Product Versioning** — Enterprise differentiator (rollback, audit, diff)

---

## Goals, Non-Goals, Anti-Goals

### Sprint 1: Observability Hardening

| Goals | Non-Goals | Anti-Goals |
|-------|-----------|------------|
| Loki log aggregation + Grafana Logs | Full ELK stack | Shipping without log retention policy |
| Tempo distributed tracing | Custom trace sampling UI | Breaking existing OTel setup |
| SLO dashboards (latency, error rate, availability) | Synthetic monitoring | Alert fatigue (no runbooks) |
| Alert runbooks for every firing rule | PagerDuty/Opsgenie integration | No on-call rotation defined |

### Sprint 2: Tenant Self-Service

| Goals | Non-Goals | Anti-Goals |
|-------|-----------|------------|
| Tenant admin panel (users, roles, API keys) | SSO/SAML/OIDC (later) | Exposing super-admin functions |
| White-label: logo, colors, favicon per tenant | Custom domain per tenant | Breaking multi-tenant isolation |
| Product config UI (read-only for non-admins) | Rule builder (visual) | N+1 queries in list views |
| Audit log viewer (tenant-scoped) | Export to SIEM | PII in audit logs unmasked |

### Sprint 3: Product Versioning

| Goals | Non-Goals | Anti-Goals |
|-------|-----------|------------|
| Config snapshots on every change | Branching/merging product configs | Losing audit trail on rollback |
| Diff UI (side-by-side, field-level) | Time-travel queries | Breaking existing product_code FKs |
| One-click rollback to any version | Approval workflow for rollback | Orphaned versions (no GC) |
| Version audit trail (who, when, what) | Regulatory filing export | Version bloat (>100 versions/product) |

---

## Constraints

- **Stack:** FastAPI + React + PostgreSQL + Redis + Grafana/Prometheus/Loki/Tempo
- **Multi-tenancy:** Row-level security via `tenant_id` — all new tables must include it
- **Auth:** JWT + optional MFA, roles: super_admin > admin > underwriter > agent
- **Database:** Migrations only (no raw SQL in code), pgvector for embeddings
- **Frontend:** Ant Design, React 18, Vite, TypeScript
- **No new external dependencies** without justification

---

## Sprint 1: Observability Hardening — Design

### 1.1 Loki Log Aggregation

**Deployment:** Add `loki` and `promtail` services to `docker-compose.yml`
- Loki: single binary, boltdb-shipper + filesystem (dev), S3 (prod)
- Promtail: tails `/var/log/containers/*.json` + FastAPI structured logs
- Retention: 30 days dev, 1 year prod (configurable)

**Grafana Datasource:** Provisioned via `monitoring/grafana/provisioning/datasources/loki.yml`
- UID: `loki`
- Default: true (for logs)

**Log Labels (structured):**
```json
{
  "service": "riskuw-api",
  "tenant_id": "uuid",
  "trace_id": "hex",
  "span_id": "hex",
  "level": "info|warn|error",
  "logger": "uw_platform|job_queue|product_extraction"
}
```

### 1.2 Tempo Distributed Tracing

**Deployment:** Add `tempo` service to `docker-compose.yml`
- Tempo: single binary, local blocks + filesystem (dev), S3/GCS (prod)
- OTLP HTTP endpoint: `http://tempo:4318/v1/traces`
- Retention: 7 days dev, 90 days prod

**Grafana Datasource:** Provisioned via `monitoring/grafana/provisioning/datasources/tempo.yml`
- UID: `tempo`
- Trace to logs correlation: enabled

**Instrumentation:** Already in `backend/services/telemetry.py` — just needs `OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4318/v1/traces`

### 1.3 SLO Dashboards

**New Dashboard:** `riskuw-slo.json` (provisioned)
| SLI | Target | Window | Query |
|-----|--------|--------|-------|
| API Availability | 99.9% | 30d | `sum(rate(http_requests_total{status!~"5.."}[5m])) / sum(rate(http_requests_total[5m]))` |
| API Latency p99 | < 500ms | 30d | `histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[5m]))` |
| Extraction Success Rate | 99% | 7d | `sum(rate(product_extractions_total{status="success"}[5m])) / sum(rate(product_extractions_total[5m]))` |
| Worker Queue Processing | < 60s p95 | 7d | `histogram_quantile(0.95, rate(job_queue_job_duration_seconds_bucket[5m]))` |
| DB Connection Availability | 99.99% | 30d | `up{job="postgres"}` |

**Burn Rate Alerting:** Multi-window, multi-burn-rate (Google SRE workbook)
- 2% error budget burn over 1h → warning
- 10% error budget burn over 6h → critical

### 1.4 Alert Runbooks

**Format:** Markdown files at `monitoring/runbooks/*.md`, linked in Grafana alert annotations
**Required per alert:**
- What does this mean? (user impact)
- Likely causes (ranked)
- Diagnostic steps (with queries)
- Resolution steps
- Escalation contact

**Alerts to cover:**
- `RiskUWAPIHighErrorRate` (>1% 5xx over 5m)
- `RiskUWAPIHighLatency` (p99 > 1s over 5m)
- `RiskUWExtractionFailureRate` (>5% over 15m)
- `RiskUWWorkerQueueBacklog` (>100 pending > 10m)
- `RiskUWDatabaseConnectionsHigh` (>80% pool)
- `RiskUWDatabaseReplicationLag` (>30s)
- `RiskUWDiskSpaceLow` (>85%)
- `RiskUWVaultUnsealed` (Vault sealed)

---

## Sprint 2: Tenant Self-Service — Design

### 2.1 Data Model

```sql
-- Tenant branding (new table)
CREATE TABLE tenant_branding (
    tenant_id uuid PRIMARY KEY REFERENCES tenant(id),
    logo_url text,
    primary_color varchar(7),      -- #hex
    secondary_color varchar(7),
    favicon_url text,
    company_name varchar(120),
    support_email varchar(255),
    updated_at timestamptz DEFAULT now(),
    updated_by uuid REFERENCES uw_user(id)
);

-- API keys (new table)
CREATE TABLE api_key (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenant(id),
    name varchar(120) NOT NULL,
    key_hash varchar(255) NOT NULL,  -- bcrypt
    key_prefix varchar(12) NOT NULL, -- rk_live_abc123
    scopes text[] NOT NULL DEFAULT '{}', -- ['products:read', 'products:write', 'evaluations:write']
    expires_at timestamptz,
    last_used_at timestamptz,
    revoked_at timestamptz,
    created_by uuid REFERENCES uw_user(id),
    created_at timestamptz DEFAULT now()
);
CREATE INDEX idx_api_key_tenant ON api_key(tenant_id);

-- Tenant user invites (extend uw_user)
ALTER TABLE uw_user ADD COLUMN IF NOT EXISTS invited_at timestamptz;
ALTER TABLE uw_user ADD COLUMN IF NOT EXISTS invited_by uuid REFERENCES uw_user(id);
ALTER TABLE uw_user ADD COLUMN IF NOT EXISTS must_change_password boolean DEFAULT false;
```

### 2.2 API Endpoints

| Method | Path | Role | Description |
|--------|------|------|-------------|
| GET | `/tenant/branding` | admin | Get branding |
| PUT | `/tenant/branding` | admin | Update branding |
| GET | `/tenant/users` | admin | List tenant users |
| POST | `/tenant/users/invite` | admin | Invite user (email + role) |
| PUT | `/tenant/users/{id}/role` | admin | Change user role |
| DELETE | `/tenant/users/{id}` | admin | Remove user (soft delete) |
| GET | `/tenant/api-keys` | admin | List API keys (no secrets) |
| POST | `/tenant/api-keys` | admin | Create API key (returns secret once) |
| DELETE | `/tenant/api-keys/{id}` | admin | Revoke API key |
| GET | `/tenant/audit-log` | admin | Paginated audit log (tenant-scoped) |

### 2.3 Frontend: Tenant Admin Panel

**New Route:** `/tenant-admin` (lazy-loaded)
**Tabs:**
1. **Branding** — Logo upload, color pickers, preview
2. **Users** — Table with invite, role change, remove
3. **API Keys** — Create/list/revoke, copy secret once
4. **Audit Log** — Filterable table (date, user, action, entity)

**Components:**
- `TenantBrandingForm.tsx` — ColorPicker (AntD), ImageUpload
- `TenantUserTable.tsx` — Role Select, InviteModal
- `TenantApiKeyTable.tsx` — CreateModal (shows secret once), RevokeConfirm
- `TenantAuditLogTable.tsx` — DateRangePicker, ActionFilter, pagination

### 2.4 White-Label Injection

**Frontend:** `useTenantBranding` hook → CSS variables on `<html>`
```typescript
// Injected at app bootstrap
document.documentElement.style.setProperty('--brand-primary', '#00d4aa');
document.documentElement.style.setProperty('--brand-secondary', '#1e293b');
document.documentElement.style.setProperty('--brand-logo', 'url(...)');
```

**Email Templates:** Use branding variables (handled in notification service)

---

## Sprint 3: Product Versioning — Design

### 3.1 Data Model

```sql
-- Product version snapshots (new table)
CREATE TABLE product_version (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenant(id),
    product_code varchar(20) NOT NULL,
    version_number int NOT NULL,  -- 1, 2, 3... per product
    snapshot jsonb NOT NULL,      -- Full product config at that point
    changed_by uuid REFERENCES uw_user(id),
    change_reason text,           -- Required for audit
    created_at timestamptz DEFAULT now(),
    UNIQUE (tenant_id, product_code, version_number)
);
CREATE INDEX idx_product_version_lookup ON product_version(tenant_id, product_code);

-- Version audit (extends existing audit)
-- Already covered by CONFIG event_type in audit_log, but add version_number to entity_ref
```

### 3.2 Snapshot Trigger

**Where:** `backend/routers/products.py` → `update_product()` and `create_product()`
**When:** After successful commit
**What:** Serialize full product row + related (rules, thresholds, build table, formulas) → JSONB

```python
async def create_product_snapshot(conn, tenant_id, product_code, changed_by, reason):
    # Fetch full product graph
    product = await get_full_product_graph(conn, tenant_id, product_code)
    # Get next version number
    version = await get_next_version(conn, tenant_id, product_code)
    # Insert
    await conn.execute("""
        INSERT INTO product_version (tenant_id, product_code, version_number, snapshot, changed_by, change_reason)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (tenant_id, product_code, version, json.dumps(product), changed_by, reason))
```

### 3.3 API Endpoints

| Method | Path | Role | Description |
|--------|------|------|-------------|
| GET | `/products/{code}/versions` | admin | List versions (number, date, author, reason) |
| GET | `/products/{code}/versions/{version}` | admin | Get full snapshot |
| GET | `/products/{code}/versions/diff?from={v1}&to={v2}` | admin | Field-level diff |
| POST | `/products/{code}/versions/{version}/rollback` | admin | Rollback to version (creates new version) |

### 3.4 Frontend: Version History Panel

**Location:** New tab in `ProductConfigPage.tsx` → "Versions"
**Components:**
- `ProductVersionList.tsx` — Table: version, date, author, reason, actions
- `ProductVersionDiff.tsx` — Side-by-side diff (JSON view + field cards)
- `RollbackConfirmModal.tsx` — Shows diff, requires reason, creates new version

**Diff Algorithm:** Deep object comparison → array of `{field, old, new, type: 'added'|'removed'|'changed'}`
- Nested objects: dot notation (e.g., `thresholds.stp_threshold`)
- Arrays: show as added/removed items

### 3.5 Rollback Behavior

1. User selects version N → clicks Rollback
2. Modal shows diff (current vs version N)
3. User enters reason → confirms
4. System:
   - Creates new version N+1 with version N's snapshot
   - Applies all config to product + related tables
   - Logs audit event with `entity_ref: "product_code:vN→vN+1 (rollback)"`
5. UI refreshes to show new version

---

## Cross-Cutting Decisions (My Calls)

| Decision | Rationale |
|----------|-----------|
| Loki/Tempo single-binary mode (dev) | Simpler ops, no cluster complexity |
| SLO targets: 99.9% avail, 500ms p99 | Industry standard for B2B SaaS |
| API key scopes as string array | Flexible, no new tables |
| Version snapshots = full JSONB | Simpler than event sourcing, fast reads |
| Rollback creates new version | Immutable history, audit trail preserved |
| Tenant branding via CSS variables | No rebuild, instant preview |
| Runbooks as Markdown in repo | Versioned, reviewable, GitOps-friendly |
| **Deprecate `tenant.branding` jsonb & `tenant.api_key_hash`** | Normalize to new `tenant_branding` and `api_key` tables; avoids duplication |
| **API key auth: separate middleware in `deps.py`** | Check `Authorization: Bearer rk_live_*` prefix, validate against `api_key.key_hash`, set tenant/user. Keep JWT flow for UI sessions. |
| **Snapshot creation uses `_product_owned()` guard** | All child table queries in `get_full_product_graph()` must include `tenant_id` filter via JOIN to `products` table. |
| **Rollback: new internal service `rollback_product_version()`** | Wraps all table updates (product, rules, thresholds, build_table, formulas) in single transaction. Reuses existing upsert patterns from `products.py`. |
| **Custom Prometheus metrics in shared `metrics.py`** | Register extraction/queue counters & histograms; imported by `telemetry.py` for `/metrics` endpoint. |
| **Branding CSS vars prefixed `--brand-`** | No conflict with theme system `--alpha-XX` vars. `theme.ts` falls back to branding vars when set. Email templates access via backend service method. |
| **Version GC: keep last 100, cron job deletes older** | Simple retention policy. `product_version` table gets `deleted_at` soft-delete column for safety. |

---

## Open Questions (Theirs) — **ANSWERED**

1. **Sprint 1:** Do you want alert notifications wired to Slack/email now, or just runbooks in Grafana?
   → **Decision:** Just runbooks in Grafana (Markdown in repo). No Alertmanager/Slack/email for MVP.

2. **Sprint 2:** Should API keys support rotation (generate new, revoke old) in V1?
   → **Decision:** No rotation in V1. Simple create/revoke only. Rotation can be added later.

3. **Sprint 2:** Is "invite user by email" sufficient, or do you need bulk CSV import?
   → **Decision:** Single invite by email is sufficient. Bulk CSV import deferred.

4. **Sprint 3:** Should version diff show related tables (rules, thresholds) or just core product fields?
   → **Decision:** Full diff — all related tables (rules, thresholds, build table, formulas, uw_scales). Requires `get_full_product_graph()`.

5. **Sprint 3:** Max versions per product before GC? (Default: 100)
   → **Decision:** Keep last 100 versions. Add cron job for GC (delete older versions).

---

## Builder Check Findings (2026-11-19)

**Overall:** Feasible ✅ — All three sprints are technically achievable with existing stack patterns.

### Blockers (Must Fix Before Sprint 1)
| Area | Issue | Resolution |
|------|-------|------------|
| Sprint 1 | No Loki/Promtail/Tempo in docker-compose.yml; port allocation vs DNB stack | Reserve ports: 3100 (Loki), 9095 (Promtail), 4317/4318 (Tempo OTLP). Add services to docker-compose.yml. |
| Sprint 1 | `OTEL_EXPORTER_OTLP_ENDPOINT` not set in fastapi service; no structured JSON logging + Promtail config | Add env var to fastapi service. Add JSON logging middleware. Create `monitoring/promtail/config.yml`. |

### Major Issues (Address in Sprint Implementation)
| Area | Issue | Resolution |
|------|-------|------------|
| Sprint 2 | `tenant.branding` jsonb & `tenant.api_key_hash` duplicate new tables | Deprecate old columns in migration; normalize to `tenant_branding` / `api_key` tables with RLS (follow V070 pattern). |
| Sprint 2 | API key auth must integrate with existing JWT flow in `deps.py` | Add middleware checking `Authorization: Bearer rk_live_*` prefix; validate bcrypt hash; set tenant/user context. JWT unchanged for UI. |
| Sprint 3 | `product_rules`, `thresholds`, `build_table` lack `tenant_id`; snapshot needs tenant filtering | Use `_product_owned()` guard in `get_full_product_graph()`. All child queries JOIN `products` for `tenant_id`. Future migration adds `tenant_id` to child tables. |
| Sprint 3 | Rollback needs transactional multi-table upsert (doesn't exist) | Create `rollback_product_version(tenant_id, product_code, target_version)` service wrapping all table updates in single transaction. |

### Minor Issues (My Calls — Settled Above)
| Area | Issue | Resolution (in Cross-Cutting Decisions) |
|------|-------|------------------------------------------|
| Sprint 1 | SLO dashboard metrics need custom counters/histograms | Add to shared `metrics.py`; register in `telemetry.py`. |
| Sprint 2 | Branding CSS vars conflict with theme `--alpha-XX` vars | Prefix `--brand-`; `theme.ts` falls back. Email templates via backend service. |
| Sprint 3 | Diff needs full product graph (8 tabs in ProductConfigPage) | Create `get_full_product_graph()` aggregating all child tables. |

---

## Next Steps

1. ✅ Design reviewed — open questions answered
2. ✅ Builder-check completed — findings documented above
3. ✅ Sprint 1: Observability Hardening — COMPLETED (commit 04c9d1e)
4. ✅ Sprint 2: Tenant Self-Service — COMPLETED (commit f8e488b)
5. ✅ Sprint 3: Product Versioning — COMPLETED (commits 972231a, dea67c5, 598b4ae, 0fac274)
6. → **All three sprints complete** — Ready for POC demo flow