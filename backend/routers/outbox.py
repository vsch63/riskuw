"""
backend/routers/outbox.py
──────────────────────────
Admin endpoints for outbox dead letter management.
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional

from deps import CurrentUser

router = APIRouter(prefix="/outbox", tags=["outbox-admin"])


class DeadLetterResponse(BaseModel):
    id: str
    tenant_id: str
    aggregate_type: str
    aggregate_id: str
    event_type: str
    payload: dict
    idempotency_key: str
    status: str
    retry_count: int
    next_retry_at: Optional[str]
    last_error: Optional[str]
    created_at: str
    processed_at: Optional[str]


@router.get("/dead-letter")
def list_dead_letters(
    current: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")

    from database import get_conn, release_conn
    conn, release = get_conn(), release_conn
    try:
        import psycopg2.extras
        conn.cursor_factory = psycopg2.extras.RealDictCursor
        cur = conn.cursor()
        offset = (page - 1) * page_size

        cur.execute("""
            SELECT id, tenant_id, aggregate_type, aggregate_id, event_type, payload,
                   idempotency_key, status, retry_count, next_retry_at, last_error,
                   created_at, processed_at
            FROM outbox
            WHERE tenant_id = %s::uuid AND status = 'dead_letter'
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
        """, (current.tenant_id, page_size, offset))
        rows = cur.fetchall()

        cur.execute("""
            SELECT COUNT(*) as cnt FROM outbox
            WHERE tenant_id = %s::uuid AND status = 'dead_letter'
        """, (current.tenant_id,))
        total = cur.fetchone()['cnt']

        cur.close()

        result = []
        for row in rows:
            r = dict(row)
            # Convert UUIDs to strings
            r['id'] = str(r['id'])
            r['tenant_id'] = str(r['tenant_id'])
            r['aggregate_id'] = str(r['aggregate_id'])
            # Convert datetime to ISO string
            for dt_field in ('next_retry_at', 'created_at', 'processed_at'):
                if r.get(dt_field):
                    r[dt_field] = r[dt_field].isoformat()
            result.append(r)

        return {"dead_letters": result, "total": total, "page": page, "page_size": page_size}
    finally:
        release(conn)


@router.post("/{outbox_id}/retry")
def retry_dead_letter(outbox_id: str, current: CurrentUser):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")
    from backend.services.outbox import retry_dead_letter
    success = retry_dead_letter(outbox_id, current.tenant_id)
    if not success:
        raise HTTPException(404, "Dead letter not found or not in dead_letter status")
    return {"status": "retry_queued"}