# Multi-Tenancy Security Architecture

## Overview

RiskUW implements a defense-in-depth multi-tenancy security model with three layers:

1. **Database Layer (Primary)** — PostgreSQL Row Level Security (RLS) policies
2. **Middleware Layer** — Request-scoped session variables for RLS
3. **Application Layer** — Tenant-scoped dependencies and explicit filtering

---

## 1. Database Layer: Row Level Security

### Architecture

All tenant-scoped tables have RLS enabled with policies that filter by `app.current_tenant_id`:

```sql
-- Example policy (applied to 30+ tables via migrations V070, V071)
CREATE POLICY table_tenant_isolation ON table_name
    USING (tenant_id = (current_setting('app.current_tenant_id', true))::uuid);
```

### Session Variables

Two session variables control RLS behavior:

| Variable | Type | Description |
|----------|------|-------------|
| `app.current_tenant_id` | uuid | Current tenant UUID (empty UUID for super_admin) |
| `app.current_user_roles` | jsonb | JSON array of roles for sensitive access checks |

### Sensitive Data Access

Tables with `HIGHLY_RESTRICTED` sensitivity (PII, medical records, claim documents) require additional role checks:

```sql
-- Sensitive table policy (claim_documents, claim_evidence)
CREATE POLICY claim_documents_tenant_isolation_select ON claim_documents
    USING (
        tenant_id = (current_setting('app.current_tenant_id', true))::uuid
        AND (
            sensitivity_level = ANY (ARRAY['PUBLIC', 'INTERNAL', 'RESTRICTED'])
            OR has_sensitive_access()
        )
    );
```

The `has_sensitive_access()` function checks if the current user has any of: `medical_reviewer`, `claims_supervisor`, `compliance_auditor`, `underwriter`, `admin`, `super_admin`.

### Coverage

RLS policies applied to all tenant-scoped tables (30+):
- Core: `applicant_master`, `products`, `uw_case`, `uw_decision`, `application`
- Claims: `claim_documents`, `claim_evidence`, `claim_events`
- Reinsurance: `ri_reinsurer`, `ri_cession`
- Integrations: `integration_requests`, `integration_results`, `integration_config`
- Auth: `api_keys`, `api_usage_daily`
- Workbench: `policy_admin_queue`, `case_notes`, `case_requirements`
- Audit: `audit_event`

---

## 2. Middleware Layer: TenantContextMiddleware

### Location
`backend/middleware/tenant_context.py`

### Order in Stack
```python
# main.py
app.add_middleware(RequestIDMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(TenantContextMiddleware)  # Runs AFTER auth
```

### Behavior

1. **Skips** health checks and docs endpoints
2. **API Key** (X-API-Key header):
   - Validates key against `api_keys` table with `row_security = off`
   - Checks: active, not expired, tenant status ACTIVE/TRIAL, api_enabled, environment match
   - Sets `tenant_id` + `roles = ["api_client"]`
3. **JWT** (Authorization header):
   - Decodes token via `deps.decode_token()`
   - Skips MFA challenge tokens
   - Extracts `tenant_id`, `role`, `username`
   - Expands roles for admin/super_admin to include sensitive access roles
4. **Sets session variables** on request-scoped DB connection:
   ```sql
   SET app.current_tenant_id = '<tenant_uuid>';
   SET app.current_user_roles = '["role1", "role2"]';
   ```
5. **Connection lifecycle**: Middleware holds connection for request duration, releases in `finally` block

### Request-Scoped Connections

Uses `database.get_conn(request)` / `database.release_conn(conn, request)` to ensure session variables persist across the request.

---

## 3. Application Layer: Tenant-Scoped Dependencies

### CurrentUser Dependency
`backend/deps.py` — `get_current_user()` → `CurrentUser = Annotated[TokenData, Depends(get_current_user)]`

Provides authenticated user with `tenant_id`, `role`, `username`. All routers use this for explicit tenant filtering.

### TenantDB Dependency (Task 6)
```python
from deps import TenantDBDep, TenantDB

@router.get("/my-data")
def get_my_data(tenant_db: TenantDBDep):
    # RLS automatically filters by tenant
    rows = tenant_db.fetchall("SELECT * FROM my_table")
    return rows
```

