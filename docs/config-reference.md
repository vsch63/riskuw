# RiskUW — Configuration Reference

The single source of truth for every environment variable that shapes a RiskUW
deployment. **Read this first when standing up a new server or a client
environment.** Related: `docs/security.md` (Vault/guards), `docs/ci-cd.md`
(deploy steps), `docs/backup-restore.md` (backup vars).

---

## 1. How configuration reaches the app

Four layers. Nothing else. A value from a higher layer wins over a lower one.

| # | Layer | How it works |
|---|-------|--------------|
| 1 | **Vault KV v2** | **REQUIRED in production.** `VAULT_ADDR` must be set and Vault reachable. Secret values (`JWT_SECRET`, `SMTP_PASSWORD`, `DB_PASSWORD`, `ANTHROPIC_API_KEY`) are looked up under `{ENVIRONMENT}/...` and **overlay** the settings below. The app refuses to start if Vault is unavailable. |
| 2 | **`.env` (via `env_file`)** | The file `/opt/riskuw/.env` is copied to both `fastapi` and `worker` containers. This is the primary config file. `chmod 600 .env`. |
| 3 | **`docker-compose.yml` interpolation** | A handful of vars are interpolated by compose itself: some fall back (``${VAR:-default}``), two **fail hard** (``${VAR:?...}``) if missing. |
| 4 | **Build args** | Only `VITE_API_BASE` — baked into the frontend image at build time. |

Startup guards you can rely on:

- `docker compose up` **refuses to start / or the container exits** if
  `JWT_SECRET`, `VAULT_TOKEN`, or `GRAFANA_ADMIN_PASSWORD` is unset (compose ``${VAR:?...}``).
- In production, `validate_production_config()` (in `backend/config.py`) **fails
  fast** if `JWT_SECRET`/`VAULT_TOKEN` are still placeholder values.
- **`_validate_vault()` runs at import time** (in `backend/config.py`) and raises
  `RuntimeError` if Vault is not configured and accessible — this is mandatory,
  not optional.

Reference file: `backend/config.py` is the single source of truth — its
`Settings` class defines every app-level variable and its default. If this doc
and the code ever disagree, the code wins.

---

## 2. Environment variables

Legend — **Req**: ● = go-live requirement, ◐ = set for a real deployment, ○ =
optional / sensible default. **Compose-built**: compose overrides/interpolates
this itself, so the value in `.env` may matter less than the compose line.

### Database

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `DB_HOST` | ● | `postgres` | Service name of the postgres container. Keep `postgres` in `.env` for compose. |
| `DB_PORT` | ○ | `5432` | **Container-internal** port. Host access is `localhost:5433` (compose host mapping `5433:5432`) — DNB owns 5432 on the host. |
| `DB_NAME` | ● | `uw_platform` | Database name. |
| `DB_USER` | ● | `uw_user` | Database role. |
| `DB_PASSWORD` | ● | *(placeholder)* | Strong password. STRONG password — this authenticates the app. |
| `DATABASE_URL` | ● | derived from the above | Full DSN. Compose **re-builds it** for fastapi/worker from `DB_USER`/`DB_PASSWORD`/`DB_NAME`, so keep those three consistent with it. |
| `DB_POOL_MIN` / `DB_POOL_MAX` | ○ | `2` / `10` | SQLAlchemy pool sizes. Raise `DB_POOL_MAX` if under sustained load. |
| `DB_POOL_MAX_TEST` | ○ | `50` | Test-suite only; ignore in production. |

### Redis

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `REDIS_URL` | ● | `redis://redis:6379/0` | Shared rate limiter + cache. Compose sets this for the app containers; the host mapping is `6380:6379`. |

### JWT / auth

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `JWT_SECRET` | ● | *(none — compose fails if unset)* | HS256 signing secret, ≥ 32 bytes (64 hex chars). Generate per deployment — see §4. **Never reuse across clients.** |
| `JWT_ALGORITHM` | ○ | `HS256` | Leave as-is. |
| `JWT_EXPIRE_MINUTES` | ○ | `480` | Token lifetime (minutes). |
| `MFA_ENFORCED` | ◐ | `false` (code default) / `false` (compose default) | `true` ⇒ privileged roles (admin, super_admin, underwriter, senior_underwriter, agent) must have TOTP enrolled to log in. **Production should set `true` explicitly in `.env`.** |

