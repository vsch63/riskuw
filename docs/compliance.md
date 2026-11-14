# RiskUW Compliance Guide

This document describes the compliance controls that make RiskUW audit-ready.
It covers the three pillars of the compliance cluster:

1. **PII redaction** in logs (policy + how it works)
2. **Tamper-evident audit chain** (hash-linked, append-only ledger)
3. **AppRole secret rotation** (operational hygiene)

Related reading: `docs/security.md` (Vault setup, rate limiting, prod config
guards), `docs/backup-restore.md` (restore re-chains the audit ledger),
`docs/README.md` (index).

---

## 1. PII redaction in structured logs

### Policy
- **We never log request bodies.** Routes log entity ids, event types, and
  outcomes — never the payload. If a field must surface in a log line, copy it
  into an explicitly-named, allowed key.
- Every structured log line passes through the `redact_pii` structlog processor
  (`backend/services/redaction.py`) *before* anything lands on disk/stdout.
- **Never log passwords, tokens, API keys, or authorization headers** in any
  form. These keys are hard-masked wholesale.

### What the processor masks
- **Key-based redaction**: any value under a key whose lowercased name contains a
  PII fragment (`email`, `phone`, `aadhaar`, `pan`, `account_no`, `card_no`,
  `cvv`, `password`, `token`, `secret`, `api_key`, `dob`, `mother_name`, …)
  becomes `[REDACTED]`.
- **Value-based regex masking** — catches PII even when it doesn't sit under a
  PII key:
  - Emails → `***@domain` (domain kept for ops triage)
  - Indian PAN → `[PAN:***]`
  - Aadhaar → `[AADHAAR:***]`
  - Indian mobile numbers → `[PHONE:***]`
- **Raw-value keys** (`password`, `token`, `secret`, `authorization`) are
  always redacted outright, regardless of surrounding context.

### How to extend
Add new fragments to `_PII_KEY_FRAGMENTS` or new regexes to `_PII_PATTERNS` in
`backend/services/redaction.py`. Keep the two lists in sync with the fields the
platform actually stores.

### Testing
The processor is unit-testable in isolation:

```bash
cd backend
python - <<'PY'
from services.redaction import redact_pii
logger = method = None
evt = {"event_type": "DECISION_MADE", "email": "a@b.io",
       "mobile": "+91 98765 43210", "pan": "ABCDE1234F",
       "note": "contact a@b.io or 9876543210"}
print(redact_pii(logger, "info", evt))
PY
```

---

## 2. Tamper-evident audit chain

Migration `migrations/V051__audit_trail_integrity.sql` turns the `audit_trail`
table into a hash-linked, append-only ledger.

### How it works
- Every row carries:
  - `prev_hash` — the `row_hash` of the previously inserted row, and
  - `row_hash` = `sha256('auditv1|' || prev_hash || '|' || <canonical row>)`.
- A `BEFORE INSERT` trigger computes both fields, serialized by a transaction
  advisory lock so concurrent writes still form a strict linear chain.
- An append-only trigger **rejects** `UPDATE`/`DELETE` on `audit_trail`.
  Config/DB changes that need to touch audit rows are handled by backup/restore
  (restore rewrites the whole ledger, and every such restore is itself
  recorded in the backup logs).

### Verify integrity
Recommended: run this periodically (cron) and after every restore/backup drill.

```bash
# against the database (AUDIT_TRAIL_VERIFY_URL or DATABASE_URL)
DATABASE_URL=postgresql://... python3 scripts/admin/verify_audit_chain.py
```

Or from the API (admin/super_admin only):

```bash
curl -H "Authorization: Bearer <token>" \
     https://riskuw.online/audit/integrity
# → {"total": 1234, "valid": 1234, "invalid": 0, "ok": true}
```

The verifier recomputes hashes with the **same** Postgres SQL function the
trigger used (`riskuw_audit_hash`) — no cross-language drift.

A **breach** exit code (`1`) indicates tampering, a manual edit to the table,
or a partially-applied restore. Investigate via the mismatch rows the verifier
prints, then recover from backups and re-apply the migration.

---

## 3. AppRole secret rotation

Vault AppRole `riskuw-app` gives the application a role_id + secret_id to
authenticate against Vault. Rotate the secret on a schedule (or after a
suspected leak).

### Rotate (one-shot)
```bash
make vault-rotate
```

What it does:
1. Issues a brand-new `secret_id` for role `riskuw-app`.
2. Destroys the old secret accessors (unless `KEEP_OLD=true`), so a leaked
   secret can no longer authenticate.
3. Writes the new credential to `/vault/file/approle.env` inside the vault
   container (permissions `600`).

### Then update the app (manual, on the app host)
```bash
docker compose exec vault cat /vault/file/approle.env       # view new secret
sed -i "s|^VAULT_SECRET_ID=.*|VAULT_SECRET_ID=<new>|" /opt/riskuw/.env
docker compose restart fastapi worker
```

> Rotating only issues a new secret — the running app keeps the old one until
> you update `.env` and restart. Plan for a brief credential rollout.

### Rotation cadence
SaaS guidance and most compliance frameworks (ISO 27001 A.9.2.1 area) expect
periodic secret rotation. The Makefile target is manual; wire it into your own
cron/scheduler on whatever cadence your compliance posture requires (e.g.:
rotate every 90 days; immediately on suspected exposure).