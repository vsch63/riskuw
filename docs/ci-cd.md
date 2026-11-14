# RiskUW — CI/CD, Testing & Deployment

The delivery pipeline: what GitHub Actions runs on every push, the nightly
security scan, local test recipes, and how a change ships to production.

---

## 1. GitHub Actions workflows

`.github/workflows/` contains two workflows.

### `ci.yml` — on every push / PR to `main`

| Job | Runs | Blocks merge if… |
| --- | ---- | ---------------- |
| `lint` | `ruff check` (backend) + `tsc --noEmit` (frontend) | any lint/type error |
| `test` | backend `pytest` suite | any test failure |
| `vulnerability-scan` | `trivy fs` (HIGH/CRITICAL repo-wide) + `pip-audit` | HIGH/CRITICAL finding |
| `docker-build` | builds backend + frontend images | image build fails |
| `docker-scan` | `trivy image` on the freshly built images | HIGH/CRITICAL in the image |

Artifacts: **SARIF** vulnerability reports are uploaded so GitHub Code Scanning
can display them inline on the PR. Concurrency guard prevents parallel runs on
the same ref (fast-fail on a newer push).

### `security-scan.yml` — nightly + manual

- **Cron** `17 2 * * *` (and `workflow_dispatch` for on-demand runs).
- `pip-audit` for Python dependency CVEs.
- `trivy fs` at **MEDIUM+** severity (wider net than the push gate).
- Full report uploaded as **SARIF** to Code Scanning.

> Push gate = HIGH/CRITICAL only (keep the loop fast). Nightly = MEDIUM+, so a
> mid-severity issue can never slip past an off-cycle report.

---

## 2. Local test recipes (Makefile)

```bash
make test          # full backend suite (needs DB)
make test-unit     # unit tests, no DB required
make test-api      # API/client integration tests (needs DB)
make test-cov      # full suite + HTML/terminal coverage report
make lint          # ruff check
make typecheck     # mypy
make ci-test       # fresh throwaway DB riskuw_ci: migrate → seed → full suite
make schema-drift-audit  # dev DB schema vs migrations canonical
```

`make ci-test` mirrors CI exactly: it drops/recreates `riskuw_ci`, applies every
`migrations/V*.sql`, seeds, and runs the suite — the "am I green before I
push" check.

---

## 3. Deployment

There are two supported paths, both documented:

- **Docker Compose** — `deploy.sh` (`make deploy`) — the current production
  target (`DOCKER_DEPLOY.md`).
- **systemd** — `make deploy-be` / `deploy-fe` for the bare-metal path
  (`README.md`).

Deploy steps (Docker path):

```bash
make deploy            # pre-flight → build → up → health-check → port map
make deploy-be         # backend images only
make deploy-fe         # frontend only
```

`deploy.sh` runs a pre-flight (port conflicts, required env) before touching
anything, and fails fast with health-check confirmation after.

### Schema migrations in deployment

`make migrate` applies `migrations/V*.sql` in order to the configured DB.
**Always run migrations before deploy** so the new code and schema never
disagree:

```bash
make migrate && make deploy
```

After any `V*.sql` migration, run `make restore-drill` at least once
(`docs/backup-restore.md`) — and if the migration touched `audit_trail`
(V051+), verify the chain with `make audit-verify` (`docs/compliance.md`).

---

## 4. What ships, and what doesn't

- `.env` is `.gitignore`'d — only `.env.docker` (placeholders) is committed.
- Placeholder values in `.env.docker` (`CHANGE_THIS_*`, `sk-ant-CHANGE_THIS`)
  are intentionally unset-able; production startup refuses to run on them
  (`backend/config.py#validate_production_config`).
- Secrets are never baked into images: the app reads from Vault (AppRole) or
  `.env` at runtime — `docs/security.md` §1.

---

## 5. Rollback

Docker path (`DOCKER_DEPLOY.md` §Rollback): `docker compose down`, restart
bare-metal services, restore nginx config. For the compose target with images:

```bash
# recreate containers from the last-known-good image tag
docker compose up -d --force-recreate fastapi worker
```

Keep the last-known-good image tag handy for critical 500s; Sentry + Grafana
will tell you fast — `docs/slos.md` playbooks.