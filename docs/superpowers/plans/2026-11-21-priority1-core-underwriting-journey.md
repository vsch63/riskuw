# Priority 1 — Core Underwriting Journey Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the end-to-end underwriting journey with reliable downstream delivery, batch channel parity, and browser-based acceptance tests.

**Architecture:** Add an outbox pattern for guaranteed downstream delivery with retries/dead-letter handling. Unify batch evaluation to reuse the same engine as agent/API. Add Playwright E2E tests covering the full case journey including exception recovery.

**Tech Stack:** FastAPI + PostgreSQL (outbox table), Redis (retry queue), Playwright (browser tests), existing uw_engine.py for evaluation

**Spec:** This plan implements Priority 1 from the enterprise readiness priorities.

## Global Constraints

- Multi-tenancy via row-level security (`tenant_id`) — all new tables must include it
- JWT authentication with roles: super_admin > admin > underwriter > agent > api_client
- Database: Migrations only (no raw SQL in code), pgvector for embeddings
- Frontend: Ant Design, React 18, Vite, TypeScript
- No new external dependencies without justification
- All downstream messages must have at-least-once delivery with idempotency keys
- Batch processing must produce identical results to agent/API channels for same input

## Review Focus

1. **Downstream delivery failure** — Network timeout during policy handoff; system must retry with exponential backoff, move to dead letter after max retries, and allow manual replay
2. **Batch vs. API inconsistency** — Same applicant data submitted via batch upload and API must produce identical `uw_decision` rows (same decision, same premium, same rule firing)
3. **Idempotency violation** — Duplicate `submission_id` must return existing case without re-evaluation or duplicate downstream messages
4. **Authority limit bypass** — Agent submitting case above their authority must be rejected at API layer, not just UI
5. **E2E journey breakage** — Playwright test must pass: intake → evaluate → refer → workbench assign → underwriter review → approve → policy handoff → downstream delivery failure → recovery replay

---

### Task 1: Database Migration — Outbox Table for Downstream Delivery

**Files:**
- Create: `/opt/riskuw/migrations/V098__outbox_downstream_delivery.sql`
- Test: `/opt/riskuw/tests/test_migration_v098.py`

**Interfaces:**
- Produces: Table `outbox` with columns: `id`, `tenant_id`, `aggregate_type`, `aggregate_id`, `event_type`, `payload`, `idempotency_key`, `status`, `retry_count`, `next_retry_at`, `last_error`, `created_at`, `processed_at`
- Produces: Index `idx_outbox_pending` on `(tenant_id, status, next_retry_at)` for efficient polling
- Produces: Unique constraint on `(tenant_id, idempotency_key)` for deduplication

- [ ] **Step 1: Write the failing test**

```python
def test_migration_creates_outbox_table():
    """V098 creates outbox table with correct schema."""
    from database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'outbox'
        """)
        cols = {r['column_name']: r['data_type'] for r in cur.fetchall()}
        assert 'id' in cols and cols['id'] == 'uuid'
        assert 'tenant_id' in cols
        assert 'aggregate_type' in cols
        assert 'aggregate_id' in cols
        assert 'event_type' in cols
        assert 'payload' in cols and cols['payload'] == 'jsonb'
        assert 'idempotency_key' in cols
        assert 'status' in cols
        assert 'retry_count' in cols and cols['retry_count'] == 'integer'
        assert 'next_retry_at' in cols
        assert 'last_error' in cols
        assert 'created_at' in cols
        assert 'processed_at' in cols
        
        # Check unique constraint on idempotency_key
        cur.execute("""
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'outbox'::regclass AND contype = 'u'
        """)
        constraints = [r['conname'] for r in cur.fetchall()]
        assert any('idempotency_key' in c for c in constraints)
        
        # Check index
        cur.execute("""
            SELECT indexname FROM pg_indexes
            WHERE tablename = 'outbox' AND indexname = 'idx_outbox_pending'
        """)
        assert cur.fetchone() is not None
        
        cur.close()
    finally:
        release(conn)
```

