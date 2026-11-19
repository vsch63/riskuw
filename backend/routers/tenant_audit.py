"""
backend/routers/tenant_audit.py
──────────────────────────────────
GET /tenant/audit-log — paginated, filtered audit log for current tenant (admin)
"""
from __future__ import annotations
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from backend.deps import CurrentUser
from datetime import datetime

router = APIRouter(prefix="/tenant", tags=["tenant"])


def _get_db():
    from backend.database import get_conn, release_conn
    return get_conn(), release_conn


def _row(r):
    return dict(r) if hasattr(r, "keys") else dict(r)


@router.get("/audit-log")
def get_audit_log(
    current: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    category: Optional[str] = None,
    outcome: Optional[str] = None,
    search: Optional[str] = None,
):
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(403, "Admin only")

    if page_size > 100:
        raise HTTPException(400, "page_size cannot exceed 100")

    conn, release = _get_db()
    try:
        cur = conn.cursor()

        # Build WHERE clause (tenant_id is varchar in audit_trail)
        where_conditions = ["tenant_id = %s"]
        params = [current.tenant_id]

        if date_from:
            where_conditions.append("occurred_at >= %s")
            params.append(date_from)
        if date_to:
            where_conditions.append("occurred_at <= %s")
            params.append(date_to)
        if category:
            where_conditions.append("event_category = %s")
            params.append(category)
        if outcome:
            where_conditions.append("outcome = %s")
            params.append(outcome)
        if search:
            where_conditions.append("(event_type ILIKE %s OR entity_type ILIKE %s OR event_metadata::text ILIKE %s)")
            search_param = f"%{search}%"
            params.extend([search_param, search_param, search_param])

        where_clause = " AND ".join(where_conditions)

        # Count total
        count_query = f"SELECT COUNT(*) FROM audit_trail WHERE {where_clause}"
        cur.execute(count_query, tuple(params))
        total = cur.fetchone()['count']

        # Get paginated results
        offset = (page - 1) * page_size
        query = f"""
            SELECT id as event_id, tenant_id, actor_username as user_id, event_type as action,
                   entity_type as resource, entity_id as resource_id,
                   event_category as category, outcome, event_metadata as metadata,
                   actor_ip as ip_address, actor_role as user_agent, occurred_at as created_at
            FROM audit_trail
            WHERE {where_clause}
            ORDER BY occurred_at DESC
            LIMIT %s OFFSET %s
        """
        params.extend([page_size, offset])
        cur.execute(query, tuple(params))
        rows = cur.fetchall()
        cur.close()

        events = [_row(r) for r in rows]

        return {
            "page": page,
            "page_size": page_size,
            "total": total,
            "total_pages": (total + page_size - 1) // page_size,
            "events": events
        }
    finally:
        release(conn)