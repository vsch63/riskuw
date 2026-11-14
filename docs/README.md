# RiskUW — Operations & Compliance Docs

One place for the runbooks that keep RiskUW running as an enterprise system.
Read order: pick what you're about to do.

| Doc | Covers | When to read it |
| --- | ------ | --------------- |
| **[RiskUW Product Brief](product-brief/RiskUW-Product-Brief.md)** ([PDF](product-brief/RiskUW-Product-Brief.pdf), [Word](product-brief/RiskUW-Product-Brief.docx)) | Concise external feature overview, maturity and proposed evaluation | For prospective customers, partners and technical reviewers |
| **[Forwarding note](product-brief/Forwarding-Note.md)** | Recipient-neutral email for sharing the product brief | When routing the external brief |
| **[Sales kit](sales/README.md)** | 90-day acquisition plan, pilot offer, prospect shortlist, outreach and demo scripts | When pursuing a design partner or channel |
| **[development-roadmap.md](development-roadmap.md)** | Internal development priorities and code-backed feature inventory | To prioritise development; not an external attachment |
| **[pilot-readiness.md](pilot-readiness.md)** | Synthetic/shadow pilot gates, integration status, metrics and known release blockers | Before presenting readiness or starting a pilot |
| **[pilot-validation.md](pilot-validation.md)** | Actual hardening checks, safe test commands, compatibility changes and resume point | To validate or continue the local implementation |
| **[config-reference.md](config-reference.md)** | Every env var, layers, client-env checklist, secret generation | Before any new deployment — especially a client environment |
| **[backup-restore.md](backup-restore.md)** | Daily backups, S3 off-site, restore drill, real DR | Before touching backups or doing disaster recovery |
| **[slos.md](slos.md)** | SLOs, Grafana alert rules, response playbooks | When an alert fires, or when changing observability |
| **[compliance.md](compliance.md)** | PII redaction in logs, audit-chain integrity, secret rotation | For audits, log review, or rotating AppRole secrets |
| **[security.md](security.md)** | Vault/AppRole, rate limiting, prod config guards, vuln scanning | On setup, secret rotation, or a security review |
| **[observability.md](observability.md)** | Metrics, traces, logs, Sentry — how the telemetry stack works | When debugging or wiring a new monitor |
| **[ci-cd.md](ci-cd.md)** | GitHub Actions pipeline, nightly scans, local test recipes, deploy | When shipping a change or setting up CI |

Related non-docs: `README.md` (bare-metal quickstart), `DOCKER_DEPLOY.md`
(Docker host migrations & day-to-day ops).

---

## Short answers

- **"Is it backed up?"** → `make backup` runs daily via `backup-cron`; verify
  the newest one restores with `make restore-drill` (monthly). See
  `backup-restore.md`.
- **"Is logging safe?"** → structlog JSON with built-in PII redaction; request
  bodies are never logged. See `compliance.md` §1.
- **"Can anyone tamper with audit rows?"** → audit_trail is append-only and
  hash-chained (V051); verify with `make audit-verify` or `GET /audit/integrity`.
- **"Where do secrets live?"** → Vault server + AppRole, `make vault-bootstrap`;
  rotate with `make vault-rotate`. See `security.md`.
- **"Why is the :9091 Prometheus / :3004 Grafana?"** → DNB owns 9090/3000/3001;
  RiskUW deliberately uses the next ports. See `observability.md` and
  `DOCKER_DEPLOY.md`.
- **"Are we failing CI?"** → `lint`/`test`/`vulnerability-scan`/`docker-build`
  on every push; nightly `security-scan.yml`. See `ci-cd.md`.

---

## Quick reference cards

```bash
# sanity / health
make status            # systemd api status + /health
docker compose ps      # all containers

# backups (daily + restore drill)
make backup            # manual pg_dump → backups/
make restore-drill     # newest backup → throwaway DB → verify → drop

# secrets
make vault-bootstrap   # provision KV v2 + AppRole (once)
make vault-rotate      # new secret_id, old accessors destroyed

# compliance / audit
make audit-verify      # hash-chain integrity check (exit 1 on breach)

# observability
curl 127.0.0.1:8001/metrics   # prometheus text format
open  http://127.0.0.1:3004   # grafana (admin / GRAFANA_ADMIN_PASSWORD)

# image a change ships
make lint test ci-test && make deploy
```