**Features:**
- Wraps request-scoped connection with `tenant_id` context
- Helper methods: `fetchone()`, `fetchall()`, `execute()`, `cursor()`
- Connection lifecycle managed by middleware (don't call `close()`)
- Defense-in-depth — RLS is primary enforcement

---

## Authentication Methods

### JWT (Bearer Token)
- Endpoint: `POST /auth/login`
- Header: `Authorization: Bearer <token>`
- Used by: Web UI, API clients
- Dependencies: `CurrentUser`, `FlexibleAuth`

### API Key (X-API-Key)
- Header: `X-API-Key: ruw_live_<key>` or `ruw_sandbox_<key>`
- Used by: Programmatic integrations, underwriting evaluation
- Dependencies: `FlexibleAuth` (on `/underwriting/evaluate`, `/api/*` endpoints)

### FlexibleAuth
Accepts either JWT or API key. Used on endpoints that need both:
- `/underwriting/evaluate`
- Future API endpoints

---

## Cross-Tenant Access Prevention

### Database Layer (RLS)
- Primary enforcement — impossible to bypass without superuser
- Policies on every tenant-scoped table
- Tested with `test_rls_user` role (no BYPASSRLS)

### Middleware Layer
- Sets session variables before any endpoint runs
- Validates tenant status (ACTIVE/TRIAL) and api_enabled
- Rejects cross-environment keys (sandbox vs live)

### Application Layer
- `CurrentUser.tenant_id` used for explicit WHERE clauses
- `TenantDB` wrapper makes tenant context explicit
- Audit logging on all sensitive access attempts

### Audit Logging
Tables: `audit_event`

Functions:
- `log_audit_event()` — Application-layer events
- `log_cross_tenant_attempt()` — Cross-tenant access attempts
- `log_sensitive_access()` — HIGHLY_RESTRICTED table access
- Triggers on `claim_documents`, `claim_evidence`, `uw_decision`

---

## Testing

### Test Suite Coverage
| Test File | Tests | Focus |
|-----------|-------|-------|
| `test_rls_coverage.py` | 3 | All tables have RLS policies |
| `test_tenant_isolation.py` | 10 | Basic RLS isolation |
| `test_tenant_isolation_integration.py` | 9 | JWT/API key cross-tenant isolation |
| `test_api_key_tenant.py` | 5 | API key session variables |
| `test_audit_tenant_access.py` | 15 | Audit logging functions & triggers |
| `test_tenant_db_dep.py` | 2 | TenantDB wrapper & dependency |
| `test_pilot_security.py` | 24 | Auth, MFA, session revocation |

Run: `make ci-test` (applies migrations to fresh DB, seeds, runs full suite)

---

## Deployment Notes

### PostgreSQL Configuration
For RLS session variables to work with non-superuser roles:
```sql
-- Required for custom 'app.' variable prefix (PostgreSQL 16+ doesn't need this)
-- But test_rls_user needs permission to SET the variable
GRANT SET ON PARAMETER app.current_tenant_id TO test_rls_user;
GRANT SET ON PARAMETER app.current_user_roles TO test_rls_user;
```

### Migration Order
1. V001-V061: Core schema with tenant_id columns
2. V070: RLS policies for all tenant-scoped tables
3. V071: Remove RLS from uw_user, auth support tables
4. V072: Audit logging functions and triggers
5. V073: Fix audit_event defaults, fix RI cession trigger
6. V074: Fix audit_event RLS policy with missing_ok=true

---

## Security Checklist

- [x] RLS on all tenant-scoped tables
- [x] Middleware sets session variables for every request
- [x] API key validation with tenant status checks
- [x] JWT validation with session version checking
- [x] Sensitive data access requires explicit roles
- [x] Audit logging on sensitive table access
- [x] Cross-tenant attempt logging
- [x] Integration tests for JWT + API key isolation
- [x] RLS tested with non-BYPASSRLS role
- [x] Application-layer tenant-scoped dependency