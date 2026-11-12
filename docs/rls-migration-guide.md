# RLS Migration Guide

## Purpose

This guide documents the process for adding Row Level Security (RLS) to new tenant-scoped tables and maintaining existing RLS policies.

---

## Adding RLS to a New Table

### 1. Ensure Table Has `tenant_id` Column

```sql
-- Required: tenant_id column with FK to tenant.id
ALTER TABLE new_table ADD COLUMN tenant_id uuid NOT NULL
    REFERENCES tenant(id);
CREATE INDEX idx_new_table_tenant ON new_table(tenant_id);
```

### 2. Enable RLS

```sql
ALTER TABLE new_table ENABLE ROW LEVEL SECURITY;
```

### 3. Create Policies

#### Standard Tenant-Isolated Table
```sql
-- SELECT: Users see only their tenant's data
CREATE POLICY new_table_tenant_isolation_select ON new_table
    FOR SELECT
    USING (tenant_id = (current_setting('app.current_tenant_id', true))::uuid);

-- INSERT: Users can only insert into their tenant
CREATE POLICY new_table_tenant_isolation_insert ON new_table
    FOR INSERT
    WITH CHECK (tenant_id = (current_setting('app.current_tenant_id', true))::uuid);

-- UPDATE: Users can only update their tenant's rows
CREATE POLICY new_table_tenant_isolation_update ON new_table
    FOR UPDATE
    USING (tenant_id = (current_setting('app.current_tenant_id', true))::uuid)
    WITH CHECK (tenant_id = (current_setting('app.current_tenant_id', true))::uuid);

-- DELETE: Users can only delete their tenant's rows
CREATE POLICY new_table_tenant_isolation_delete ON new_table
    FOR DELETE
    USING (tenant_id = (current_setting('app.current_tenant_id', true))::uuid);
```

#### Sensitive Table (PII, Medical, Claims)
```sql
-- SELECT: Standard + sensitive access roles
CREATE POLICY new_table_tenant_isolation_select ON new_table
    FOR SELECT
    USING (
        tenant_id = (current_setting('app.current_tenant_id', true))::uuid
        AND (
            sensitivity_level = ANY (ARRAY['PUBLIC', 'INTERNAL', 'RESTRICTED'])
            OR has_sensitive_access()
        )
    );

-- INSERT/UPDATE/DELETE: Same as standard
CREATE POLICY new_table_tenant_isolation_insert ON new_table
    FOR INSERT
    WITH CHECK (tenant_id = (current_setting('app.current_tenant_id', true))::uuid);
-- ... (update, delete same as standard)
```

### 4. Add Audit Trigger (for HIGHLY_RESTRICTED tables)

```sql
-- Attach sensitive access logging trigger
CREATE TRIGGER trg_new_table_audit
    AFTER INSERT OR UPDATE OR DELETE ON new_table
    FOR EACH ROW EXECUTE FUNCTION trg_log_sensitive_access();
```

### 5. Grant Permissions

```sql
GRANT SELECT, INSERT, UPDATE, DELETE ON new_table TO riskuw_app;
```

---

## Sensitive Data Classification

| Level | Tables | Access Control |
|-------|--------|----------------|
| PUBLIC | Reference data, configs | No RLS (or tenant-only) |
| INTERNAL | Business data, products | Tenant RLS |
| RESTRICTED | Applicants, cases, decisions | Tenant RLS |
| HIGHLY_RESTRICTED | Medical docs, claim docs, PII | Tenant RLS + `has_sensitive_access()` |

### has_sensitive_access() Function

Located in V070 migration. Returns true if current user has any of:
- `medical_reviewer`
- `claims_supervisor`
- `compliance_auditor`
- `underwriter`
- `admin`
- `super_admin`

---

## Migration Checklist for New Tables

- [ ] Table has `tenant_id uuid NOT NULL REFERENCES tenant(id)`
- [ ] Index on `tenant_id`
- [ ] `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`
- [ ] SELECT policy with `current_setting('app.current_tenant_id', true)`
- [ ] INSERT policy with `WITH CHECK`
- [ ] UPDATE policy with `USING` + `WITH CHECK`
- [ ] DELETE policy with `USING`
- [ ] If HIGHLY_RESTRICTED: add `has_sensitive_access()` to SELECT policy
- [ ] If HIGHLY_RESTRICTED: attach `trg_log_sensitive_access()` trigger
- [ ] Grant permissions to `riskuw_app` role
- [ ] Add integration test in `test_rls_coverage.py`
- [ ] Run `make ci-test` to verify

---

## Common Issues

### "Unrecognized configuration parameter 'app.current_tenant_id'"

**Cause:** RLS policy uses `current_setting('app.current_tenant_id')` without `missing_ok=true`, and the session variable isn't set.

**Fix:** Use `current_setting('app.current_tenant_id', true)` in all policies (V074 standard).

### "Permission denied for table"

**Cause:** `riskuw_app` role lacks permissions.

**Fix:** `GRANT SELECT, INSERT, UPDATE, DELETE ON table TO riskuw_app;`

### RLS not filtering for super_admin

**Cause:** Super admin has no tenant_id, but policies require matching tenant_id.

**Fix:** Middleware sets `app.current_tenant_id = '00000000-0000-0000-0000-000000000000'` for super_admin. Ensure policies handle this (empty UUID won't match any real tenant).

### Test fails with "unrecognized configuration parameter"

**Cause:** Test role (`test_rls_user`) tries to SET `app.current_tenant_id` but PostgreSQL doesn't allow custom variable classes by default (pre-16) or role lacks permission.

**Fix:** 
1. Use `current_setting(..., true)` in policies (allows unset)
2. For tests: ensure role can SET variables (PostgreSQL 16+ allows any prefix)

---

## Testing RLS

### Unit Test Pattern
```python
def test_new_table_rls(db_conn):
    # Insert data for two tenants
    # Login as tenant A
    # Query should only return tenant A data
    # Login as tenant B
    # Query should only return tenant B data
```

### Integration Test (test_rls_coverage.py)
```python
def test_rls_all_tables_have_policies():
    """Verify every tenant-scoped table has RLS enabled and policies."""
    tenant_tables = [
        'applicant_master', 'products', 'uw_case', 'uw_decision',
        'application', 'claim_documents', 'claim_evidence',
        # ... add new table here
    ]
    for table in tenant_tables:
        # Check RLS enabled
        # Check policies exist
```

### Non-BYPASSRLS Test (test_audit_tenant_access.py)
```python
def test_rls_isolation_with_non_bypass_role():
    """Test RLS using test_rls_user role (no BYPASSRLS)."""
    # Connect as test_rls_user
    # SET app.current_tenant_id
    # Verify isolation works
```

---

## Updating Existing Policies

To modify an existing policy:
```sql
DROP POLICY IF EXISTS policy_name ON table_name;
CREATE POLICY policy_name ON table_name ...;
```

Always test with `make ci-test` after changes.

---

## Audit Trail

RLS-related migrations:
- V070: Initial RLS for all tenant tables
- V071: Remove RLS from uw_user, auth support tables
- V072: Audit logging functions and triggers
- V073: Fix audit_event defaults, fix RI cession trigger
- V074: Fix audit_event RLS policy with missing_ok=true