# Tier 1 Remaining Three: Secrets Management + SIEM Audit Trail + DPDP/IRDAI Enforcement

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the three remaining Tier 1 security/tenancy items to achieve enterprise-grade secrets management, immutable audit trail with SIEM export, and DPDP/IRDAI data-protection enforcement.

**Architecture:** Three independent but related subsystems:
1. **Secrets Management** — Require Vault for all secrets, remove `.env` fallback, add AppRole rotation, bootstrap script
2. **SIEM Audit Trail** — Enforce append-only on `audit_event`/`audit_trail`, add integrity hash chaining, build SIEM export API (JSON/CEF/LEEF)
3. **DPDP/IRDAI Enforcement** — Build retention job, erasure request execution, consent API, PII registry usage in queries

**Tech Stack:** PostgreSQL (triggers, partitions), hvac (Vault), FastAPI, existing `audit_service.py` patterns, `tenant_compliance_config` table

**Spec:** This plan implements the remaining items from `enterprise-roadmap.md` (Tier 1 — security & trust).

## Global Constraints

- All code must pass `make ci-test` (current: 141+ tests passing)
- Follow existing patterns: `services/` for business logic, `routers/` for HTTP, `migrations/` for schema
- RLS must remain enabled on all tenant tables
- Vault KV v2 at `secret/data/riskuw/` mount/prefix
- IRDAI mandatory retentions (7 years for IND) cannot be shortened by tenant
- DPDP erasure requests blocked if IRDAI mandatory retention applies

## Review Focus

| Input / Condition | Expected Behavior | Test Location |
|-------------------|-------------------|---------------|
| Vault unavailable at startup | FastAPI fails fast with clear error (no silent fallback to .env) | `test_config.py` |
| Audit log tampering attempt (direct SQL UPDATE) | Rejected by DB constraint / trigger | `test_audit_integrity.py` |
| SIEM export with 100k events | Completes < 30s, streams JSON/CEF/LEEF, resumable via cursor | `test_siem_export.py` |
| Erasure request for IND applicant with uw_decision | Status=BLOCKED_IRDAI, irdai_override=true | `test_erasure_irdai_block.py` |
| Retention job runs on tenant with extended retention | Honors tenant_compliance_config override (> mandatory minimum) | `test_retention_job.py` |

---

### Task 1: Require Vault at Startup — Remove .env Fallback

**Files:**
- Modify: `backend/vaultmgr/vault_client.py`
- Modify: `backend/config.py`
- Create: `tests/test_vault_required.py`

**Interfaces:**
- Consumes: `Settings` from `config.py`, `VAULT_ADDR`, `VAULT_TOKEN`/`VAULT_ROLE_ID`/`VAULT_SECRET_ID` env vars
- Produces: `VaultClient` that raises on init failure instead of silent fallback

- [ ] **Step 1: Write failing test for required Vault**

```python
# tests/test_vault_required.py
def test_vault_required_at_startup(monkeypatch):
    monkeypatch.delenv("VAULT_ADDR", raising=False)
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="Vault not configured"):
        from config import Settings
        Settings()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_vault_required.py::test_vault_required_at_startup -v`
Expected: FAIL (currently falls back silently)

- [ ] **Step 3: Modify `VaultClient._init_client` to raise on missing config**

In `backend/vaultmgr/vault_client.py:30-73`:
- Remove silent fallback logging
- Raise `RuntimeError("Vault not configured: VAULT_ADDR and auth required")` if no vault_addr or no auth
- Keep connection error handling (still falls back at read time for resilience)

- [ ] **Step 4: Modify `config.py` to validate Vault on Settings init**