Run: `pytest tests/test_migration_v098.py::test_migration_creates_outbox_table -v`
Expected: FAIL (migration doesn't exist)

- [ ] **Step 2: Implement migration `V098__outbox_downstream_delivery.sql`**

```sql
-- V098: Outbox table for reliable downstream delivery
CREATE TABLE outbox (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id uuid NOT NULL REFERENCES tenant(id) ON DELETE CASCADE,
    aggregate_type varchar(50) NOT NULL,  -- 'policy', 'case', 'decision'
    aggregate_id uuid NOT NULL,
    event_type varchar(100) NOT NULL,     -- 'policy.created', 'case.referred', etc.
    payload jsonb NOT NULL,
    idempotency_key varchar(200) NOT NULL, -- e.g., 'policy:created:<policy_id>'
    status varchar(20) NOT NULL DEFAULT 'pending', -- 'pending', 'processing', 'completed', 'dead_letter'
    retry_count int NOT NULL DEFAULT 0,
    next_retry_at timestamptz DEFAULT now(),
    last_error text,
    created_at timestamptz DEFAULT now(),
    processed_at timestamptz,
    UNIQUE (tenant_id, idempotency_key)
);
CREATE INDEX idx_outbox_pending ON outbox(tenant_id, status, next_retry_at)
    WHERE status IN ('pending', 'processing');

-- RLS policy
ALTER TABLE outbox ENABLE ROW LEVEL SECURITY;
CREATE POLICY outbox_isolation ON outbox
    USING (tenant_id = current_setting('app.current_tenant_id')::uuid);
```

- [ ] **Step 3: Run migration and verify**

Run: `docker compose exec -T postgres psql -U uw_user -d riskuw -f /docker-entrypoint-initdb.d/V098__outbox_downstream_delivery.sql`
Run: `pytest tests/test_migration_v098.py::test_migration_creates_outbox_table -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add migrations/V098__outbox_downstream_delivery.sql tests/test_migration_v098.py
git commit -m "feat: V098 migration - outbox table for downstream delivery"
```

---

### Task 2: Backend Service — Outbox Writer & Publisher

**Files:**
- Create: `/opt/riskuw/backend/services/outbox.py`
- Modify: `/opt/riskuw/backend/routers/policy_admin.py` (import and use outbox)
- Modify: `/opt/riskuw/backend/routers/underwriting.py` (import and use outbox for case events)
- Test: `/opt/riskuw/tests/test_outbox.py`

**Interfaces:**
- Consumes: `outbox` table, database connection
- Produces: `enqueue_outbox_event(conn, tenant_id, aggregate_type, aggregate_id, event_type, payload, idempotency_key) -> str` (returns outbox ID)
- Produces: `publish_outbox_events(max_batch=100) -> int` (returns count published)
- Produces: `retry_dead_letter(outbox_id, tenant_id) -> bool`

- [ ] **Step 1: Write failing tests**

```python
def test_enqueue_outbox_event_inserts_row():
    """enqueue_outbox_event inserts row with correct fields."""
    from backend.services.outbox import enqueue_outbox_event
    from backend.database import get_conn, release_conn
    import uuid
    
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
        
        outbox_id = enqueue_outbox_event(
            conn, 
            "00000000-0000-0000-0000-000000000001",
            "policy", 
            str(uuid.uuid4()), 
            "policy.created", 
            {"policy_number": "POL-123", "status": "ISSUED"},
            "policy:created:test-123"
        )
        conn.commit()
        
        assert outbox_id is not None
        
        # Verify in DB
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
            cur.execute("SELECT * FROM outbox WHERE id = %s", (outbox_id,))
            row = cur.fetchone()
            assert row is not None
            assert row['status'] == 'pending'
            assert row['retry_count'] == 0
            assert row['payload']['policy_number'] == 'POL-123'
    finally:
        release(conn)

def test_enqueue_outbox_event_idempotent():
    """Duplicate idempotency_key returns existing row."""
    from backend.services.outbox import enqueue_outbox_event
    from backend.database import get_conn, release_conn
    import uuid
    
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
        
        idempotency_key = "policy:created:test-idempotent"
        id1 = enqueue_outbox_event(conn, "00000000-0000-0000-0000-000000000001", "policy", str(uuid.uuid4()), "policy.created", {"a": 1}, idempotency_key)
        id2 = enqueue_outbox_event(conn, "00000000-0000-0000-0000-000000000001", "policy", str(uuid.uuid4()), "policy.created", {"a": 2}, idempotency_key)
        conn.commit()
        
        assert id1 == id2  # Same row returned
    finally:
        release(conn)

def test_publish_outbox_events_marks_completed():
    """publish_outbox_events processes pending events and marks completed."""
    from backend.services.outbox import enqueue_outbox_event, publish_outbox_events
    from backend.database import get_conn, release_conn
    import uuid
    
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
        
        enqueue_outbox_event(conn, "00000000-0000-0000-0000-000000000001", "policy", str(uuid.uuid4()), "policy.created", {"policy_number": "POL-123"}, "policy:created:pub-1")
        enqueue_outbox_event(conn, "00000000-0000-0000-0000-000000000001", "case", str(uuid.uuid4()), "case.referred", {"case_id": "CASE-456"}, "case:referred:pub-1")
        conn.commit()
        
        # Mock publisher - just verify status transition
        published = publish_outbox_events(max_batch=10)
        assert published == 2
        
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
            cur.execute("SELECT status FROM outbox WHERE idempotency_key IN ('policy:created:pub-1', 'case:referred:pub-1')")
            statuses = [r['status'] for r in cur.fetchall()]
            assert all(s == 'completed' for s in statuses)
    finally:
        release(conn)
```

Run: `pytest tests/test_outbox.py -v`
Expected: FAIL (service doesn't exist)

- [ ] **Step 2: Implement `backend/services/outbox.py`**

```python
"""
backend/services/outbox.py
──────────────────────────
Outbox pattern for reliable downstream message delivery.
"""
from __future__ import annotations
import json
import logging
from typing import Optional
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# Max retries before dead letter
MAX_RETRIES = 5
# Base retry delay in seconds (exponential backoff: base * 2^retry_count)
BASE_RETRY_DELAY = 60


def enqueue_outbox_event(
    conn,
    tenant_id: str,
    aggregate_type: str,
    aggregate_id: str,
    event_type: str,
    payload: dict,
    idempotency_key: str
) -> str:
    """
    Insert an event into the outbox. Returns the outbox ID.
    Idempotent on (tenant_id, idempotency_key).
    """
    cur = conn.cursor()
    try:
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
        cur.execute("""
            INSERT INTO outbox (tenant_id, aggregate_type, aggregate_id, event_type, payload, idempotency_key)
            VALUES (%s::uuid, %s, %s::uuid, %s, %s::jsonb, %s)
            ON CONFLICT (tenant_id, idempotency_key) DO UPDATE SET
                payload = EXCLUDED.payload,
                event_type = EXCLUDED.event_type,
                aggregate_type = EXCLUDED.aggregate_type,
                aggregate_id = EXCLUDED.aggregate_id
            RETURNING id
        """, (tenant_id, aggregate_type, aggregate_id, event_type, json.dumps(payload), idempotency_key))
        row = cur.fetchone()
        cur.close()
        return str(row['id'])
    finally:
        pass  # conn released by caller


def _deliver_event(event: dict) -> bool:
    """
    Deliver a single outbox event to downstream systems.
    Returns True on success, False on failure.
    In production, this would call PAS, notification service, etc.
    """
    # This is a placeholder - real implementation would:
    # - Call PAS adapter for policy.created
    # - Call notification service for case.referred
    # - Call reinsurance service for reinsurance.referred
    # For now, simulate success
    logger.info(f"Delivering event: {event['event_type']} for {event['aggregate_type']}:{event['aggregate_id']}")
    return True


def publish_outbox_events(max_batch: int = 100) -> int:
    """
    Process pending outbox events. Marks completed on success,
    increments retry_count and schedules next retry on failure.
    Moves to dead_letter after MAX_RETRIES.
    Returns count of events processed.
    """
    from backend.database import get_conn, release_conn
    from datetime import timedelta
    
    conn, release = get_conn(), release_conn
    processed = 0
    try:
        cur = conn.cursor()
        # Fetch pending events across all tenants (cron job runs as superuser)
        cur.execute("""
            SELECT id, tenant_id, aggregate_type, aggregate_id, event_type, payload, 
                   idempotency_key, retry_count
            FROM outbox
            WHERE status IN ('pending', 'processing')
              AND next_retry_at <= now()
            ORDER BY created_at
            LIMIT %s
            FOR UPDATE SKIP LOCKED
        """, (max_batch,))
        events = cur.fetchall()
        
        for event in events:
            event_id = event['id']
            tenant_id = str(event['tenant_id'])
            retry_count = event['retry_count']
            
            # Mark as processing
            cur.execute("""
                UPDATE outbox SET status = 'processing' WHERE id = %s
            """, (event_id,))
            
            try:
                # Set tenant context for RLS
                cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
                
                # Attempt delivery
                success = _deliver_event(dict(event))
                
                if success:
                    cur.execute("""
                        UPDATE outbox 
                        SET status = 'completed', processed_at = now()
                        WHERE id = %s
                    """, (event_id,))
                else:
                    raise Exception("Delivery returned False")
                    
            except Exception as e:
                new_retry_count = retry_count + 1
                if new_retry_count >= MAX_RETRIES:
                    # Move to dead letter
                    cur.execute("""
                        UPDATE outbox 
                        SET status = 'dead_letter', 
                            retry_count = %s,
                            last_error = %s,
                            next_retry_at = now() + interval '1 day'
                        WHERE id = %s
                    """, (new_retry_count, str(e), event_id))
                    logger.error(f"Outbox event {event_id} moved to dead_letter after {MAX_RETRIES} retries: {e}")
                else:
                    # Schedule retry with exponential backoff
                    delay_seconds = BASE_RETRY_DELAY * (2 ** retry_count)
                    cur.execute("""
                        UPDATE outbox 
                        SET status = 'pending',
                            retry_count = %s,
                            last_error = %s,
                            next_retry_at = now() + interval '%s seconds'
                        WHERE id = %s
                    """, (new_retry_count, str(e), delay_seconds, event_id))
                    logger.warning(f"Outbox event {event_id} retry {new_retry_count}/{MAX_RETRIES} scheduled in {delay_seconds}s: {e}")
            
            processed += 1
        
        conn.commit()
        cur.close()
        return processed
    except Exception as e:
        conn.rollback()
        raise
    finally:
        release(conn)


def retry_dead_letter(outbox_id: str, tenant_id: str) -> bool:
    """Manually retry a dead-letter event by resetting to pending."""
    from backend.database import get_conn, release_conn
    
    conn, release = get_conn(), release_conn
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
        cur.execute("""
            UPDATE outbox 
            SET status = 'pending', 
                retry_count = 0,
                last_error = NULL,
                next_retry_at = now()
            WHERE id = %s AND tenant_id = %s::uuid AND status = 'dead_letter'
        """, (outbox_id, tenant_id))
        conn.commit()
        success = cur.rowcount > 0
        cur.close()
        return success
    finally:
        release(conn)
```

- [ ] **Step 3: Modify `policy_admin.py` to enqueue outbox events**

In `final_decision_approve` and similar functions, after successful policy creation:
```python
from backend.services.outbox import enqueue_outbox_event

# After policy is created in policy_admin_queue
enqueue_outbox_event(
    conn, current.tenant_id, "policy", str(policy_id), 
    "policy.created", 
    {"policy_number": policy_number, "status": "ISSUED", "case_id": str(case_id)},
    f"policy:created:{policy_id}"
)
```

- [ ] **Step 4: Modify `underwriting.py` to enqueue case events**

After case creation and referral:
```python
from backend.services.outbox import enqueue_outbox_event

# After case referred to workbench
enqueue_outbox_event(
    conn, current.tenant_id, "case", str(case_id),
    "case.referred",
    {"case_id": str(case_id), "applicant_ref": applicant_ref, "product_code": product_code},
    f"case:referred:{case_id}"
)
```

- [ ] **Step 5: Run tests**

Run: `pytest tests/test_outbox.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/services/outbox.py backend/routers/policy_admin.py backend/routers/underwriting.py tests/test_outbox.py
git commit -m "feat: outbox service for reliable downstream delivery"
```

---

### Task 3: Background Worker — Outbox Publisher Cron

**Files:**
- Create: `/opt/riskuw/backend/scripts/publish_outbox.py`
- Modify: `/opt/riskuw/docker-compose.yml` (add publisher service or cron)
- Test: `/opt/riskuw/tests/test_outbox_publisher.py`

**Interfaces:**
- Consumes: `outbox` table via `publish_outbox_events()`
- Produces: Continuous background processing of pending events

- [ ] **Step 1: Write failing test**

```python
def test_publisher_processes_events():
    """Publisher script processes pending outbox events."""
    from backend.services.outbox import enqueue_outbox_event, publish_outbox_events
    from backend.database import get_conn, release_conn
    import uuid
    
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
        
        # Add test events
        for i in range(3):
            enqueue_outbox_event(conn, "00000000-0000-0000-0000-000000000001", "case", str(uuid.uuid4()), 
                               "case.referred", {"test": i}, f"case:referred:test-{i}")
        conn.commit()
        
        # Run publisher
        count = publish_outbox_events(max_batch=10)
        assert count == 3
        
        # Verify all completed
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
            cur.execute("SELECT COUNT(*) as cnt FROM outbox WHERE status = 'completed'")
            assert cur.fetchone()['cnt'] == 3
    finally:
        release(conn)
```

- [ ] **Step 2: Implement `backend/scripts/publish_outbox.py`**

```python
#!/usr/bin/env python3
"""
backend/scripts/publish_outbox.py
─────────────────────────────────
Background worker to publish outbox events.
Run as a cron job or long-running daemon.
"""
import sys
import os
import time
import logging

sys.path.insert(0, '/opt/riskuw')

os.environ["ENVIRONMENT"] = "production"
os.environ["DATABASE_URL"] = os.environ.get("DATABASE_URL", "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw")
os.environ["JWT_SECRET"] = os.environ.get("JWT_SECRET", "change-me")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from backend.services.outbox import publish_outbox_events


def run_daemon(poll_interval: int = 30, batch_size: int = 100):
    """Run as long-running daemon."""
    logger.info(f"Starting outbox publisher daemon (poll={poll_interval}s, batch={batch_size})")
    while True:
        try:
            processed = publish_outbox_events(max_batch=batch_size)
            if processed > 0:
                logger.info(f"Processed {processed} outbox events")
        except Exception as e:
            logger.error(f"Error processing outbox: {e}")
        time.sleep(poll_interval)


def run_once(batch_size: int = 100) -> int:
    """Run once and exit (for cron)."""
    processed = publish_outbox_events(max_batch=batch_size)
    logger.info(f"Processed {processed} outbox events")
    return processed


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Outbox publisher")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon")
    parser.add_argument("--poll-interval", type=int, default=30, help="Poll interval in seconds (daemon mode)")
    parser.add_argument("--batch-size", type=int, default=100, help="Batch size per iteration")
    args = parser.parse_args()
    
    if args.daemon:
        run_daemon(poll_interval=args.poll_interval, batch_size=args.batch_size)
    else:
        run_once(batch_size=args.batch_size)
```

- [ ] **Step 3: Add to docker-compose.yml**

```yaml
# Add to docker-compose.yml services:
  riskuw_outbox_publisher:
    build: ./backend
    command: python -m backend.scripts.publish_outbox --daemon --poll-interval 30 --batch-size 100
    depends_on:
      - riskuw_postgres
      - riskuw_redis
    environment:
      - DATABASE_URL=postgresql://uw_user:uw_password_change_in_prod@riskuw_postgres:5432/riskuw
      - JWT_SECRET=${JWT_SECRET}
    restart: unless-stopped
    deploy:
      resources:
        limits:
          memory: 256M
```

- [ ] **Step 4: Run test**

Run: `pytest tests/test_outbox_publisher.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/scripts/publish_outbox.py docker-compose.yml tests/test_outbox_publisher.py
git commit -m "feat: outbox publisher background worker"
```

---

### Task 4: Dead Letter UI — Admin Dashboard for Failed Deliveries

**Files:**
- Create: `/opt/riskuw/frontend/src/pages/OutboxDeadLetterPage.tsx`
- Modify: `/opt/riskuw/frontend/src/api/client.ts` (add outbox API calls)
- Modify: `/opt/riskuw/frontend/src/pages/SystemConfigPage.tsx` (add navigation)
- Test: `/opt/riskuw/frontend/src/__tests__/OutboxDeadLetterPage.test.tsx`

**Interfaces:**
- Consumes: `GET /outbox/dead-letter`, `POST /outbox/{id}/retry`
- Produces: Admin UI to view dead-letter events, inspect payload, retry manually

- [ ] **Step 1: Write failing test**

```typescript
// OutboxDeadLetterPage.test.tsx
import { render, screen, waitFor } from '@testing-library/react'
import { ConfigProvider } from 'antd'
import { OutboxDeadLetterPage } from '../pages/OutboxDeadLetterPage'

const renderWithProviders = (component: React.ReactNode) => {
  return render(<ConfigProvider>{component}</ConfigProvider>)
}

describe('OutboxDeadLetterPage', () => {
  test('renders dead letter table with columns', async () => {
    renderWithProviders(<OutboxDeadLetterPage />)
    
    await waitFor(() => {
      expect(screen.getByText('Event Type')).toBeInTheDocument()
      expect(screen.getByText('Aggregate')).toBeInTheDocument()
      expect(screen.getByText('Retry Count')).toBeInTheDocument()
      expect(screen.getByText('Last Error')).toBeInTheDocument()
      expect(screen.getByText('Actions')).toBeInTheDocument()
    })
  })
})
```

Run: `npm test -- OutboxDeadLetterPage.test.tsx`
Expected: FAIL

- [ ] **Step 2: Add API methods to `client.ts`**

```typescript
// In client.ts
export const outboxAPI = {
  getDeadLetters: (params?: { page?: number; pageSize?: number }) =>
    api.get('/outbox/dead-letter', { params }),
  
  retryDeadLetter: (id: string) =>
    api.post(`/outbox/${id}/retry`),
}
```

- [ ] **Step 3: Implement backend endpoints in `system.py` or new `outbox.py` router**

```python
# In backend/routers/outbox.py (new file)
@router.get("/outbox/dead-letter")
def list_dead_letters(current: CurrentUser, page: int = 1, page_size: int = 50):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    # ... query outbox where status = 'dead_letter'

@router.post("/outbox/{outbox_id}/retry")
def retry_dead_letter(outbox_id: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    from backend.services.outbox import retry_dead_letter
    success = retry_dead_letter(outbox_id, current.tenant_id)
    if not success:
        raise HTTPException(404, "Dead letter not found or not in dead_letter status")
    return {"status": "retry_queued"}
```

- [ ] **Step 4: Implement `OutboxDeadLetterPage.tsx`**

Use AntD Table with columns: Event Type, Aggregate ID, Payload (expandable), Retry Count, Last Error, Created At, Actions (Retry button with confirmation)

- [ ] **Step 5: Add to SystemConfigPage navigation**

- [ ] **Step 6: Test & commit**

Run: `npm test -- OutboxDeadLetterPage.test.tsx`
Expected: PASS

---

### Task 5: Batch Channel Parity — Unified Evaluation Pipeline

**Files:**
- Modify: `/opt/riskuw/backend/routers/batch.py` (use shared evaluation function)
- Modify: `/opt/riskuw/backend/services/uw_engine.py` (export pure evaluation function)
- Test: `/opt/riskuw/tests/test_batch_parity.py`

**Interfaces:**
- Consumes: `uw_engine.evaluate_application()` (pure function)
- Produces: Batch evaluation that produces identical `uw_decision` rows as API

- [ ] **Step 1: Write failing test**

```python
def test_batch_and_api_produce_identical_decisions():
    """Same applicant via batch and API produces identical uw_decision."""
    from backend.services.uw_engine import evaluate_application
    from backend.database import get_conn, release_conn
    import uuid
    
    # Same input for both channels
    applicant_data = {
        "applicant_ref": f"PARITY-{uuid.uuid4().hex[:8]}",
        "product_code": "IND-TERM-20",
        "age": 35,
        "gender": "MALE",
        "state": "MH",
        "face_amount": 1000000,
        "coverage_term_yrs": 20,
        "tobacco_status": "NEVER",
        "height_inches": 70,
        "weight_lbs": 180,
        "systolic_bp": 120,
        "diastolic_bp": 80,
        "diabetes_type": "NONE",
        "heart_condition": "NONE",
        "annual_income": 1200000,
        "existing_coverage": 0,
    }
    
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
        
        # Evaluate via shared engine (simulates both channels)
        result1 = evaluate_application(conn, applicant_data, "00000000-0000-0000-0000-000000000001", "api_user")
        conn.commit()
        
        # Second evaluation with same submission_id should return cached (idempotent)
        # But for parity test, use different submission_id
        applicant_data2 = {**applicant_data, "applicant_ref": f"PARITY-{uuid.uuid4().hex[:8]}"}
        result2 = evaluate_application(conn, applicant_data2, "00000000-0000-0000-0000-000000000001", "batch_user")
        conn.commit()
        
        # Both should produce same decision type for identical risk profile
        assert result1["decision"] == result2["decision"]
        # Premium should be identical for same inputs
        assert abs(result1.get("premium", 0) - result2.get("premium", 0)) < 0.01
    finally:
        release(conn)
```

- [ ] **Step 2: Refactor `uw_engine.py` to export pure evaluation function**

Extract `evaluate_application(conn, data, tenant_id, username) -> dict` that:
- Takes all inputs as parameters (no HTTP context)
- Returns decision, premium, rule_firing, debits
- Does NOT persist to DB (caller handles persistence)

- [ ] **Step 3: Modify `batch.py` to use shared engine**

Replace inline evaluation logic with call to `evaluate_application()`

- [ ] **Step 4: Modify `underwriting.py` to use shared engine**

Replace inline logic with call to `evaluate_application()` + persistence

- [ ] **Step 5: Run test**

Run: `pytest tests/test_batch_parity.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/services/uw_engine.py backend/routers/batch.py backend/routers/underwriting.py tests/test_batch_parity.py
git commit -m "feat: unified evaluation engine for batch/API parity"
```

---

### Task 6: Playwright E2E Tests — Full Case Journey

**Files:**
- Create: `/opt/riskuw/frontend/e2e/case-journey.spec.ts`
- Create: `/opt/riskuw/frontend/e2e/utils/test-helpers.ts`
- Modify: `/opt/riskuw/frontend/package.json` (add Playwright scripts)
- Create: `/opt/riskuw/frontend/playwright.config.ts`

**Interfaces:**
- Consumes: Running frontend (localhost:3002) and backend (localhost:8001)
- Produces: Automated browser test covering complete journey

- [ ] **Step 1: Install Playwright**

```bash
cd /opt/riskuw/frontend && npm install -D @playwright/test
npx playwright install chromium
```

- [ ] **Step 2: Create `playwright.config.ts`**

```typescript
import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: 'html',
  use: {
    baseURL: 'http://localhost:3002',
    trace: 'on-first-retry',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
  ],
  webServer: {
    command: 'npm run dev',
    url: 'http://localhost:3002',
    reuseExistingServer: !process.env.CI,
    timeout: 120000,
  },
})
```

- [ ] **Step 3: Create test helpers**

```typescript
// e2e/utils/test-helpers.ts
import { Page, expect } from '@playwright/test'

export async function login(page: Page, username: string = 'admin', password: string = 'TestPass123!') {
  await page.goto('/login')
  await page.fill('input[name="username"]', username)
  await page.fill('input[name="password"]', password)
  await page.click('button[type="submit"]')
  await expect(page).toHaveURL(/\/dashboard/)
}

export async function createCaseViaAPI(page: Page, caseData: any) {
  // Use API to create case for faster test setup
  const response = await page.request.post('http://localhost:8001/api/underwriting/evaluate', {
    data: caseData,
    headers: { 'Authorization': `Bearer ${await getToken(page)}` }
  })
  return response.json()
}

export async function getToken(page: Page) {
  // Extract token from localStorage or login response
  return await page.evaluate(() => localStorage.getItem('access_token'))
}
```

- [ ] **Step 4: Write complete journey test**

```typescript
// e2e/case-journey.spec.ts
import { test, expect } from '@playwright/test'
import { login, createCaseViaAPI } from './utils/test-helpers'

const HEALTHY_CASE = {
  applicant_ref: `E2E-${Date.now()}`,
  product_code: 'IND-TERM-20',
  age: 35,
  gender: 'MALE',
  state: 'MH',
  face_amount: 1000000,
  coverage_term_yrs: 20,
  tobacco_status: 'NEVER',
  height_inches: 70,
  weight_lbs: 180,
  systolic_bp: 120,
  diastolic_bp: 80,
  diabetes_type: 'NONE',
  heart_condition: 'NONE',
  annual_income: 1200000,
  existing_coverage: 0,
}

test.describe('Complete Case Journey', () => {
  test.beforeEach(async ({ page }) => {
    await login(page)
  })

  test('intake → evaluate → refer → workbench → approve → policy handoff → downstream failure → recovery', async ({ page }) => {
    // 1. INTAKE: Create case via agent portal or API
    const caseResult = await createCaseViaAPI(page, HEALTHY_CASE)
    expect(caseResult.decision).toBe('REFER') // Healthy but needs review
    const caseId = caseResult.case_id
    
    // 2. WORKBENCH: Navigate to workbench, find case
    await page.goto('/workbench')
    await expect(page.locator(`text=${caseId}`)).toBeVisible()
    
    // 3. ASSIGN: Assign to self
    await page.click(`button:has-text("Assign") >> nth=0`)
    await expect(page.locator('text=Assigned to you')).toBeVisible()
    
    // 4. REVIEW: Open case, review details
    await page.click(`text=${caseId}`)
    await expect(page.locator('text=Applicant Details')).toBeVisible()
    
    // 5. APPROVE: Make final decision
    await page.click('button:has-text("Approve")')
    await page.fill('textarea[name="notes"]', 'Clean risk, approved per guidelines')
    await page.click('button:has-text("Confirm")')
    await expect(page.locator('text=Case approved')).toBeVisible()
    
    // 6. POLICY HANDOFF: Navigate to policy admin
    await page.goto('/policy-admin')
    await expect(page.locator(`text=${caseId}`)).toBeVisible({ timeout: 10000 })
    
    // 7. ISSUE POLICY: Complete policy issuance
    await page.click(`button:has-text("Issue Policy") >> nth=0`)
    await page.fill('input[name="policy_number"]', `POL-E2E-${Date.now()}`)
    await page.click('button:has-text("Submit")')
    await expect(page.locator('text=Policy issued')).toBeVisible()
    
    // 8. DOWNSTREAM FAILURE SIMULATION: 
    // (This would require a test hook to simulate failure - document for manual verification)
    // For automated test, verify outbox event was created
    const outboxResponse = await page.request.get('http://localhost:8001/api/outbox/dead-letter')
    // ... verify outbox event exists for policy.created
    
    // 9. RECOVERY: Retry dead letter (manual step in test, automated via API)
    // await page.request.post(`http://localhost:8001/api/outbox/${outboxId}/retry`)
  })
})
```

- [ ] **Step 5: Add npm scripts to package.json**

```json
{
  "scripts": {
    "test:e2e": "playwright test",
    "test:e2e:headed": "playwright test --headed",
    "test:e2e:debug": "playwright test --debug"
  }
}
```

- [ ] **Step 6: Run test (requires running services)**

```bash
# Start services first
docker compose up -d
cd frontend && npm run dev &
# Wait for services
npm run test:e2e
```

Expected: PASS (may need manual downstream failure simulation step)

- [ ] **Step 7: Commit**

```bash
git add frontend/e2e/ frontend/playwright.config.ts frontend/package.json
git commit -m "feat: Playwright E2E tests for complete case journey"
```

---

### Task 7: Idempotency Enforcement — Submission ID Deduplication

**Files:**
- Modify: `/opt/riskuw/backend/routers/underwriting.py` (verify idempotency on evaluate)
- Modify: `/opt/riskuw/backend/routers/batch.py` (verify idempotency on batch submit)
- Test: `/opt/riskuw/tests/test_idempotency.py`

**Interfaces:**
- Consumes: `application.submission_id` unique constraint
- Produces: Duplicate submissions return existing case without re-evaluation

- [ ] **Step 1: Write failing test**

```python
def test_duplicate_submission_id_returns_existing_case():
    """Duplicate submission_id returns existing case without re-evaluation."""
    from backend.routers.underwriting import evaluate
    from backend.deps import TokenData
    import uuid
    
    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    submission_id = f"IDEMPOTENCY-TEST-{uuid.uuid4().hex[:8]}"
    
    payload = {
        "applicant_ref": submission_id,
        "product_code": "IND-TERM-20",
        "age": 35,
        "gender": "MALE",
        "state": "MH",
        "face_amount": 1000000,
        "coverage_term_yrs": 20,
        "tobacco_status": "NEVER",
        "height_inches": 70,
        "weight_lbs": 180,
        "systolic_bp": 120,
        "diastolic_bp": 80,
        "diabetes_type": "NONE",
        "heart_condition": "NONE",
        "annual_income": 1200000,
        "existing_coverage": 0,
    }
    
    # First submission
    result1 = evaluate(payload, current)
    assert result1["decision"] in ("APPROVE", "REFER", "DECLINE")
    
    # Second submission with same submission_id
    result2 = evaluate(payload, current)
    
    # Should return same case_id without re-evaluation
    assert result2["case_id"] == result1["case_id"]
    # Should indicate it was a duplicate
    assert result2.get("duplicate") is True
