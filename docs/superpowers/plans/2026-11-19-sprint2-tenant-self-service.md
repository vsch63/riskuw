# Sprint 2: Tenant Self-Service Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement tenant self-service admin panel with branding, user management, API keys, and audit log — enabling prospects to configure their own tenant during POC.

**Architecture:** 
- Backend: New tables (`tenant_branding`, `api_key` — extends existing `api_keys`), extend `uw_user` for invites, new `/tenant/*` router endpoints with admin-only access
- Frontend: New lazy-loaded `/tenant-admin` route with 4 tabs (Branding, Users, API Keys, Audit Log), `useTenantBranding` hook injecting CSS variables
- Auth: Reuse existing JWT `CurrentUser` with admin role gate; API key auth stays in `api_key_auth.py` (unchanged)

**Tech Stack:** FastAPI + React 18 + Ant Design + PostgreSQL (RLS via `tenant_id`), TypeScript, Vite

**Spec:** /opt/riskuw/docs/superpowers/specs/2026-11-19-enterprise-readiness-sprints-design.md (Sprint 2 section)

---

## Global Constraints

- Multi-tenancy via row-level security (`tenant_id`) — all new tables must include it
- JWT authentication with roles: super_admin > admin > underwriter > agent
- Database: Migrations only (no raw SQL in code), pgvector for embeddings
- Frontend: Ant Design, React 18, Vite, TypeScript
- No new external dependencies without justification
- Deprecate `tenant.branding` jsonb & `tenant.api_key_hash` — normalize to new tables
- API key auth: separate middleware in `deps.py` checking `Authorization: Bearer rk_live_*` prefix
- Branding CSS vars prefixed `--brand-` (no conflict with theme `--alpha-XX` vars)
- Runbooks as Markdown in repo (already done in Sprint 1)

---

## Review Focus