### Platform

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `ENVIRONMENT` | ● | `development` (code) / `production` (compose default) | Set `production` for client deploys — turns on the placeholder fail-fast guard. |
| `PLATFORM_NAME` | ○ | `RiskUW` | Branding shown in UI/emails. |
| `API_BASE` | ◐ | `http://localhost:8000` | **Public** API base URL — set to the client domain. |
| `LOG_LEVEL` | ○ | `INFO` | `DEBUG` for troubleshooting. |
| `LOG_FORMAT` | ○ | `json` | `json` (default) or `console`. JSON feeds the PII-redacting pipeline. |
| `DEFAULT_TENANT_ID` | ◐ | *(placeholder uuid)* | UUID of the initial/default tenant. Generate one with `uuidgen`. |
| `OLLAMA_HOST` | ◐ | `http://dnb_ollama:11434` | AI-engine host on the shared **DNB** network. **Only valid when DNB is co-located.** On a standalone client box see §3.5. |
| `MEDICAL_DOCUMENT_MODEL` | ○ | `claude-sonnet-4-20250514` | Claude model used only for schema-constrained medical information extraction. |
| `MEDICAL_DOCUMENT_STORAGE_DIR` | ◐ | `var/medical_documents` | Encrypted original-document storage path. Persist it across container restarts. |
| `MEDICAL_DOCUMENT_ENCRYPTION_KEY` | ◐ | *(derived from JWT in local development)* | Dedicated Fernet key for medical document bytes; store through Vault in production. |
| `MEDICAL_DOCUMENT_MAX_BYTES` | ○ | `10485760` | Maximum medical document size. |

### Frontend (build-time)

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `VITE_API_BASE` | ○ | `/api` (compose build arg) | API prefix baked into the React bundle. Compose passes `/api`, which nginx proxies to the backend — keep it unless the frontend calls a different origin. |

### Vault / secrets (REQUIRED in production)

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `VAULT_ADDR` | ● | `http://vault:8200` | **Must be set** — enables Vault-backed secrets. The app will not start without a reachable Vault. |
| `VAULT_TOKEN` | ● | — | Root/approle token. **`dev-root-token` is refused in production.** Compose fails if unset (``${VAULT_TOKEN:?...}``). |
| `VAULT_ROLE_ID` / `VAULT_SECRET_ID` | ◐ | — | AppRole credentials (preferred for apps). Rotate with `make vault-rotate` (`docs/security.md` §3). |
| `MEDICAL_DOCUMENT_ENCRYPTION_KEY` | ◐ | — | Vault key path `{ENVIRONMENT}/medical_document_encryption_key`; dedicated Fernet key for medical-document bytes. |
| `VAULT_KV_MOUNT` / `VAULT_KV_PATH_PREFIX` | ○ | `secret` / `riskuw` | KV v2 mount and path prefix. Only relevant with Vault. |

### SMTP (email)

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `SMTP_HOST` / `SMTP_PORT` | ◐ | `smtp.gmail.com` / `587` | Change to the client's mail relay. |
| `SMTP_USER` | ◐ | — | Auth user. |
| `SMTP_PASSWORD` | ● | *(placeholder)* | Auth password — resolves from Vault when configured. |
| `SMTP_TLS` | ○ | `true` | STARTTLS. |
| `SMTP_FROM` | ◐ | `noreply@riskuw.online` | Sender address — set to the client domain. |

### AI / Anthropic

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `ANTHROPIC_API_KEY` | ● | *(placeholder `sk-ant-…`)* | Resolves from Vault first (`{env}/anthropic_api_key`). Needed for AI-backed features. |
| `AI_ENGINE_URL` / `AI_ENGINE_MODE` | ○ | `http://localhost:8001` / `xgboost` | **Not referenced by the current backend code** — kept for an external AI engine. Safe to leave blank. |