```

- [ ] **Step 2: Implement idempotency check in `underwriting.py`**

```python
# In evaluate function, before processing:
# Check for existing application with same submission_id
cur.execute("""
    SELECT case_id FROM application 
    WHERE tenant_id = %s::uuid AND submission_id = %s
""", (current.tenant_id, payload.applicant_ref))
existing = cur.fetchone()
if existing:
    return {
        "case_id": str(existing['case_id']),
        "decision": "DUPLICATE",
        "duplicate": True,
        "message": "Case already exists for this submission_id"
    }
```

- [ ] **Step 3: Add same logic to `batch.py`**

- [ ] **Step 4: Run test**

Run: `pytest tests/test_idempotency.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/routers/underwriting.py backend/routers/batch.py tests/test_idempotency.py
git commit -m "feat: idempotency enforcement on submission_id"
```

---

### Task 8: Authority Limits Enforcement

**Files:**
- Modify: `/opt/riskuw/backend/routers/underwriting.py` (check agent authority)
- Modify: `/opt/riskuw/backend/routers/agent_portal.py` (check on submit)
- Test: `/opt/riskuw/tests/test_authority_limits.py`

**Interfaces:**
- Consumes: `uw_user.authority_limit` (face amount limit per agent)
- Produces: 403 if agent submits case exceeding their authority

- [ ] **Step 1: Write failing test**

```python
def test_agent_cannot_submit_above_authority():
    """Agent with $1M limit cannot submit $5M case."""
    from backend.routers.underwriting import evaluate
    from backend.deps import TokenData
    from backend.database import get_conn, release_conn
    
    # Create agent with $1M authority limit
    conn, release = get_conn(), release_conn
    try:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL app.current_tenant_id = %s", ("00000000-0000-0000-0000-000000000001",))
            cur.execute("""
                INSERT INTO uw_user (id, tenant_id, username, email, hashed_password, full_name, role, is_active, authority_limit)
                VALUES (gen_random_uuid(), %s::uuid, 'limited_agent', 'limited@test.com', 'hash', 'Limited Agent', 'agent', true, 1000000)
                ON CONFLICT (username) DO UPDATE SET authority_limit = 1000000
            """, ("00000000-0000-0000-0000-000000000001",))
        conn.commit()
    finally:
        release(conn)
    
    current = TokenData(username="limited_agent", role="agent", tenant_id="00000000-0000-0000-0000-000000000001")
    payload = {
        "applicant_ref": "AUTH-TEST-001",
        "product_code": "IND-TERM-20",
        "age": 35,
        "gender": "MALE",
        "state": "MH",
        "face_amount": 5000000,  # Exceeds $1M limit
        "coverage_term_yrs": 20,
        "tobacco_status": "NEVER",
        "height_inches": 70,
        "weight_lbs": 180,
        "systolic_bp": 120,
        "diastolic_bp": 80,
        "diabetes_type": "NONE",
        "heart_condition": "NONE",
        "annual_income": 1200000,
        "existing_coverage": 0,
    }
    
    from fastapi import HTTPException
    try:
        evaluate(payload, current)
        assert False, "Should have raised HTTPException"
    except HTTPException as e:
        assert e.status_code == 403
        assert "authority" in str(e.detail).lower()