1. **Tenant isolation bypass** — Admin endpoint accidentally returns cross-tenant data (test: admin from tenant A cannot read tenant B's branding/users/api-keys/audit)
2. **API key secret exposure** — Create endpoint returns secret only once; list endpoint never returns hash/secret (test: list response has no `key_hash` or plaintext)
3. **Invite flow security** — Invited user must set password on first login; invite token single-use, expires (test: expired/invalid token rejected)
4. **Branding injection timing** — CSS vars applied before first paint; no flash of default theme (test: hook runs in App.tsx bootstrap)
5. **Audit log pagination performance** — Large tenant audit logs paginate efficiently with indexes (test: 10k+ events, page load < 200ms)

---

## Task Breakdown

### Task 1: Database Migration — Tenant Branding & API Keys Tables

**Files:**
- Create: `/opt/riskuw/migrations/V094__tenant_self_service.sql`
- Test: `/opt/riskuw/tests/test_migration_v094.py`

**Interfaces:**
- Produces: Tables `tenant_branding`, `api_key` (extends `api_keys`), columns on `uw_user` (`invited_at`, `invited_by`, `must_change_password`)

- [ ] **Step 1: Write the failing test**

```python
def test_migration_creates_tables():
    """V094 creates tenant_branding, api_key tables and extends uw_user."""
    from database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        # Check tenant_branding table
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'tenant_branding'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        assert 'tenant_id' in cols and cols['tenant_id'] == 'uuid'
        assert 'primary_color' in cols and cols['primary_color'] == 'character varying'
        assert 'logo_url' in cols
        
        # Check api_key table (new normalized table)
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'api_key'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        assert 'id' in cols and cols['id'] == 'uuid'
        assert 'tenant_id' in cols
        assert 'key_hash' in cols
        assert 'key_prefix' in cols
        assert 'scopes' in cols and 'ARRAY' in cols['scopes'].upper()
        
        # Check uw_user extensions
        cur.execute("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name = 'uw_user' AND column_name IN ('invited_at', 'invited_by', 'must_change_password')
        """)
        assert cur.rowcount == 3
        
        cur.close()
    finally:
        release(conn)
```

Run: `pytest tests/test_migration_v094.py::test_migration_creates_tables -v`
Expected: FAIL (migration doesn't exist)

- [ ] **Step 2: Implement migration `V094__tenant_self_service.sql`**

```sql
-- Tenant branding (new table)
CREATE TABLE tenant_branding (
    tenant_id uuid PRIMARY KEY REFERENCES tenant(id) ON DELETE CASCADE,
    logo_url text,
    primary_color varchar(7),      -- #hex
    secondary_color varchar(7),
    favicon_url text,
    company_name varchar(120),
    support_email varchar(255),
    updated_at timestamptz DEFAULT now(),
    updated_by uuid REFERENCES uw_user(id)
);

-- API keys (new normalized table - replaces tenant.api_key_hash)
CREATE TABLE api_key (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    name varchar(120) NOT NULL,
    key_hash varchar(255) NOT NULL,  -- bcrypt
    key_prefix varchar(12) NOT NULL, -- rk_live_abc123
    scopes text[] NOT NULL DEFAULT '{}',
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

-- RLS policies
ALTER TABLE tenant_branding ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_branding_isolation ON tenant_branding
    USING (tenant_id = current_setting('app.current_tenant_id')::uuid);

ALTER TABLE api_key ENABLE ROW LEVEL SECURITY;
CREATE POLICY api_key_isolation ON api_key
    USING (tenant_id = current_setting('app.current_tenant_id')::uuid);
```

- [ ] **Step 3: Run migration and verify**

Run: `docker compose exec -T postgres psql -U uw_user -d uw_platform -f /docker-entrypoint-initdb.d/V094__tenant_self_service.sql`
Run: `pytest tests/test_migration_v094.py::test_migration_creates_tables -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add migrations/V094__tenant_self_service.sql tests/test_migration_v094.py
git commit -m "feat: V094 migration - tenant_branding, api_key tables, uw_user invite columns"
```

---

### Task 2: Backend Router — Tenant Branding Endpoints

**Files:**
- Create: `/opt/riskuw/backend/routers/tenant_branding.py`
- Modify: `/opt/riskuw/backend/main.py` (register router)
- Test: `/opt/riskuw/tests/test_tenant_branding.py`

**Interfaces:**
- Consumes: `tenant_branding` table, `CurrentUser` (admin role)
- Produces: GET/PUT `/tenant/branding`

- [ ] **Step 1: Write failing tests**

```python
def test_get_branding_returns_empty_when_not_set():
    """GET /tenant/branding returns empty object when no branding configured."""
    from routers.tenant_branding import get_branding
    from deps import TokenData
    # Mock current user with admin role
    current = TokenData(username="admin", role="admin", tenant_id="test-tenant-id")
    result = get_branding(current)
    assert result == {}

def test_put_branding_creates_and_returns():
    """PUT /tenant/branding creates branding and returns it."""
    from routers.tenant_branding import update_branding
    from deps import TokenData
    from pydantic import BaseModel
    
    class BrandingUpdate(BaseModel):
        primary_color: str = "#00d4aa"
        company_name: str = "Test Corp"
    
    current = TokenData(username="admin", role="admin", tenant_id="test-tenant-id")
    result = update_branding(BrandingUpdate(), current)
    assert result["primary_color"] == "#00d4aa"
    assert result["company_name"] == "Test Corp"
```

Run: `pytest tests/test_tenant_branding.py -v`
Expected: FAIL (router doesn't exist)

- [ ] **Step 2: Implement `tenant_branding.py`**

```python
"""
backend/routers/tenant_branding.py
──────────────────────────────────
GET  /tenant/branding   — get tenant branding (admin)
PUT  /tenant/branding   — update tenant branding (admin)
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from deps import CurrentUser

router = APIRouter(prefix="/tenant", tags=["tenant"])

class BrandingUpdate(BaseModel):
    logo_url: Optional[str] = None
    primary_color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    secondary_color: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")
    favicon_url: Optional[str] = None
    company_name: Optional[str] = Field(None, max_length=120)
    support_email: Optional[str] = Field(None, max_length=255)

def _get_db():
    from database import get_conn, release_conn
    return get_conn(), release_conn

def _row(r): return dict(r) if hasattr(r, "keys") else dict(r)

@router.get("/branding")
def get_branding(current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM tenant_branding WHERE tenant_id=%s::uuid", (current.tenant_id,))
        row = cur.fetchone()
        cur.close()
        return _row(row) if row else {}
    finally:
        release(conn)

@router.put("/branding")
def update_branding(body: BrandingUpdate, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(400, "No fields to update")
    updates["updated_by"] = current.username
    updates["updated_at"] = "now()"
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Upsert
        sets = ", ".join(f"{k}=%s" for k in updates if k != "updated_at")
        vals = [v for k, v in updates.items() if k != "updated_at"]
        cur.execute(f"""
            INSERT INTO tenant_branding (tenant_id, {', '.join(k for k in updates if k != 'updated_at')})
            VALUES (%s::uuid, {', '.join(['%s'] * len(vals))})
            ON CONFLICT (tenant_id) DO UPDATE SET {sets}, updated_at=now()
            RETURNING *
        """, (current.tenant_id, *vals))
        row = cur.fetchone()
        conn.commit()
        cur.close()
        return _row(row)
    finally:
        release(conn)
```

- [ ] **Step 3: Register router in `main.py`**

Add: `from routers.tenant_branding import router as tenant_branding_router`
Add: `app.include_router(tenant_branding_router)`

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_tenant_branding.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/routers/tenant_branding.py backend/main.py tests/test_tenant_branding.py
git commit -m "feat: tenant branding endpoints (GET/PUT /tenant/branding)"
```

---

### Task 3: Backend Router — Tenant User Management Endpoints

**Files:**
- Create: `/opt/riskuw/backend/routers/tenant_users.py`
- Modify: `/opt/riskuw/backend/main.py` (register router)
- Test: `/opt/riskuw/tests/test_tenant_users.py`

**Interfaces:**
- Consumes: `uw_user` table (with invite columns), `CurrentUser` (admin role)
- Produces: GET/POST/PUT/DELETE `/tenant/users/*`

- [ ] **Step 1: Write failing tests**

```python
def test_list_users_returns_tenant_users():
    from routers.tenant_users import list_users
    from deps import TokenData
    current = TokenData(username="admin", role="admin", tenant_id="test-tenant-id")
    result = list_users(current)
    assert isinstance(result, list)

def test_invite_user_creates_user_with_invite_cols():
    from routers.tenant_users import invite_user
    from deps import TokenData
    from pydantic import BaseModel, EmailStr
    class InviteRequest(BaseModel):
        email: EmailStr
        role: str = "underwriter"
    current = TokenData(username="admin", role="admin", tenant_id="test-tenant-id")
    result = invite_user(InviteRequest(email="new@test.com"), current)
    assert result["email"] == "new@test.com"
    assert result["invited_at"] is not None
```

Run: `pytest tests/test_tenant_users.py -v`
Expected: FAIL

- [ ] **Step 2: Implement `tenant_users.py`**

Endpoints per spec:
- GET `/tenant/users` — list tenant users (admin)
- POST `/tenant/users/invite` — invite user (email + role), sets `invited_at`, `invited_by`, `must_change_password=true`
- PUT `/tenant/users/{id}/role` — change user role (admin)
- DELETE `/tenant/users/{id}` — soft delete (set `is_deleted=true`)

- [ ] **Step 3-5: Register, test, commit**

---

### Task 4: Backend Router — Tenant API Keys Endpoints (New Normalized Table)

**Files:**
- Create: `/opt/riskuw/backend/routers/tenant_api_keys.py`
- Modify: `/opt/riskuw/backend/main.py` (register router)
- Test: `/opt/riskuw/tests/test_tenant_api_keys.py`

**Interfaces:**
- Consumes: `api_key` table (new), `CurrentUser` (admin role), `bcrypt` for hashing
- Produces: GET/POST/DELETE `/tenant/api-keys*`

- [ ] **Step 1: Write failing tests**

```python
def test_create_api_key_returns_secret_once():
    from routers.tenant_api_keys import create_key
    from deps import TokenData
    from pydantic import BaseModel
    class KeyCreate(BaseModel):
        name: str = "Test Key"
        scopes: list[str] = ["products:read", "evaluations:write"]
        expires_in_days: int = 90
    current = TokenData(username="admin", role="admin", tenant_id="test-tenant-id")
    result = create_key(KeyCreate(), current)
    assert "api_key" in result  # plaintext secret returned ONCE
    assert result["api_key"].startswith("rk_live_")
    assert "key_hash" not in result  # never return hash

def test_list_keys_excludes_secrets():
    from routers.tenant_api_keys import list_keys
    from deps import TokenData
    current = TokenData(username="admin", role="admin", tenant_id="test-tenant-id")
    result = list_keys(current)
    for k in result:
        assert "key_hash" not in k
        assert "api_key" not in k
        assert k["masked"].startswith("rk_live_")
```

Run: `pytest tests/test_tenant_api_keys.py -v`
Expected: FAIL

- [ ] **Step 2: Implement `tenant_api_keys.py`**

Key differences from existing `api_keys.py` router:
- Uses NEW `api_key` table (uuid PK, bcrypt hash, scopes array)
- Key format: `rk_live_<32 hex>` (different prefix from `ruw_live_` for separation)
- bcrypt hashing via `passlib.hash.bcrypt`
- Scopes validation against allowed: `products:read`, `products:write`, `evaluations:read`, `evaluations:write`, `cases:read`, `cases:write`

- [ ] **Step 3-5: Register, test, commit**

---

### Task 5: Backend Router — Tenant Audit Log Endpoint

**Files:**
- Create: `/opt/riskuw/backend/routers/tenant_audit.py`
- Modify: `/opt/riskuw/backend/main.py` (register router)
- Test: `/opt/riskuw/tests/test_tenant_audit.py`

**Interfaces:**
- Consumes: `audit_trail` table (existing), `CurrentUser` (admin role)
- Produces: GET `/tenant/audit-log` (paginated, filtered, tenant-scoped)

- [ ] **Step 1: Write failing test**

```python
def test_audit_log_tenant_scoped():
    from routers.tenant_audit import get_audit_log
    from deps import TokenData
    current = TokenData(username="admin", role="admin", tenant_id="tenant-a")
    result = get_audit_log(current, page=1, page_size=20)
    assert result["page"] == 1
    assert "events" in result
    # All events should belong to tenant-a (enforced by RLS)
```

Run: `pytest tests/test_tenant_audit.py -v`
Expected: FAIL

- [ ] **Step 2: Implement `tenant_audit.py`**

Reuse pattern from `audit.py` but:
- Fixed tenant scoping (no `scope=all` parameter)
- Simplified filters: date_from, date_to, category, outcome, search
- Pagination: page, page_size (max 100)

- [ ] **Step 3-5: Register, test, commit**

---

### Task 6: Frontend — Tenant Admin Panel Route & Layout

**Files:**
- Create: `/opt/riskuw/frontend/src/pages/TenantAdminPage.tsx`
- Create: `/opt/riskuw/frontend/src/hooks/useTenantBranding.ts`
- Modify: `/opt/riskuw/frontend/src/App.tsx` (add route)
- Test: `/opt/riskuw/frontend/src/__tests__/TenantAdminPage.test.tsx`

**Interfaces:**
- Consumes: `/tenant/*` endpoints, `useAuthStore` for current user
- Produces: Lazy-loaded route `/tenant-admin` with 4 tabs

- [ ] **Step 1: Write failing test**

```typescript
// TenantAdminPage.test.tsx
import { render, screen } from '@testing-library/react'
import { TenantAdminPage } from '../pages/TenantAdminPage'

test('renders 4 tabs: Branding, Users, API Keys, Audit Log', () => {
  render(<TenantAdminPage />)
  expect(screen.getByText('Branding')).toBeInTheDocument()
  expect(screen.getByText('Users')).toBeInTheDocument()
  expect(screen.getByText('API Keys')).toBeInTheDocument()
  expect(screen.getByText('Audit Log')).toBeInTheDocument()
})
```

Run: `npm test -- TenantAdminPage.test.tsx`
Expected: FAIL

- [ ] **Step 2: Implement `useTenantBranding.ts`**

```typescript
// hooks/useTenantBranding.ts
import { useEffect } from 'react'
import { useAuthStore } from '../context/authStore'
import api from '../services/api'

export function useTenantBranding() {
  const { user, setBranding } = useAuthStore()
  
  useEffect(() => {
    if (!user?.tenant_id) return
    api.get(`/tenant/branding`).then(res => {
      if (res.data) {
        setBranding(res.data)
        applyBranding(res.data)
      }
    })
  }, [user?.tenant_id])
  
  return null
}

function applyBranding(branding: any) {
  const root = document.documentElement
  if (branding.primary_color) root.style.setProperty('--brand-primary', branding.primary_color)
  if (branding.secondary_color) root.style.setProperty('--brand-secondary', branding.secondary_color)
  if (branding.logo_url) root.style.setProperty('--brand-logo', `url(${branding.logo_url})`)
  if (branding.company_name) root.style.setProperty('--brand-name', `"${branding.company_name}"`)
}
```

- [ ] **Step 3: Implement `TenantAdminPage.tsx` with 4 tabs**

Tab 1: Branding — `TenantBrandingForm` (ColorPicker, ImageUpload, preview)
Tab 2: Users — `TenantUserTable` (Table, InviteModal, RoleSelect, DeleteConfirm)
Tab 3: API Keys — `TenantApiKeyTable` (Table, CreateModal showing secret once, RevokeConfirm)
Tab 4: Audit Log — `TenantAuditLogTable` (DateRangePicker, CategoryFilter, pagination)

- [ ] **Step 4: Add route in `App.tsx`**

```typescript
import TenantAdminPage from './pages/TenantAdminPage'
// Inside RequireUW routes:
<Route path="tenant-admin" element={<TenantAdminPage />} />
```

- [ ] **Step 5: Call `useTenantBranding()` in `App.tsx` bootstrap**

Add inside `<RequireUW>` component before routes.

- [ ] **Step 6: Run test & commit**

---

### Task 7: Frontend Components — Branding Form

**Files:**
- Create: `/opt/riskuw/frontend/src/components/TenantBrandingForm.tsx`
- Test: `/opt/riskuw/frontend/src/__tests__/TenantBrandingForm.test.tsx`

**Interfaces:**
- Consumes: `useTenantBranding` hook, PUT `/tenant/branding`
- Produces: Form with live preview

- [ ] **Step 1: Write failing test** (renders color pickers, logo upload, preview box)
- [ ] **Step 2: Implement component** using AntD `ColorPicker`, `Upload`, `Form`
- [ ] **Step 3: Test & commit**

---

### Task 8: Frontend Components — Users Table

**Files:**
- Create: `/opt/riskuw/frontend/src/components/TenantUserTable.tsx`
- Create: `/opt/riskuw/frontend/src/components/InviteUserModal.tsx`
- Test: `/opt/riskuw/frontend/src/__tests__/TenantUserTable.test.tsx`

- [ ] **Steps 1-3: Test → Implement → Commit**

Features: List users, Invite modal (email + role select), Role change dropdown, Soft delete confirm

---

### Task 9: Frontend Components — API Keys Table

**Files:**
- Create: `/opt/riskuw/frontend/src/components/TenantApiKeyTable.tsx`
- Create: `/opt/riskuw/frontend/src/components/CreateApiKeyModal.tsx`
- Test: `/opt/riskuw/frontend/src/__tests__/TenantApiKeyTable.test.tsx`

- [ ] **Steps 1-3: Test → Implement → Commit**

Critical: CreateModal shows secret **once** with copy button; never shown again. List shows masked prefix only.

---

### Task 10: Frontend Components — Audit Log Table

**Files:**
- Create: `/opt/riskuw/frontend/src/components/TenantAuditLogTable.tsx`
- Test: `/opt/riskuw/frontend/src/__tests__/TenantAuditLogTable.test.tsx`

- [ ] **Steps 1-3: Test → Implement → Commit**

Features: DateRangePicker, Category/Outcome filters, Search, Pagination (50/page), CSV export button

---

### Task 11: Integration Test — Full Tenant Admin Flow

**Files:**
- Create: `/opt/riskuw/tests/integration/test_tenant_admin_flow.py`

**Interfaces:**
- Consumes: All backend endpoints + frontend routes
- Produces: End-to-end verification

- [ ] **Step 1: Write integration test**

```python
def test_full_tenant_admin_flow():
    """Admin can: view branding, update branding, invite user, create API key, view audit log."""
    # 1. Login as admin
    # 2. GET /tenant/branding → empty
    # 3. PUT /tenant/branding → success
    # 4. GET /tenant/branding → returns updated
    # 5. POST /tenant/users/invite → user created with invited_at, must_change_password
    # 6. POST /tenant/api-keys → returns secret once
    # 7. GET /tenant/api-keys → masked only
    # 8. GET /tenant/audit-log → returns events
```

- [ ] **Step 2: Run integration test**
- [ ] **Step 3: Commit**

---

### Task 12: Migration — Deprecate Old `tenant.branding` and `tenant.api_key_hash`

**Files:**
- Create: `/opt/riskuw/migrations/V095__deprecate_tenant_branding_api_key.sql`
- Test: `/opt/riskuw/tests/test_migration_v095.py`

**Interfaces:**
- Consumes: `tenant` table (existing columns)
- Produces: Data migration to new tables, column deprecation

- [ ] **Step 1: Write failing test** (verifies data migrated, old columns nullable)
- [ ] **Step 2: Implement migration**

```sql
-- Migrate tenant.branding jsonb → tenant_branding
INSERT INTO tenant_branding (tenant_id, logo_url, primary_color, secondary_color, 
                             favicon_url, company_name, support_email, updated_at, updated_by)
SELECT id, 
       branding->>'logo_url',
       branding->>'primary_color',
       branding->>'secondary_color',
       branding->>'favicon_url',
       branding->>'company_name',
       branding->>'support_email',
       now(),
       'migration'
FROM tenant 
WHERE branding IS NOT NULL AND branding != '{}'::jsonb
ON CONFLICT (tenant_id) DO NOTHING;

-- Migrate tenant.api_key_hash → api_key (if exists)
INSERT INTO api_key (tenant_id, name, key_hash, key_prefix, scopes, created_by, created_at)
SELECT id, 'Migrated API Key', api_key_hash, 'ruw_migrated_', '{}', 'migration', now()
FROM tenant WHERE api_key_hash IS NOT NULL
ON CONFLICT DO NOTHING;

-- Make old columns nullable (deprecate, don't drop yet for rollback safety)
ALTER TABLE tenant ALTER COLUMN branding DROP NOT NULL;
ALTER TABLE tenant ALTER COLUMN api_key_hash DROP NOT NULL;
```

- [ ] **Step 3: Run & commit**

---

## Execution Handoff

**Plan complete and saved to** `docs/superpowers/plans/2026-11-19-sprint2-tenant-self-service.md`

**Recommended approach:** Native (inline execution) — tasks have clear sequential dependencies (DB → backend routers → frontend components → integration). A fresh reviewer at the end will catch cross-cutting issues.

**Estimated effort:** 12 tasks × ~45 min = ~9 hours. Can run in one session with TDD.

**Start with:** Task 1 (migration) — run the failing test first.