### Observability

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `SENTRY_DSN` | ○ | *(blank = disabled)* | Error tracking. `SENTRY_ENVIRONMENT`, `SENTRY_TRACES_SAMPLE_RATE` (0.1), `SENTRY_PROFILES_SAMPLE_RATE` (0.1). |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | ◐ | `http://tempo:4318/v1/traces` | OTLP/HTTP traces collector (Tempo in dev). `OTEL_SERVICE_NAME`, `OTEL_SAMPLING_RATE` (1.0). |
| `PROMETHEUS_ENABLED` | ○ | `true` | `false` only in air-gapped deploys. Feed `/metrics` on `:8001`. |
| `LOKI_URL` | ◐ | `http://loki:3100` | Loki log aggregation endpoint. Used by Grafana datasource. |
| `TEMPO_URL` | ◐ | `http://tempo:3200` | Tempo trace storage endpoint. Used by Grafana datasource. |
| `LOG_RETENTION_DAYS` | ○ | `30` | Loki log retention (dev). Prod: 365. |
| `TRACE_RETENTION_DAYS` | ○ | `7` | Tempo trace retention (dev). Prod: 90. |

### Grafana

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `GRAFANA_ADMIN_USER` | ○ | `admin` | Grafana login. |
| `GRAFANA_ADMIN_PASSWORD` | ● | *(none — compose fails if unset)* | Grafana login. Distinct from DB/JWT. |
| `GRAFANA_ROOT_URL` | ◐ | `https://riskuw.online/grafana` | Public URL of the Grafana route — set to the client domain. |

### Alerting

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `ALERT_WEBHOOK_URL` | ○ | *(blank = no alerts)* | POST endpoint for backup failure + the Grafana `ops-webhook` contact point. Slack/Teams/Opsgenie webhook URL. |
| `NOTIFY_ON_SUCCESS` | ○ | `false` | `true` also alerts after every good backup. |

### Backups

| Variable | Req | Default | Purpose |
|----------|-----|---------|---------|
| `BACKUP_SCHEDULE` | ○ | `0 2 * * *` | Cron for the daily pg_dump. |
| `BACKUP_RETENTION_DAYS` | ○ | `14` | On-disk retention. |
| `S3_BUCKET` (script-level) | ○ | *(unset)* | Off-site upload target — not in `.env` by default; set it to enable 3-2-1 (`docs/backup-restore.md` §2). |

---

## 3. Client-environment checklist

Standing up a brand-new client box:

### 3.1 Create the config file

```bash
cd /opt/riskuw
cp .env.docker .env
chmod 600 .env
```

### 3.2 Replace every placeholder — generate real secrets

| Variable | Generate with |
|----------|---------------|
| `DB_PASSWORD` | `openssl rand -base64 24` |
| `JWT_SECRET` | `python3 -c "import secrets; print(secrets.token_hex(32))"` |
| `GRAFANA_ADMIN_PASSWORD` | `openssl rand -base64 18` |
| `SMTP_PASSWORD` | the client's actual mail-relay credential |
| `ANTHROPIC_API_KEY` | a real key scoped to the client |

**Never reuse a `JWT_SECRET` or `DB_PASSWORD` across two deployments.**

### 3.3 Set the client's identity

- `ENVIRONMENT=production`, `MFA_ENFORCED=true` (set explicitly in `.env` for production).
- `API_BASE=<client domain>`, `SMTP_FROM` on the client's domain, `GRAFANA_ROOT_URL=<client domain>/grafana`.
- `DEFAULT_TENANT_ID=$(uuidgen)`.
- Set `SENTRY_DSN` / `OTEL_EXPORTER_OTLP_ENDPOINT` if the client has a telemetry receiver; leave blank otherwise.

### 3.4 Vault (REQUIRED — no fallback mode)

Vault is **mandatory** in production. The application will not start without a reachable Vault instance.

```bash
# 1. Start Vault (part of docker-compose.yml)
docker compose up -d vault

# 2. Bootstrap Vault once (creates KV mount, policies, AppRole)
make vault-bootstrap

# 3. Put the returned VAULT_ROLE_ID / VAULT_SECRET_ID in .env
# 4. Store secrets in Vault:
make vault-store-secrets
```

> **Note:** The "plain `.env` secrets" mode (leaving `VAULT_ADDR` blank) is **not supported** in production. The `_validate_vault()` function in `backend/config.py` runs at import time and raises `RuntimeError` if Vault is unavailable. This is a hard requirement for production deployments.