In `backend/config.py`:
- After `Settings` model init, call `vault_client.get_vault_status()`
- If `not status["enabled"]`: raise `RuntimeError("Vault unavailable: ...")`

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_vault_required.py::test_vault_required_at_startup -v`
Expected: PASS

- [ ] **Step 6: Add test for successful Vault init**

```python
def test_vault_initializes_with_valid_config(monkeypatch):
    monkeypatch.setenv("VAULT_ADDR", "http://vault:8200")
    monkeypatch.setenv("VAULT_TOKEN", "dev-root-token")
    # Mock hvac client
    from config import Settings
    s = Settings()
    assert s.vault_enabled is True
```

- [ ] **Step 7: Commit**

```bash
git add backend/vaultmgr/vault_client.py backend/config.py tests/test_vault_required.py
git commit -m "feat: require Vault at startup, remove silent .env fallback"
```

---

### Task 2: AppRole Authentication + Token Rotation

**Files:**
- Create: `backend/vaultmgr/approle_rotation.py`
- Modify: `backend/vaultmgr/vault_client.py`
- Create: `scripts/vault/rotate_approle.py` (CLI script)
- Create: `tests/test_approle_rotation.py`

**Interfaces:**
- Consumes: `VAULT_ROLE_ID`, `VAULT_SECRET_ID`, Vault AppRole auth endpoint
- Produces: Auto-rotating token via background task; CLI for manual rotation

- [ ] **Step 1: Write failing test for AppRole login**

```python
# tests/test_approle_rotation.py
def test_approle_login_and_rotation():
    client = VaultClient()
    # Mock hvac AppRole login
    assert client.enabled is True
    # Simulate token expiry
    client.client.token = "expired-token"
    client._refresh_token_if_needed()
    assert client.client.token != "expired-token"
```

- [ ] **Step 2: Add `_refresh_token_if_needed` to `VaultClient`**

In `backend/vaultmgr/vault_client.py`:
- Track token expiry (hvac returns `lease_duration`)
- Background thread or pre-read check to re-authenticate via AppRole
- Thread-safe token update

- [ ] **Step 3: Create CLI rotation script**

In `scripts/vault/rotate_approle.py`:
- Read `VAULT_ADDR`, `VAULT_ROLE_ID`, `VAULT_SECRET_ID`
- Call `auth.approle.login` → get new token
- Update `VAULT_TOKEN` in running containers (via `docker exec` or signal)
- Log rotation timestamp

- [ ] **Step 4: Add systemd timer / cron entry in docker-compose**

In `docker-compose.yml` → `vault-init` service or new `vault-rotation` service:
- Run `rotate_approle.py` every 24h (AppRole secret TTL)

- [ ] **Step 5: Commit**

```bash
git add backend/vaultmgr/vault_client.py backend/vaultmgr/approle_rotation.py scripts/vault/rotate_approle.py docker-compose.yml tests/test_approle_rotation.py
git commit -m "feat: AppRole auth with automatic token rotation"
```

---

### Task 3: Vault Bootstrap Script — Seed All Secrets

**Files:**
- Modify: `scripts/vault/bootstrap.sh`
- Modify: `scripts/vault/vault-config.hcl`
- Create: `tests/test_vault_bootstrap.py` (integration)

**Interfaces:**
- Consumes: Vault dev root token, policy HCL
- Produces: KV secrets at `secret/data/riskuw/` for all environments

- [ ] **Step 1: Extend `bootstrap.sh` to seed all required secrets**

Current seeds: JWT_SECRET, DB_PASSWORD, etc.
Add: `prod/jwt_secret`, `prod/db_password`, `prod/redis_password`, `prod/smtp_password`, `prod/ollama_api_key`, `staging/...`, `dev/...`

```bash
# In bootstrap.sh
vault kv put secret/riskuw/prod/jwt_secret value="$(openssl rand -hex 32)"
vault kv put secret/riskuw/prod/db_password value="$(openssl rand -base64 32)"
# ... etc
```

- [ ] **Step 2: Create policy for `riskuw_app` role**

In `vault-config.hcl`:
```hcl
path "secret/data/riskuw/*" {
  capabilities = ["read", "list"]
}
```

- [ ] **Step 3: Test bootstrap in CI**

```python
# tests/test_vault_bootstrap.py
def test_vault_bootstrap_seeds_all_secrets():
    # Run bootstrap.sh in test container
    # Verify all expected paths exist in KV
    pass
