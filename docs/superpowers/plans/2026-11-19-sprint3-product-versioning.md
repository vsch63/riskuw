# Sprint 3: Product Versioning Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement product versioning with config snapshots, diff UI, rollback, and audit trail — enabling enterprise prospects to track, compare, and revert product configuration changes.

**Architecture:**
- Backend: New `product_version` table, snapshot service (`get_full_product_graph`), version endpoints, rollback service
- Frontend: New "Versions" tab in ProductConfigPage with version list, diff viewer, rollback modal
- Auth: Reuse existing admin role gate; all endpoints tenant-scoped via RLS

**Tech Stack:** FastAPI + React 18 + Ant Design + PostgreSQL (RLS via `tenant_id`), TypeScript, Vite

**Spec:** /opt/riskuw/docs/superpowers/specs/2026-11-19-enterprise-readiness-sprints-design.md (Sprint 3 section)

---

## Global Constraints

- Multi-tenancy via row-level security (`tenant_id`) — all new tables must include it
- JWT authentication with roles: super_admin > admin > underwriter > agent
- Database: Migrations only (no raw SQL in code), pgvector for embeddings
- Frontend: Ant Design, React 18, Vite, TypeScript
- No new external dependencies without justification
- Snapshot = full JSONB of product + related tables (rules, thresholds, build_table, formulas, uw_scales)
- Version GC: keep last 100 versions per product; cron job deletes older
- Rollback creates new version (immutable history)
- Diff shows all related tables with dot notation paths (e.g., `thresholds.stp_threshold`)

---

## Review Focus