### 3.5 DNB co-location (important)

`docker-compose.yml` attaches `fastapi` to an **external `dnb_default` network**
and points `OLLAMA_HOST` at `dnb_ollama:11434`. On a **standalone client box
without DNB**, pick one:

```bash
# Option A — keep a placeholder network so compose brings up cleanly (AI calls will fail until an AI engine exists)
docker network create dnb_default

# Option B — remove the DNB dependency from the stack (edit docker-compose.yml):
#   1. delete the `- dnb_default` line under fastapi.networks
#   2. delete the external `dnb_default:` block under top-level networks
#   3. point OLLAMA_HOST at a reachable AI service (or remove AI features)
```

`docker compose config` (below) validates this before you `up`.

### 3.6 Preflight before you hand over

```bash
cd /opt/riskuw
docker compose config          # compose interpolates & validates ${VAR:?...} guards → must exit 0
make migrate                   # apply migrations/V*.sql in order
make audit-verify              # audit chain intact (exit 1 = breach)
make restore-drill             # prove backups restore
make backup                    # prove a backup succeeds
curl -fsS http://localhost:8001/health    # app health
curl -fsS http://localhost:3002/          # frontend
```

Then run the deploy (`make deploy` — `docs/ci-cd.md` §3).

### 3.7 Client go-live pass

- [ ] `.env` has **no** `CHANGE_THIS*` / `sk-ant-CHANGE_THIS` / `dev-root-token`
      values (the prod guard will refuse them anyway — check *instead of*
      waiting for the guard).
- [ ] `JWT_SECRET`, `DB_PASSWORD`, `GRAFANA_ADMIN_PASSWORD` differ per client.
- [ ] `ENVIRONMENT=production`, `MFA_ENFORCED=true` (explicitly set in `.env`).
- [ ] `VAULT_ADDR`, `VAULT_ROLE_ID`, `VAULT_SECRET_ID` configured and Vault reachable.
- [ ] Domain / SMTP / Grafana URL reflect the client, not `riskuw.online`.
- [ ] `ALERT_WEBHOOK_URL` set so backup failures page someone.
- [ ] `docker compose config` exits 0; `/health` green; `make restore-drill` PASSED.
- [ ] `.env` is `chmod 600` and never committed (it is `.gitignore`'d).
- [ ] A backup exists and one manual restore-drill has been executed.

---

## 4. Secret-generation quick reference

```bash
JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
DB_PASSWORD=$(openssl rand -base64 24 | tr -d '/+=' | cut -c1-24)
GRAFANA_ADMIN_PASSWORD=$(openssl rand -base64 18 | tr -d '/+=' | cut -c1-18)
DEFAULT_TENANT_ID=$(uuidgen)
```

---

## 5. Port reference (host mappings)

| Service | Container Port | Host Port | Notes |
|---------|---------------|-----------|-------|
| Frontend (nginx) | 80 | 3002 | Main UI entry point |
| FastAPI | 8000 | 8001 | Backend API |
| PostgreSQL | 5432 | 5433 | DNB owns 5432 on host |
| Redis | 6379 | 6380 | DNB owns 6379 on host |
| Vault | 8200 | 8200 | HashiCorp Vault |
| Prometheus | 9090 | 9091 | DNB owns 9090 on host |
| Grafana | 3000 | 3004 | DNB owns 3000/3001 on host |
| Loki | 3100 | 3100 | Log aggregation |
| Promtail | 9080 | 9095 | Log shipper |
| Tempo (OTLP HTTP) | 4318 | 4318 | Distributed tracing |
| Tempo (OTLP gRPC) | 4319 | 4319 | Distributed tracing |
| Tempo (HTTP) | 3200 | 3200 | Tempo query API |

> **All RiskUW ports are chosen to avoid conflicts with the DNB stack.**
> DNB owns: 80, 443, 3000, 3001, 5432, 6379, 8000, 9000-9001, 9090, 11434
> RiskUW uses: 3002, 5433, 6380, 8001, 9091, 3004, 3100, 9095, 4318, 4319, 3200, 8200, 8201