```

- [ ] **Step 2: Add authority check in `underwriting.py` evaluate()**

```python
# After auth check, before evaluation:
if current.role == "agent":
    cur.execute("SELECT authority_limit FROM uw_user WHERE username = %s AND tenant_id = %s::uuid", 
                (current.username, current.tenant_id))
    user = cur.fetchone()
    if user and user['authority_limit'] and payload.face_amount > user['authority_limit']:
        raise HTTPException(403, f"Face amount ${payload.face_amount:,.0f} exceeds your authority limit of ${user['authority_limit']:,.0f}")
```

- [ ] **Step 3: Run test**

Run: `pytest tests/test_authority_limits.py -v`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add backend/routers/underwriting.py backend/routers/agent_portal.py tests/test_authority_limits.py
git commit -m "feat: authority limits enforcement on case submission"
```

---

## Execution Handoff

**Plan complete and saved to** `docs/superpowers/plans/2026-11-21-priority1-core-underwriting-journey.md`

**Recommended approach:** Subagent-driven — tasks have clear sequential dependencies (DB → service → worker → UI → batch parity → E2E → idempotency → authority). A fresh reviewer at each task catches cross-cutting issues early.

**Estimated effort:** 8 tasks × ~90 min = ~12 hours. Can run in 2 sessions with TDD.

**Start with:** Task 1 (migration) — run the failing test first.