```

- [ ] **Step 4: Commit**

```bash
git add scripts/vault/bootstrap.sh scripts/vault/vault-config.hcl tests/test_vault_bootstrap.py
git commit -m "feat: Vault bootstrap seeds all environment secrets"
```

---

### Task 4: Immutable Audit Trail — Append-Only Enforcement

**Files:**
- Create: `migrations/V078__audit_trail_immutable.sql`
- Create: `backend/services/audit_integrity.py`
- Create: `tests/test_audit_integrity.py`

**Interfaces:**
- Consumes: `audit_event`, `audit_trail` tables
- Produces: DB-enforced append-only, hash chain integrity verification

- [ ] **Step 1: Write failing test for append-only enforcement**

```python
# tests/test_audit_integrity.py
def test_audit_event_insert_only_no_update_delete(db_conn):
    # Insert audit event
    cur.execute("INSERT INTO audit_event ... VALUES (...)")
    event_id = cur.fetchone()[0]
    
    # Attempt UPDATE — should fail
    with pytest.raises(psycopg2.errors.RaiseException, match="immutable"):
        cur.execute("UPDATE audit_event SET event_type='TAMPERED' WHERE id=%s", (event_id,))
    
    # Attempt DELETE — should fail
    with pytest.raises(psycopg2.errors.RaiseException, match="immutable"):
        cur.execute("DELETE FROM audit_event WHERE id=%s", (event_id,))
```

- [ ] **Step 2: Create migration V078**

In `migrations/V078__audit_trail_immutable.sql`:
```sql
-- 1. Add hash chain column to audit_event
ALTER TABLE audit_event ADD COLUMN IF NOT EXISTS prev_hash CHAR(64);
ALTER TABLE audit_event ADD COLUMN IF NOT EXISTS row_hash CHAR(64) 
    GENERATED ALWAYS AS (
        encode(sha256(concat_ws('|', id::text, tenant_id::text, event_type, occurred_at::text, COALESCE(prev_hash, ''))::bytea), 'hex')
    ) STORED;

-- 2. Add hash chain column to audit_trail
ALTER TABLE audit_trail ADD COLUMN IF NOT EXISTS prev_hash CHAR(64);
ALTER TABLE audit_trail ADD COLUMN IF NOT EXISTS row_hash CHAR(64)
    GENERATED ALWAYS AS (
        encode(sha256(concat_ws('|', id::text, event_id::text, event_category, event_type, occurred_at::text, COALESCE(prev_hash, ''))::bytea), 'hex')
    ) STORED;

-- 3. Trigger to set prev_hash on INSERT (links to previous row)
CREATE OR REPLACE FUNCTION set_audit_prev_hash()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
    SELECT row_hash INTO NEW.prev_hash
    FROM audit_event
    WHERE tenant_id = NEW.tenant_id
    ORDER BY occurred_at DESC
    LIMIT 1;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_audit_event_prev_hash ON audit_event;
CREATE TRIGGER trg_audit_event_prev_hash
    BEFORE INSERT ON audit_event
    FOR EACH ROW EXECUTE FUNCTION set_audit_prev_hash();

-- Same for audit_trail

-- 4. REVOKE UPDATE, DELETE on audit tables from riskuw_app
REVOKE UPDATE, DELETE ON audit_event FROM riskuw_app;
REVOKE UPDATE, DELETE ON audit_trail FROM riskuw_app;

-- 5. Partition audit_event by month for performance + immutability
CREATE TABLE audit_event_2026_11 PARTITION OF audit_event
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
-- (Add more partitions via maintenance job)
```

- [ ] **Step 3: Create integrity verification service**

In `backend/services/audit_integrity.py`:
```python
def verify_audit_chain(tenant_id: str, since: datetime | None = None) -> dict:
    """Verify hash chain integrity for audit_event and audit_trail."""
    # Query rows ordered by occurred_at
    # Recompute hash chain, detect gaps/tampering
    return {"audit_event": {"verified": N, "tampered": [...]}, "audit_trail": {...}}
