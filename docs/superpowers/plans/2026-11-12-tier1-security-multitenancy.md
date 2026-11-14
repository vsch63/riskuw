# Tier 1 Security & Multi-Tenancy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement comprehensive multi-tenant security with Row Level Security, tenant context middleware, API key authentication, and audit logging.

**Architecture:** PostgreSQL RLS for data isolation, FastAPI middleware for tenant context propagation, JWT/API key authentication with tenant scoping.

**Tech Stack:** PostgreSQL 15+, FastAPI, SQLAlchemy, Pydantic, pytest

**Spec:** This plan argues from the enterprise roadmap (Tier 1 security/tenancy) and the schema drift audit convention.

## Global Constraints

- All migrations idempotent (`IF NOT EXISTS`, `ADD COLUMN IF NOT EXISTS`)
- `make ci-test` must pass (144+ tests) after every commit
- Frontend CI gate: `npm ci && npx tsc --noEmit && vite build` must pass
- No breaking changes to existing API contracts
- Demo tenant UUID: `00000000-0000-0000-0000-000000000001`
- All new tables must have `tenant_id UUID NOT NULL REFERENCES tenant(id)`

## Review Focus

1. Cross-tenant data leakage via missing RLS or incorrect middleware
2. JWT token manipulation to access other tenants' data
3. API key scope escalation
4. Missing audit trails for sensitive data access
5. Race conditions in tenant context switching

---

### Task 1: RLS on all tenant-scoped tables (V070 migration + tests)

**Files:**
- Create: `/opt/riskuw/migrations/V070__rls_all_tenant_tables.sql`
- Create: `/opt/riskuw/backend/tests/test_rls_coverage.py`

**Interfaces:**
- Consumes: Existing migrations V001-V061 with tenant_id columns
- Produces: RLS policies on 30+ tables, has_sensitive_access() function, riskuw_app grants

- [x] **Step 1: Write the failing test** - Created test_rls_coverage.py with 3 tests
- [x] **Step 2: Run test to verify it fails** - Tests failed initially
- [x] **Step 3: Implement V070 migration** - Created comprehensive RLS migration
- [x] **Step 4: Run test to verify it passes** - All 3 RLS tests pass
- [x] **Step 5: Commit** - Committed as c4b6ea1

---

### Task 2: Tenant Context Middleware

**Files:**
- Create: `/opt/riskuw/backend/middleware/tenant_context.py`
- Modify: `/opt/riskuw/backend/main.py` (add middleware)
- Create: `/opt/riskuw/backend/tests/test_tenant_context.py`

**Interfaces:**
- Consumes: JWT authentication from auth.py (provides tenant_id, roles in claims)
- Produces: Middleware that sets `app.current_tenant_id` and `app.current_user_roles` PostgreSQL session variables on each request

- [ ] **Step 1: Write the failing test** - Test that middleware sets session variables correctly
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement tenant_context.py middleware** - Extract tenant_id and roles from JWT, set pg session vars via database.execute()
- [ ] **Step 4: Register middleware in main.py** - Add to FastAPI app middleware stack
- [ ] **Step 5: Run test to verify it passes**
- [ ] **Step 6: Commit**

---

### Task 3: API Key Authentication with Tenant Scoping

**Files:**
- Modify: `/opt/riskuw/backend/api_key_auth.py` (add tenant validation)
- Create: `/opt/riskuw/backend/tests/test_api_key_tenant.py`

**Interfaces:**
- Consumes: api_keys table with tenant_id, existing API key validation
- Produces: API key validation that enforces tenant isolation, sets app.current_tenant_id

- [ ] **Step 1: Write the failing test** - Test API key from tenant A cannot access tenant B data
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Update api_key_auth.py** - Validate API key belongs to requesting tenant, set session vars
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

---

### Task 4: Tenant Isolation Integration Tests

**Files:**
- Create: `/opt/riskuw/backend/tests/test_tenant_isolation_integration.py`

**Interfaces:**
- Consumes: RLS policies (Task 1), Tenant Context Middleware (Task 2), API Key Auth (Task 3)
- Produces: End-to-end tests verifying cross-tenant access blocked at API layer

- [ ] **Step 1: Write the failing test** - Full API request flow with two tenants
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement integration tests** - Test API endpoints with different tenant contexts
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

---

### Task 5: Audit Logging for Tenant Access

**Files:**
- Create: `/opt/riskuw/migrations/V071__audit_log_tenant_access.sql`
- Modify: `/opt/riskuw/backend/services/notification.py` or create audit service
- Create: `/opt/riskuw/backend/tests/test_audit_tenant_access.py`

**Interfaces:**
- Consumes: audit_event table (V001), tenant context middleware
- Produces: Automatic audit logging for sensitive data access, cross-tenant access attempts

- [ ] **Step 1: Write the failing test** - Test audit events created for sensitive access
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement audit migration and service** - Log HIGHLY_RESTRICTED access, failed cross-tenant attempts
- [ ] **Step 4: Run test to verify it passes**
- [ ] **Step 5: Commit**

---

### Task 6: Cross-Tenant Access Prevention in Application Layer

**Files:**
- Modify: `/opt/riskuw/backend/deps.py` (add tenant-scoped database dependency)
- Modify: Router files to use tenant-scoped dependencies
- Create: `/opt/riskuw/backend/tests/test_cross_tenant_prevention.py`

**Interfaces:**
- Consumes: Tenant context middleware, database session
- Produces: Database dependency that automatically filters by tenant_id, prevents manual tenant_id override

- [ ] **Step 1: Write the failing test** - Test that manual tenant_id override is rejected
- [ ] **Step 2: Run test to verify it fails**
- [ ] **Step 3: Implement tenant-scoped database dependency** - Auto-inject tenant_id from context
- [ ] **Step 4: Update routers to use new dependency**
- [ ] **Step 5: Run test to verify it passes**
- [ ] **Step 6: Commit**

---

### Task 7: Documentation and Migration Guide

**Files:**
- Create: `/opt/riskuw/docs/multi-tenancy-security.md`
- Create: `/opt/riskuw/docs/migrations/rls-migration-guide.md`

**Interfaces:**
- Consumes: All previous tasks
- Produces: Documentation for future developers on multi-tenant security architecture

- [ ] **Step 1: Write multi-tenancy security documentation** - Architecture, RLS, middleware, API keys
- [ ] **Step 2: Write RLS migration guide** - How to add RLS to new tables
- [ ] **Step 3: Commit**