# RiskUW — Security & Secrets Management

Security posture for the RiskUW platform: where secrets live, how the app gets
them, how they rotate, and the rate limits that blunt abuse. Read
`docs/compliance.md` for PII handling in logs and the audit chain.

---

## 1. Secrets: HashiCorp Vault (production server mode)

Secrets are stored in a **Vault server container** (production server mode:
single unseal key persisted for auto-unseal, file storage, KV v2 engine) and
served to the app via **AppRole** auth. This is the "no secrets in the repo"
baseline: production values never appear in Docker images or git.

### Layout

| Component | Detail |
| --------- | ------ |
| Container  | `vault` (hashicorp/vault:1.17), ports **8200** (API) / **8201** (cluster) |
| Storage    | `riskuw_vault_data` volume at `/vault/file` (file storage backend) |
| Accessor   | `riskuw-vault` network alias; reachable by app as `http://vault:8200` |
| Bootstrap  | `make vault-bootstrap` (one-shot `vault-init` container) |
| Rotation   | `make vault-rotate` — new secret, old accessors destroyed |
| Credentials| written by bootstrap/rotate to `/vault/file/approle.env` (mode 600) |
| Unseal key | stored at `/vault/file/unseal-key` (mode 600, auto-unseal on boot) |

### Bootstrap

```bash
# 1. start vault (first boot auto-initializes + unseals from stored key)
docker compose up -d vault

# 2. provision KV v2 + AppRole role + least-privilege policy
make vault-bootstrap
```

`make vault-bootstrap`:
1. enables the KV v2 engine at `secret/`,
2. enables AppRole auth,
3. writes policy `riskuw-app` (read/list **only** on `secret/data/riskuw/*` and
   `secret/metadata/riskuw/*`),
4. creates role `riskuw-app` (`secret_id_ttl=0`, renewable, `token_max_ttl=24h`),
5. persists `VAULT_ROLE_ID` / `VAULT_SECRET_ID` to
   `/vault/file/approle.env` inside the container.

Then on the app host:

```bash
docker compose exec vault cat /vault/file/approle.env
# → VAULT_ROLE_ID=...
#   VAULT_SECRET_ID=...
# paste both into /opt/riskuw/.env, then:
docker compose restart fastapi worker
```

### How the app resolves secrets

The app reads `VAULT_ROLE_ID` + `VAULT_SECRET_ID` from `.env`, logs in to Vault
via AppRole to fetch a token, and reads secrets from
`secret/data/riskuw/<key>`. **Vault is REQUIRED in production** — the
`_validate_vault()` function in `backend/config.py` runs at import time and
raises `RuntimeError` if Vault is not configured and accessible. There is no
fallback to `.env` for production deployments.

Resolution order: **Vault → env var → default** (`backend/services/vault_client.py`),
but the app will not start without a reachable Vault in production environments.

### Rotating the AppRole secret

See `make vault-rotate` and `docs/compliance.md` §3. Brief untitled summary:
issues a **new** `secret_id`, destroys the old accessors (unless
`KEEP_OLD=true`), rewrites `/vault/file/approle.env` (mode 600). Then update
`.env` and restart `fastapi worker`.

---

## 2. Rate limiting (Redis-backed sliding window)

`backend/middleware/rate_limit.py` enforces per-client limits using Redis
sorted sets (sliding window — the same algorithm the old in-memory limiter
used, now shared across workers/containers). Headers: `Retry-After` and
`X-RateLimit-Remaining`.

- **Per-client RPM** with a hard daily quota; configured by API key / IP.
- **Fail-open to in-memory** if Redis is unreachable (a degraded mode logs a
  warning rather than dropping traffic).
- 429 responses are metric'd as `http_requests_total{status="429"}` and drive
  the `riskuw-429-burst` Grafana alert (see `docs/slos.md`).

---

## 3. Production config guards

`backend/config.py#validate_production_config()` runs at startup **before** the
app serves traffic. In `ENVIRONMENT=production` it refuses to boot if any
placeholder / empty value remains in critical settings (JWT secret, DB
password, SMTP, AI key). The compose file goes further — required env vars use
`${VAR:?Missing VAR ...}` so a missing value fails the deploy fast, not at
runtime:

- `JWT_SECRET` has no default in `docker-compose.yml` (must come from `.env`).
- `GRAFANA_ADMIN_PASSWORD` is required for the `grafana` service.
- `VAULT_TOKEN` / `VAULT_ROLE_ID` + `VAULT_SECRET_ID` are required by compose
  (``${VAULT_TOKEN:?...}`` fails the deploy if missing). AppRole is preferred
  for production; root token only for development.

---

## 4. Vulnerability scanning (CI)

Two CI jobs keep the supply chain clean (see `docs/ci-cd.md` for the full
pipeline):

| Trigger | Tool | Scope | Crit |
| ------- | ---- | ----- | ---- |
| push to main | Trivy `fs` | repo (backend + frontend) | HIGH/CRITICAL fails the build |
| push to main | Trivy on images | built backend/frontend images | HIGH/CRITICAL blocks merge |
| nightly + manual | Trivy (MEDIUM+) + `pip-audit` | full scan, SARIF report | shipped as a report + upload |

---

## 5. Checklist — "is production actually locked down?"

- [ ] `JWT_SECRET` is a 64-char random hex in `.env` (not the placeholder).
- [ ] `.env` is `chmod 600` and not in git.
- [ ] `VAULT_ROLE_ID` / `VAULT_SECRET_ID` in `.env` match `approle.env`.
- [ ] `GRAFANA_ADMIN_PASSWORD` set via env (no default).
- [ ] Redis reachable (rate limiter running in shared mode, not in-memory
      fallback — check logs for the fallback warning).
- [ ] `ALERT_WEBHOOK_URL` set so backup failures page.
- [ ] Trivy CI job green on the last `main` build.
- [ ] SoPs: read `docs/slos.md` response playbooks before an incident.