```

- [ ] **Step 4: Commit**

```bash
git add migrations/V078__audit_trail_immutable.sql backend/services/audit_integrity.py tests/test_audit_integrity.py
git commit -m "feat: immutable audit trail with hash chain + append-only enforcement"
```

---

### Task 5: SIEM Export API (JSON / CEF / LEEF)

**Files:**
- Create: `backend/routers/siem_export.py`
- Create: `backend/services/siem_export.py`
- Create: `tests/test_siem_export.py`

**Interfaces:**
- Consumes: `audit_event`, `audit_trail` tables; query params (tenant, since, until, format, cursor)
- Produces: Streaming HTTP response with events in requested format; cursor for pagination

- [ ] **Step 1: Write failing test for SIEM export**

```python
# tests/test_siem_export.py
def test_siem_export_json_format(auth_headers):
    resp = client.get("/siem/export?format=json&since=2026-11-01", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/json"
    events = resp.json()
    assert isinstance(events, list)
    assert len(events) > 0
    assert "event_type" in events[0]
```

- [ ] **Step 2: Implement SIEM export service**

In `backend/services/siem_export.py`:
```python
def export_audit_events(
    tenant_id: str,
    since: datetime,
    until: datetime | None,
    format: Literal["json", "cef", "leef"],
    cursor: str | None,
    limit: int = 10000
) -> tuple[list[dict], str | None]:
    # Query audit_event + audit_trail UNION
    # Apply cursor-based pagination (cursor = last event_id + occurred_at)
    # Format each row:
    #   JSON: direct dict
    #   CEF: "CEF:0|RiskUW|Platform|1.0|{event_type}|{event_category}|{severity}|..."
    #   LEEF: "LEEF:2.0|RiskUW|Platform|1.0|{key=value\t...}"
    return events, next_cursor
```

- [ ] **Step 3: Create router**

In `backend/routers/siem_export.py`:
```python
router = APIRouter(prefix="/siem", tags=["siem"])

@router.get("/export")
def export_siem(
    format: Literal["json", "cef", "leef"] = "json",
    since: datetime = Query(...),
    until: datetime | None = None,
    cursor: str | None = None,
    limit: int = Query(10000, le=50000),
    current: CurrentUser = Depends()
):
    # Verify super_admin or admin
    # Call service
    # Return StreamingResponse for large exports
```

- [ ] **Step 4: Add cursor-based pagination support**

- Cursor format: `base64(event_id|occurred_at)`
- Next cursor returned in response header `X-Next-Cursor`

- [ ] **Step 5: Commit**

```bash
git add backend/routers/siem_export.py backend/services/siem_export.py tests/test_siem_export.py
git commit -m "feat: SIEM export API with JSON/CEF/LEEF formats + cursor pagination"
```

---

### Task 6: Retention Job Engine

**Files:**
- Create: `backend/services/retention_engine.py`
- Create: `backend/routers/retention.py` (admin trigger)
- Create: `scripts/retention_job.py` (cron entrypoint)
- Create: `tests/test_retention_job.py`

**Interfaces:**
- Consumes: `data_retention_policy`, `tenant_compliance_config`, `retention_job_log`
- Produces: Deletes expired records per policy; logs to `retention_job_log`

- [ ] **Step 1: Write failing test for retention job**

```python
# tests/test_retention_job.py
def test_retention_job_deletes_expired_audit_trail(db_conn, tenant_a):
    # Insert audit_trail rows older than 7 years (IND mandatory)
    # Insert audit_trail rows older than 3 years (XXX fallback) but within 7 years
    # Run retention job
    # Verify: IND rows remain (mandatory), XXX rows deleted
    pass
```

- [ ] **Step 2: Implement retention engine**

In `backend/services/retention_engine.py`:
```python
def run_retention_job(tenant_id: str | None = None) -> list[RetentionJobLog]:
    # For each tenant (or specific tenant):
    #   Get tenant.compliance_config.default_country -> country_code
    #   Get tenant_compliance_config.retention_override_years (JSONB)
    #   For each entity_type in data_retention_policy for that country:
    #     effective_years = max(mandatory_years, override_years.get(entity_type, 0))
    #     cutoff = now() - interval effective_years
    #     Delete from table where occurred_at < cutoff AND tenant_id = tenant
    #     Log to retention_job_log
    # Return list of job logs
```

- [ ] **Step 3: Map entity_type → actual table names**

```python
ENTITY_TABLE_MAP = {
    "audit_trail": "audit_trail",
    "audit_event": "audit_event", 
    "uw_decision": "uw_decision",
    "applicant": "applicant_master",
    "policy_record": "policy",
    "reinsurance_slip": "ri_cession",
    "claim_record": "claim_review_cases",
    "custom_rules": "custom_uw_rule",
    "formula": "formula_definition",
    "product_config": "uw_product_rule",
}
```

- [ ] **Step 4: Create cron script + docker-compose entry**

In `scripts/retention_job.py`:
```python
# CLI: python -m scripts.retention_job [--tenant-id UUID] [--dry-run]
```

In `docker-compose.yml` → add to `backup-cron` or new `retention-cron` service.

- [ ] **Step 5: Commit**

```bash
git add backend/services/retention_engine.py backend/routers/retention.py scripts/retention_job.py docker-compose.yml tests/test_retention_job.py
git commit -m "feat: retention job engine with IRDAI mandatory enforcement"
```

---

### Task 7: Erasure Request Execution Engine

**Files:**
- Create: `backend/services/erasure_engine.py`
- Create: `backend/routers/erasure.py`
- Create: `tests/test_erasure_engine.py`

**Interfaces:**
- Consumes: `erasure_request`, `pii_field_registry`, `data_retention_policy`, `tenant_compliance_config`
- Produces: Executes approved erasure requests; updates status to EXECUTED or BLOCKED_IRDAI

- [ ] **Step 1: Write failing test for erasure execution**

```python
# tests/test_erasure_engine.py
def test_erasure_blocked_by_irdai_mandatory(db_conn, tenant_india):
    # Create erasure_request for IND applicant with uw_decision
    # Run erasure engine
    # Verify: status=BLOCKED_IRDAI, irdai_override=true
    pass

def test_erasure_executed_for_non_mandatory(db_conn, tenant_uk):
    # Create erasure_request for GBR applicant with audit_trail (6yr, non-mandatory)
    # Run erasure engine
    # Verify: status=EXECUTED, applicant PII anonymized
    pass
```

- [ ] **Step 2: Implement erasure engine**

In `backend/services/erasure_engine.py`:
```python
def process_erasure_request(request_id: str) -> ErasureRequest:
    # Load request
    # Check data_retention_policy for request.country_code + entity_types involved
    # If any is_mandatory=true AND retention not expired -> BLOCKED_IRDAI
    # Else:
    #   For each table in pii_field_registry for entity_type:
    #     Anonymize PII columns (hash direct identifiers, nullify others)
    #     Use pii_field_registry.sensitivity to determine method
    #   Update erasure_request status=EXECUTED
    # Return updated request
```

- [ ] **Step 3: PII anonymization strategies by category**

| Category | Direct Identifier | Method |
|----------|-------------------|--------|
| IDENTITY | True | SHA-256 hash with salt |
| CONTACT | True | SHA-256 hash with salt |
| HEALTH | False | NULL |
| FINANCIAL | False | NULL |
| LOCATION | False | NULL |

- [ ] **Step 4: Create router for admin approval + status**

In `backend/routers/erasure.py`:
- `GET /erasure-requests` — list with filters
- `POST /erasure-requests` — submit request (data subject)
- `PATCH /erasure-requests/{id}/approve` — admin approve
- `POST /erasure-requests/{id}/execute` — trigger execution

- [ ] **Step 5: Commit**

```bash
git add backend/services/erasure_engine.py backend/routers/erasure.py tests/test_erasure_engine.py
git commit -m "feat: erasure request execution with IRDAI blocking"
```

---

### Task 8: Consent Management API

**Files:**
- Create: `backend/services/consent.py`
- Create: `backend/routers/consent.py`
- Create: `tests/test_consent.py`

**Interfaces:**
- Consumes: `tenant_compliance_config.consent_required`, `consent_version`
- Produces: Consent record, version tracking, withdrawal API

- [ ] **Step 1: Write failing test for consent flow**

```python
# tests/test_consent.py
def test_consent_required_for_applicant_processing(db_conn, tenant_with_consent):
    # Tenant has consent_required=true, consent_version="2.0"
    # Submit application without consent -> 400
    # Submit with consent -> 201, consent recorded
    pass

def test_consent_withdrawal_triggers_erasure(db_conn, tenant_with_consent):
    # Withdraw consent -> creates erasure_request automatically
    pass
```

- [ ] **Step 2: Add consent columns to application/applicant tables**

Migration V079:
```sql
ALTER TABLE application ADD COLUMN IF NOT EXISTS consent_given BOOLEAN DEFAULT false;
ALTER TABLE application ADD COLUMN IF NOT EXISTS consent_version VARCHAR(20);
ALTER TABLE application ADD COLUMN IF NOT EXISTS consent_given_at TIMESTAMPTZ;
ALTER TABLE applicant_master ADD COLUMN IF NOT EXISTS consent_given BOOLEAN DEFAULT false;
ALTER TABLE applicant_master ADD COLUMN IF NOT EXISTS consent_version VARCHAR(20);
```

- [ ] **Step 3: Implement consent service**

In `backend/services/consent.py`:
```python
def record_consent(applicant_ref: str, tenant_id: str, version: str, ip: str) -> ConsentRecord:
    # Verify tenant_compliance_config.consent_version matches
    # Store in application + applicant_master
    # Return record with timestamp

def withdraw_consent(applicant_ref: str, tenant_id: str) -> ErasureRequest:
    # Create erasure_request with status=PENDING
    # Return request for admin review
```

- [ ] **Step 4: Integrate with evaluate endpoint**

In `backend/routers/underwriting.py:evaluate`:
- Check tenant consent config
- If required and not provided -> 400 with consent URL

- [ ] **Step 5: Commit**

```bash
git add migrations/V079__consent_fields.sql backend/services/consent.py backend/routers/consent.py backend/routers/underwriting.py tests/test_consent.py
git commit -m "feat: consent management with versioning + withdrawal → erasure"
```

---

### Task 9: DPDP/IRDAI Compliance Dashboard (Admin UI)

**Files:**
- Create: `frontend/src/pages/ComplianceDashboardPage.tsx`
- Modify: `frontend/src/App.tsx` (add route)
- Modify: `frontend/src/components/AppLayout.tsx` (add nav item)

**Interfaces:**
- Consumes: `/retention/jobs`, `/erasure-requests`, `/siem/export`, `/tenant-compliance` APIs
- Produces: Admin dashboard showing retention status, pending erasures, audit integrity

- [ ] **Step 1: Create compliance dashboard page**

In `frontend/src/pages/ComplianceDashboardPage.tsx`:
- Tabs: Retention Jobs, Erasure Requests, Audit Integrity, SIEM Export
- Show per-tenant compliance config
- Action buttons: Run retention job, Approve/Execute erasure, Verify audit chain

- [ ] **Step 2: Add to navigation**

In `AppLayout.tsx` NAV_CONFIG:
```tsx
{ key: '/compliance', icon: <SafetyOutlined />, label: 'Compliance' },
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/ComplianceDashboardPage.tsx frontend/src/App.tsx frontend/src/components/AppLayout.tsx
git commit -m "feat: compliance dashboard for DPDP/IRDAI admin"
```

---

### Task 10: Integration Tests + CI Updates

**Files:**
- Create: `tests/test_tier1_compliance_integration.py`
- Modify: `.github/workflows/ci.yml` (add compliance test stage)
- Modify: `Makefile` (add `compliance-test` target)

**Interfaces:**
- Runs full Tier 1 compliance test suite

- [ ] **Step 1: Create integration test**

```python
# tests/test_tier1_compliance_integration.py
def test_full_tier1_compliance_flow():
    # 1. Vault required at startup
    # 2. AppRole rotation works
    # 3. Audit trail immutable + hash chain verified
    # 4. SIEM export returns valid JSON/CEF/LEEF
    # 5. Retention job respects IRDAI mandatory
    # 6. Erasure blocked by IRDAI, executes otherwise
    # 7. Consent required + withdrawal triggers erasure
    pass
```

- [ ] **Step 2: Update CI**

In `.github/workflows/ci.yml`:
```yaml
- name: Run Tier 1 Compliance Tests
  run: make compliance-test
```

In `Makefile`:
```makefile
compliance-test:
	pytest tests/test_vault_required.py tests/test_approle_rotation.py \
	       tests/test_audit_integrity.py tests/test_siem_export.py \
	       tests/test_retention_job.py tests/test_erasure_engine.py \
	       tests/test_consent.py -v
```

- [ ] **Step 3: Run full test suite**

```bash
make ci-test && make compliance-test
# All should pass
```

- [ ] **Step 4: Commit**

```bash
git add tests/test_tier1_compliance_integration.py .github/workflows/ci.yml Makefile
git commit -m "test: Tier 1 compliance integration tests + CI"
```

---

## Execution Order & Dependencies

```
Task 1 (Vault required) ──→ Task 2 (AppRole rotation) ──→ Task 3 (Bootstrap)
       │
       └──→ Task 4 (Immutable audit) ──→ Task 5 (SIEM export)
       │
       └──→ Task 6 (Retention job) ──→ Task 7 (Erasure engine)
       │
       └──→ Task 8 (Consent) ──→ Task 9 (Dashboard)
       │
       └──→ Task 10 (Integration tests + CI)
```

**Tasks 1-3** are independent foundation.
**Tasks 4-5** depend on audit tables (already exist).
**Tasks 6-7** depend on DPDP/IRDAI tables (V049 already exists).
**Task 8** depends on Task 6-7 tables.
**Task 9** depends on Tasks 4-8 APIs.
**Task 10** runs after all.

---

## Estimated Effort

| Task | Complexity | Est. Days |
|------|------------|-----------|
| 1. Vault required | Medium | 0.5 |
| 2. AppRole rotation | Medium | 1 |
| 3. Bootstrap script | Low | 0.5 |
| 4. Immutable audit | High | 1.5 |
| 5. SIEM export | Medium | 1 |
| 6. Retention job | High | 1.5 |
| 7. Erasure engine | High | 1.5 |
| 8. Consent API | Medium | 1 |
| 9. Dashboard | Medium | 1 |
| 10. Integration tests | Low | 0.5 |
| **Total** | | **~9 days** |

---

## Rollback Plan

Each task is independently revertible:
- Migrations: `DOWN` scripts in V078, V079
- Code: `git revert <commit>`
- Config: Feature flags in `tenant_compliance_config` (`dpdp_enabled`, `irdai_mode`)

---

**Next Step:** Review this plan. Which execution approach?

- **Subagent-driven** — Fresh subagent per task, fresh reviewer per task, whole-branch review at end. Most thorough.
- **Native** — I implement all tasks in this session, one final review. Faster.

I recommend **Subagent-driven** because the tasks have clear independent interfaces and a shipped mistake in audit immutability or erasure logic would be costly.