1. **Cross-tenant version leakage** — Version endpoint accidentally returns other tenant's versions (test: admin from tenant A cannot read tenant B's versions)
2. **Snapshot completeness** — Snapshot misses a related table (test: diff shows field that changed in `uw_scales` but snapshot didn't capture it)
3. **Rollback atomicity** — Partial rollback leaves product in inconsistent state (test: rollback fails mid-way, all changes rolled back via transaction)
4. **Diff accuracy** — Deep diff produces false positives/negatives (test: known changes detected, unchanged fields not flagged)
5. **Version GC safety** — GC deletes versions referenced by audit trail (test: versions with audit events retained even if >100)

---

## Task Breakdown

### Task 1: Database Migration — Product Version Table

**Files:**
- Create: `/opt/riskuw/migrations/V096__product_versioning.sql`
- Test: `/opt/riskuw/tests/test_migration_v096.py`

**Interfaces:**
- Produces: Table `product_version` with columns: `id`, `tenant_id`, `product_code`, `version_number`, `snapshot`, `changed_by`, `change_reason`, `created_at`, `deleted_at`
- Produces: Index `idx_product_version_lookup` on `(tenant_id, product_code)`
- Produces: Unique constraint on `(tenant_id, product_code, version_number)`

- [ ] **Step 1: Write the failing test**

```python
def test_migration_creates_product_version_table():
    """V096 creates product_version table with correct schema."""
    from database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'product_version'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        assert 'id' in cols and cols['id'] == 'uuid'
        assert 'tenant_id' in cols
        assert 'product_code' in cols and cols['product_code'] == 'character varying'
        assert 'version_number' in cols and cols['version_number'] == 'integer'
        assert 'snapshot' in cols and cols['snapshot'] == 'jsonb'
        assert 'changed_by' in cols
        assert 'change_reason' in cols
        assert 'created_at' in cols
        assert 'deleted_at' in cols
        
        # Check unique constraint
        cur.execute("""
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'product_version'::regclass
              AND contype = 'u'
        """)
        constraints = [r['conname'] for r in cur.fetchall()]
        assert any('tenant_id' in c and 'product_code' in c and 'version_number' in c for c in constraints)
        
        # Check index
        cur.execute("""
            SELECT indexname FROM pg_indexes
            WHERE tablename = 'product_version' AND indexname = 'idx_product_version_lookup'
        """)
        assert cur.fetchone() is not None
        
        cur.close()
    finally:
        release(conn)
```

Run: `pytest tests/test_migration_v096.py::test_migration_creates_product_version_table -v`
Expected: FAIL (migration doesn't exist)

- [ ] **Step 2: Implement migration `V096__product_versioning.sql`**

```sql
-- Product version snapshots
CREATE TABLE product_version (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    product_code varchar(20) NOT NULL,
    version_number int NOT NULL,  -- 1, 2, 3... per product
    snapshot jsonb NOT NULL,      -- Full product config at that point
    changed_by uuid REFERENCES uw_user(id),
    change_reason text,           -- Required for audit
    created_at timestamptz DEFAULT now(),
    deleted_at timestamptz,       -- Soft delete for GC safety
    UNIQUE (tenant_id, product_code, version_number)
);
CREATE INDEX idx_product_version_lookup ON product_version(tenant_id, product_code);

-- RLS policy
ALTER TABLE product_version ENABLE ROW LEVEL SECURITY;
CREATE POLICY product_version_isolation ON product_version
    USING (tenant_id = current_setting('app.current_tenant_id')::uuid);
```

- [ ] **Step 3: Run migration and verify**

Run: `docker compose exec -T postgres psql -U uw_user -d riskuw -f /docker-entrypoint-initdb.d/V096__product_versioning.sql`
Run: `pytest tests/test_migration_v096.py::test_migration_creates_product_version_table -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add migrations/V096__product_versioning.sql tests/test_migration_v096.py
git commit -m "feat: V096 migration - product_version table for config snapshots"
```

---

### Task 2: Backend Service — Full Product Graph & Snapshot Creation

**Files:**
- Create: `/opt/riskuw/backend/services/product_snapshot.py`
- Modify: `/opt/riskuw/backend/routers/products.py` (call snapshot after create/update)
- Test: `/opt/riskuw/tests/test_product_snapshot.py`

**Interfaces:**
- Consumes: `products`, `product_rules`, `product_thresholds`, `product_build_table`, `product_formulas`, `uw_scales` tables
- Produces: `get_full_product_graph(conn, tenant_id, product_code) -> dict`
- Produces: `create_product_snapshot(conn, tenant_id, product_code, changed_by, reason) -> int` (returns version_number)

- [ ] **Step 1: Write failing tests**

```python
def test_get_full_product_graph_returns_complete_structure():
    """get_full_product_graph returns all related tables."""
    from backend.services.product_snapshot import get_full_product_graph
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        result = get_full_product_graph(conn, "00000000-0000-0000-0000-000000000001", "IND-TERM-20")
        # Core product fields
        assert "product" in result
        assert result["product"]["product_code"] == "IND-TERM-20"
        # Related tables
        assert "rules" in result and isinstance(result["rules"], list)
        assert "thresholds" in result and isinstance(result["thresholds"], list)
        assert "build_table" in result and isinstance(result["build_table"], list)
        assert "formulas" in result and isinstance(result["formulas"], list)
        assert "uw_scales" in result and isinstance(result["uw_scales"], list)
    finally:
        release(conn)

def test_create_product_snapshot_returns_version_number():
    """create_product_snapshot inserts row and returns version number."""
    from backend.services.product_snapshot import create_product_snapshot
    from backend.database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        version = create_product_snapshot(conn, "00000000-0000-0000-0000-000000000001", "IND-TERM-20", "admin", "test snapshot")
        assert isinstance(version, int)
        assert version >= 1
        
        # Verify it's in DB
        cur = conn.cursor()
        cur.execute("SELECT version_number, snapshot FROM product_version WHERE tenant_id=%s::uuid AND product_code=%s AND version_number=%s",
                    ("00000000-0000-0000-0000-000000000001", "IND-TERM-20", version))
        row = cur.fetchone()
        cur.close()
        assert row is not None
        assert row['snapshot']['product']['product_code'] == "IND-TERM-20"
    finally:
        release(conn)
```

Run: `pytest tests/test_product_snapshot.py -v`
Expected: FAIL (service doesn't exist)

- [ ] **Step 2: Implement `product_snapshot.py`**

```python
"""
backend/services/product_snapshot.py
──────────────────────────────────
Full product graph aggregation + version snapshot creation.
"""

from __future__ import annotations
import json
from typing import Any
from backend.database import get_conn, release_conn


def get_full_product_graph(conn, tenant_id: str, product_code: str) -> dict[str, Any]:
    """Fetch complete product configuration as nested dict."""
    cur = conn.cursor()
    try:
        # Core product
        cur.execute("""
            SELECT * FROM products 
            WHERE tenant_id = %s::uuid AND product_code = %s
        """, (tenant_id, product_code))
        product = cur.fetchone()
        if not product:
            raise ValueError(f"Product {product_code} not found for tenant {tenant_id}")
        
        # Rules
        cur.execute("""
            SELECT * FROM product_rules 
            WHERE tenant_id = %s::uuid AND product_code = %s
            ORDER BY rule_order
        """, (tenant_id, product_code))
        rules = cur.fetchall()
        
        # Thresholds
        cur.execute("""
            SELECT * FROM product_thresholds 
            WHERE tenant_id = %s::uuid AND product_code = %s
        """, (tenant_id, product_code))
        thresholds = cur.fetchall()
        
        # Build table
        cur.execute("""
            SELECT * FROM product_build_table 
            WHERE tenant_id = %s::uuid AND product_code = %s
            ORDER BY age_band, gender, tobacco_status
        """, (tenant_id, product_code))
        build_table = cur.fetchall()
        
        # Formulas
        cur.execute("""
            SELECT * FROM product_formulas 
            WHERE tenant_id = %s::uuid AND product_code = %s
        """, (tenant_id, product_code))
        formulas = cur.fetchall()
        
        # UW Scales
        cur.execute("""
            SELECT * FROM uw_scales 
            WHERE tenant_id = %s::uuid AND product_code = %s
            ORDER BY scale_name
        """, (tenant_id, product_code))
        uw_scales = cur.fetchall()
        
        cur.close()
        
        return {
            "product": dict(product) if product else {},
            "rules": [dict(r) for r in rules],
            "thresholds": [dict(r) for r in thresholds],
            "build_table": [dict(r) for r in build_table],
            "formulas": [dict(r) for r in formulas],
            "uw_scales": [dict(r) for r in uw_scales],
        }
    finally:
        pass  # conn released by caller


def get_next_version(conn, tenant_id: str, product_code: str) -> int:
    """Get next version number for product."""
    cur = conn.cursor()
    try:
        cur.execute("""
            SELECT COALESCE(MAX(version_number), 0) + 1 as next_version
            FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND deleted_at IS NULL
        """, (tenant_id, product_code))
        row = cur.fetchone()
        cur.close()
        return row['next_version']
    finally:
        pass


def create_product_snapshot(conn, tenant_id: str, product_code: str, changed_by: str, change_reason: str) -> int:
    """Create a new version snapshot of the full product graph."""
    version = get_next_version(conn, tenant_id, product_code)
    graph = get_full_product_graph(conn, tenant_id, product_code)
    
    # Serialize snapshot
    snapshot_json = json.dumps(graph, default=str)
    
    # Look up changed_by user UUID
    cur = conn.cursor()
    try:
        cur.execute("SELECT id FROM uw_user WHERE username = %s AND tenant_id = %s::uuid",
                    (changed_by, tenant_id))
        user_row = cur.fetchone()
        changed_by_uuid = user_row['id'] if user_row else None
        
        cur.execute("""
            INSERT INTO product_version (tenant_id, product_code, version_number, snapshot, changed_by, change_reason)
            VALUES (%s::uuid, %s, %s, %s::jsonb, %s, %s)
        """, (tenant_id, product_code, version, snapshot_json, changed_by_uuid, change_reason))
        cur.close()
        return version
    finally:
        pass
```

- [ ] **Step 3: Modify `products.py` to call snapshot after create/update**

In `create_product()` and `update_product()`, after successful commit:
```python
from backend.services.product_snapshot import create_product_snapshot
create_product_snapshot(conn, current.tenant_id, product_code, current.username, "Product created" / "Product updated")
```

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_product_snapshot.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/services/product_snapshot.py backend/routers/products.py tests/test_product_snapshot.py
git commit -m "feat: product snapshot service + auto-snapshot on create/update"
```

---

### Task 3: Backend Router — Product Version Endpoints

**Files:**
- Create: `/opt/riskuw/backend/routers/product_versions.py`
- Modify: `/opt/riskuw/backend/main.py` (register router)
- Test: `/opt/riskuw/tests/test_product_versions.py`

**Interfaces:**
- Consumes: `product_version` table, `CurrentUser` (admin role)
- Produces: GET `/products/{code}/versions`, GET `/products/{code}/versions/{version}`, GET `/products/{code}/versions/diff`, POST `/products/{code}/versions/{version}/rollback`

- [ ] **Step 1: Write failing tests**

```python
def test_list_versions_returns_version_list():
    """GET /products/{code}/versions returns list of versions."""
    from backend.routers.product_versions import list_versions
    from backend.deps import TokenData
    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    result = list_versions("IND-TERM-20", current)
    assert isinstance(result, list)
    for v in result:
        assert "version_number" in v
        assert "created_at" in v
        assert "changed_by" in v
        assert "change_reason" in v

def test_get_version_returns_full_snapshot():
    """GET /products/{code}/versions/{version} returns full snapshot."""
    from backend.routers.product_versions import get_version
    from backend.deps import TokenData
    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    result = get_version("IND-TERM-20", 1, current)
    assert result["version_number"] == 1
    assert "snapshot" in result
    assert result["snapshot"]["product"]["product_code"] == "IND-TERM-20"

def test_diff_versions_returns_field_changes():
    """GET /products/{code}/versions/diff?from=1&to=2 returns field-level diff."""
    from backend.routers.product_versions import diff_versions
    from backend.deps import TokenData
    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    result = diff_versions("IND-TERM-20", 1, 2, current)
    assert "from_version" in result
    assert "to_version" in result
    assert "changes" in result
    assert isinstance(result["changes"], list)
    for change in result["changes"]:
        assert "field" in change
        assert "old_value" in change
        assert "new_value" in change
        assert "change_type" in change  # 'added', 'removed', 'changed'

def test_rollback_creates_new_version():
    """POST /products/{code}/versions/{version}/rollback creates new version."""
    from backend.routers.product_versions import rollback_version
    from backend.deps import TokenData
    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    result = rollback_version("IND-TERM-20", 1, {"reason": "Rollback to v1"}, current)
    assert "version_number" in result
    assert result["version_number"] > 1
    assert "rollback_from_version" in result
    assert result["rollback_from_version"] == 1
```

Run: `pytest tests/test_product_versions.py -v`
Expected: FAIL (router doesn't exist)

- [ ] **Step 2: Implement `product_versions.py`**

```python
"""
backend/routers/product_versions.py
──────────────────────────────────────
GET    /products/{code}/versions          — list versions (admin)
GET    /products/{code}/versions/{ver}    — get full snapshot (admin)
GET    /products/{code}/versions/diff     — field-level diff (admin)
POST   /products/{code}/versions/{ver}/rollback — rollback to version (admin)
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel, Field
from typing import Optional
from backend.deps import CurrentUser
from backend.services.product_snapshot import get_full_product_graph
import json


router = APIRouter(prefix="/products", tags=["products"])


class RollbackRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)


def _get_db():
    from backend.database import get_conn, release_conn
    return get_conn(), release_conn


def _row(r): return dict(r) if hasattr(r, "keys") else dict(r)


def _deep_diff(obj1: Any, obj2: Any, path: str = "") -> list[dict]:
    """Recursively diff two JSON objects."""
    changes = []
    
    if isinstance(obj1, dict) and isinstance(obj2, dict):
        all_keys = set(obj1.keys()) | set(obj2.keys())
        for key in all_keys:
            new_path = f"{path}.{key}" if path else key
            if key not in obj1:
                changes.append({"field": new_path, "old_value": None, "new_value": obj2[key], "change_type": "added"})
            elif key not in obj2:
                changes.append({"field": new_path, "old_value": obj1[key], "new_value": None, "change_type": "removed"})
            else:
                changes.extend(_deep_diff(obj1[key], obj2[key], new_path))
    elif isinstance(obj1, list) and isinstance(obj2, list):
        # Simple list diff - compare by index
        max_len = max(len(obj1), len(obj2))
        for i in range(max_len):
            new_path = f"{path}[{i}]"
            if i >= len(obj1):
                changes.append({"field": new_path, "old_value": None, "new_value": obj2[i], "change_type": "added"})
            elif i >= len(obj2):
                changes.append({"field": new_path, "old_value": obj1[i], "new_value": None, "change_type": "removed"})
            else:
                changes.extend(_deep_diff(obj1[i], obj2[i], new_path))
    else:
        # Primitive values
        if obj1 != obj2:
            changes.append({"field": path, "old_value": obj1, "new_value": obj2, "change_type": "changed"})
    
    return changes


@router.get("/{product_code}/versions")
def list_versions(product_code: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, version_number, created_at, changed_by, change_reason
            FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND deleted_at IS NULL
            ORDER BY version_number DESC
        """, (current.tenant_id, product_code))
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


@router.get("/{product_code}/versions/{version_number}")
def get_version(product_code: str, version_number: int, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT * FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND version_number = %s AND deleted_at IS NULL
        """, (current.tenant_id, product_code, version_number))
        row = cur.fetchone()
        cur.close()
        if not row:
            raise HTTPException(404, "Version not found")
        result = _row(row)
        # Parse snapshot JSON
        result["snapshot"] = json.loads(result["snapshot"]) if isinstance(result["snapshot"], str) else result["snapshot"]
        return result
    finally:
        release(conn)


@router.get("/{product_code}/versions/diff")
def diff_versions(product_code: str, from_version: int = Query(..., ge=1), to_version: int = Query(..., ge=1), current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    if from_version == to_version:
        raise HTTPException(400, "from_version and to_version must be different")
    
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Fetch both snapshots
        cur.execute("""
            SELECT snapshot FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND version_number IN (%s, %s) AND deleted_at IS NULL
        """, (current.tenant_id, product_code, from_version, to_version))
        rows = cur.fetchall()
        cur.close()
        
        if len(rows) != 2:
            raise HTTPException(404, "One or both versions not found")
        
        snapshots = {r['version_number']: json.loads(r['snapshot']) if isinstance(r['snapshot'], str) else r['snapshot'] for r in rows}
        from_snap = snapshots.get(from_version)
        to_snap = snapshots.get(to_version)
        
        if not from_snap or not to_snap:
            raise HTTPException(404, "One or both versions not found")
        
        changes = _deep_diff(from_snap, to_snap)
        
        return {
            "from_version": from_version,
            "to_version": to_version,
            "changes": changes,
            "total_changes": len(changes)
        }
    finally:
        release(conn)


@router.post("/{product_code}/versions/{version_number}/rollback")
def rollback_version(product_code: str, version_number: int, body: RollbackRequest, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    
    conn, release = _get_db()
    try:
        cur = conn.cursor()
        # Get target snapshot
        cur.execute("""
            SELECT snapshot FROM product_version
            WHERE tenant_id = %s::uuid AND product_code = %s AND version_number = %s AND deleted_at IS NULL
        """, (current.tenant_id, product_code, version_number))
        row = cur.fetchone()
        if not row:
            cur.close()
            raise HTTPException(404, "Version not found")
        
        target_snapshot = json.loads(row['snapshot']) if isinstance(row['snapshot'], str) else row['snapshot']
        
        # Apply snapshot to all tables in single transaction
        # This is the core rollback logic - reuses existing upsert patterns
        from backend.routers.products import _upsert_product, _upsert_rules, _upsert_thresholds, _upsert_build_table, _upsert_formulas, _upsert_uw_scales
        
        # Update core product
        product_data = target_snapshot.get("product", {})
        if product_data:
            # Remove auto fields
            product_data.pop("id", None)
            product_data.pop("created_at", None)
            product_data.pop("updated_at", None)
            product_data.pop("version", None)
            _upsert_product(cur, current.tenant_id, product_code, product_data, current.username)
        
        # Update rules
        _upsert_rules(cur, current.tenant_id, product_code, target_snapshot.get("rules", []), current.username)
        
        # Update thresholds
        _upsert_thresholds(cur, current.tenant_id, product_code, target_snapshot.get("thresholds", []), current.username)
        
        # Update build table
        _upsert_build_table(cur, current.tenant_id, product_code, target_snapshot.get("build_table", []), current.username)
        
        # Update formulas
        _upsert_formulas(cur, current.tenant_id, product_code, target_snapshot.get("formulas", []), current.username)
        
        # Update uw_scales
        _upsert_uw_scales(cur, current.tenant_id, product_code, target_snapshot.get("uw_scales", []), current.username)
        
        conn.commit()
        
        # Create new version from rollback
        from backend.services.product_snapshot import create_product_snapshot
        new_version = create_product_snapshot(conn, current.tenant_id, product_code, current.username, 
                                               f"Rollback to version {version_number}: {body.reason}")
        
        cur.close()
        return {
            "version_number": new_version,
            "rollback_from_version": version_number,
            "message": f"Product rolled back to version {version_number}, created new version {new_version}"
        }
    except Exception as e:
        conn.rollback()
        raise
    finally:
        release(conn)
```

- [ ] **Step 3: Register router in `main.py`**

Add: `from routers.product_versions import router as product_versions_router`
Add: `app.include_router(product_versions_router)`

- [ ] **Step 4: Run tests**

Run: `pytest tests/test_product_versions.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/routers/product_versions.py backend/main.py tests/test_product_versions.py
git commit -m "feat: product version endpoints (list, get, diff, rollback)"
```

---

### Task 4: Frontend — Product Version List Component

**Files:**
- Create: `/opt/riskuw/frontend/src/components/ProductVersionList.tsx`
- Test: `/opt/riskuw/frontend/src/__tests__/ProductVersionList.test.tsx`

**Interfaces:**
- Consumes: `GET /products/{code}/versions`, `useAuthStore`
- Produces: Version table with columns: Version, Date, Author, Reason, Actions

- [ ] **Step 1: Write failing test**

```typescript
// ProductVersionList.test.tsx
import { render, screen } from '@testing-library/react'
import { ProductVersionList } from '../components/ProductVersionList'

test('renders version table with columns', () => {
  render(<ProductVersionList productCode="IND-TERM-20" />)
  expect(screen.getByText('Version')).toBeInTheDocument()
  expect(screen.getByText('Date')).toBeInTheDocument()
  expect(screen.getByText('Author')).toBeInTheDocument()
  expect(screen.getByText('Reason')).toBeInTheDocument()
  expect(screen.getByText('Actions')).toBeInTheDocument()
})
```

Run: `npm test -- ProductVersionList.test.tsx`
Expected: FAIL

- [ ] **Step 2: Implement component**

Uses AntD `Table`, `Button`, `Popconfirm` for delete/GC actions. Version numbers link to diff view.

- [ ] **Step 3: Test & commit**

---

### Task 5: Frontend — Product Version Diff Component

**Files:**
- Create: `/opt/riskuw/frontend/src/components/ProductVersionDiff.tsx`
- Test: `/opt/riskuw/frontend/src/__tests__/ProductVersionDiff.test.tsx`

**Interfaces:**
- Consumes: `GET /products/{code}/versions/diff?from={v1}&to={v2}`
- Produces: Side-by-side diff view with field cards

- [ ] **Step 1: Write failing test** (renders diff with added/removed/changed badges)
- [ ] **Step 2: Implement component** using AntD `Collapse`, `Descriptions`, `Badge` for change types
- [ ] **Step 3: Test & commit**

---

### Task 6: Frontend — Rollback Confirm Modal

**Files:**
- Create: `/opt/riskuw/frontend/src/components/RollbackConfirmModal.tsx`
- Test: `/opt/riskuw/frontend/src/__tests__/RollbackConfirmModal.test.tsx`

**Interfaces:**
- Consumes: Diff result, `POST /products/{code}/versions/{ver}/rollback`
- Produces: Modal showing diff summary, reason input, confirm button

- [ ] **Step 1: Write failing test** (renders diff preview, reason field, confirm)
- [ ] **Step 2: Implement component** with `Form`, `TextArea`, diff summary cards
- [ ] **Step 3: Test & commit**

---

### Task 7: Frontend — Integrate Versions Tab into ProductConfigPage

**Files:**
- Modify: `/opt/riskuw/frontend/src/pages/ProductConfigPage.tsx` (add Versions tab)
- Modify: `/opt/riskuw/frontend/src/services/api.ts` (add version API calls)
- Test: `/opt/riskuw/frontend/src/__tests__/ProductConfigPage.test.tsx` (verify tab exists)

**Interfaces:**
- Consumes: All version components
- Produces: 5th tab "Versions" in product config page

- [ ] **Step 1: Write failing test** (renders 5 tabs including Versions)
- [ ] **Step 2: Add Versions tab** with `ProductVersionList`, `ProductVersionDiff`, `RollbackConfirmModal`
- [ ] **Step 3: Add API methods** in `api.ts`: `listVersions`, `getVersion`, `diffVersions`, `rollbackVersion`
- [ ] **Step 4: Test & commit**

---

### Task 8: Version GC Cron Job

**Files:**
- Create: `/opt/riskuw/backend/scripts/gc_product_versions.py`
- Create: `/opt/riskuw/migrations/V097__version_gc_cron.sql` (if needed for pg_cron)
- Test: `/opt/riskuw/tests/test_version_gc.py`

**Interfaces:**
- Consumes: `product_version` table, `audit_trail` (to check for referenced versions)
- Produces: Soft-deletes versions > 100 per product, unless referenced by audit

- [ ] **Step 1: Write failing test** (GC deletes old versions, keeps referenced ones)
- [ ] **Step 2: Implement GC script**

```python
# gc_product_versions.py
def gc_product_versions(max_versions: int = 100):
    """Keep last N versions per product; soft-delete older unless referenced by audit."""
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        # Find versions to delete: older than N per product, no audit references
        cur.execute("""
            WITH ranked AS (
                SELECT id, tenant_id, product_code, version_number,
                       ROW_NUMBER() OVER (PARTITION BY tenant_id, product_code ORDER BY version_number DESC) as rn
                FROM product_version
                WHERE deleted_at IS NULL
            ),
            referenced AS (
                SELECT DISTINCT entity_ref FROM audit_trail
                WHERE entity_ref LIKE 'product_version:%'
            )
            UPDATE product_version pv
            SET deleted_at = now()
            FROM ranked r
            WHERE pv.id = r.id
              AND r.rn > %s
              AND pv.id NOT IN (SELECT id FROM referenced)
        """, (max_versions,))
        conn.commit()
        deleted = cur.rowcount
        cur.close()
        return deleted
    finally:
        release(conn)
```

- [ ] **Step 3: Add to cron** (via pg_cron or external scheduler)
- [ ] **Step 4: Test & commit**

---

### Task 9: Integration Test — Full Product Versioning Flow

**Files:**
- Create: `/opt/riskuw/tests/integration/test_product_versioning_flow.py`

**Interfaces:**
- Consumes: All version endpoints + product create/update
- Produces: End-to-end verification

- [ ] **Step 1: Write integration test**

```python
def test_full_product_versioning_flow():
    """Admin can: create product → update product → list versions → diff → rollback."""
    # 1. Create product (auto-creates v1)
    # 2. Update product (auto-creates v2)
    # 3. List versions → [2, 1]
    # 4. Diff v1 vs v2 → shows changes
    # 5. Rollback to v1 → creates v3 with v1's config
    # 6. List versions → [3, 2, 1]
    # 7. v3 snapshot matches v1 snapshot
```

- [ ] **Step 2: Run integration test**
- [ ] **Step 3: Commit**

---

## Execution Handoff

**Plan complete and saved to** `docs/superpowers/plans/2026-11-19-sprint3-product-versioning.md`

**Recommended approach:** Native (inline execution) — tasks have clear sequential dependencies (DB → service → router → frontend → integration). A fresh reviewer at the end will catch cross-cutting issues.

**Estimated effort:** 9 tasks × ~60 min = ~9 hours. Can run in one session with TDD.

**Start with:** Task 1 (migration) — run the failing test first.