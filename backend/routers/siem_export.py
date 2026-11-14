"""
backend/routers/siem_export.py
───────────────────────────────
SIEM Export API for audit_trail and audit_event.

Provides standardized export formats for SIEM ingestion:
- JSON (newline-delimited)
- CEF (Common Event Format)
- LEEF (Log Event Extended Format)

All endpoints use cursor-based pagination for efficient large dataset export.
Only platform administrators (super_admin) can access cross-tenant exports.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from deps import CurrentUser
import io
import json

router = APIRouter(prefix="/siem", tags=["siem"])


# ──────────────────────────────────────────────────────────────────────────────
# Models
# ──────────────────────────────────────────────────────────────────────────────

class SIEMExportRequest(BaseModel):
    """Parameters for SIEM export."""
    date_from: Optional[str] = Field(None, description="ISO8601 start timestamp")
    date_to: Optional[str] = Field(None, description="ISO8601 end timestamp")
    category: Optional[str] = Field(None, description="Event category filter")
    outcome: Optional[str] = Field(None, description="Outcome filter (SUCCESS/FAILURE)")
    tenant_id: Optional[str] = Field(None, description="Specific tenant (super_admin only)")
    limit: int = Field(1000, ge=1, le=10000, description="Max rows per page")
    cursor: Optional[str] = Field(None, description="Opaque cursor for next page")


class SIEMExportResponse(BaseModel):
    """SIEM export response with cursor pagination."""
    data: List[Dict[str, Any]]
    cursor: Optional[str] = None
    has_more: bool = False
    format: str


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _get_db():
    from database import get_conn, release_conn
    import psycopg2.extras
    conn = get_conn()
    conn.cursor_factory = psycopg2.extras.RealDictCursor
    return conn, release_conn


def _require_super_admin(current: CurrentUser):
    """Ensure caller is platform super_admin for cross-tenant access."""
    if current.role != "super_admin":
        raise HTTPException(403, "SIEM export requires platform administrator role")


def _build_where_clause(
    params: list,
    current: CurrentUser,
    date_from: Optional[str],
    date_to: Optional[str],
    category: Optional[str],
    outcome: Optional[str],
    tenant_id: Optional[str],
    cursor: Optional[str],
    cursor_column: str = "occurred_at",
) -> str:
    """Build WHERE clause for audit queries."""
    conditions = []

    # Tenant scoping
    if tenant_id:
        _require_super_admin(current)
        conditions.append("tenant_id = %s")
        params.append(tenant_id)
    else:
        conditions.append("tenant_id = %s")
        params.append(current.tenant_id)

    # Date range
    if date_from:
        try:
            conditions.append(f"{cursor_column} >= %s")
            params.append(datetime.fromisoformat(date_from))
        except ValueError:
            pass
    else:
        conditions.append(f"{cursor_column} >= %s")
        params.append(datetime.now() - timedelta(days=30))

    if date_to:
        try:
            conditions.append(f"{cursor_column} <= %s")
            params.append(datetime.fromisoformat(date_to + "T23:59:59"))
        except ValueError:
            pass
    else:
        conditions.append(f"{cursor_column} <= %s")
        params.append(datetime.now())

    # Category filter
    if category:
        conditions.append("event_category = %s")
        params.append(category)

    # Outcome filter
    if outcome:
        conditions.append("outcome = %s")
        params.append(outcome)

    # Cursor pagination
    if cursor:
        try:
            cursor_dt = datetime.fromisoformat(cursor)
            conditions.append(f"{cursor_column} > %s")
            params.append(cursor_dt)
        except ValueError:
            pass

    return " AND ".join(conditions) if conditions else "1=1"


def _row_to_json(row: dict) -> dict:
    """Convert database row to JSON-serializable dict."""
    result = dict(row)
    # Convert UUIDs to strings
    for k, v in result.items():
        if hasattr(v, '__class__') and v.__class__.__name__ == 'UUID':
            result[k] = str(v)
        elif isinstance(v, datetime):
            result[k] = v.isoformat()
        elif isinstance(v, (dict, list)):
            # Already JSON-serializable
            pass
    return result


def _row_to_cef(row: dict, source: str = "RiskUW") -> str:
    """Convert row to CEF (Common Event Format) string.

    CEF Format: CEF:Version|Device Vendor|Device Product|Device Version|Signature ID|Name|Severity|Extension
    """
    # Map outcome to severity
    severity_map = {"SUCCESS": 3, "FAILURE": 7, "ERROR": 8}
    severity = severity_map.get(row.get("outcome", ""), 5)

    # Build extension fields
    extensions = []
    for k, v in row.items():
        if k in ("id", "event_id", "event_category", "event_type", "outcome", "failure_reason", "actor_ip"):
            continue  # These go in standard fields
        if v is not None:
            if isinstance(v, (dict, list)):
                v = json.dumps(v)
            extensions.append(f"{k}={v}")

    # CEF header fields
    version = "0"
    vendor = "RiskUW"
    product = "UnderwritingPlatform"
    device_version = "1.0"
    signature_id = row.get("event_type", "UNKNOWN")
    name = row.get("event_category", "AUDIT")

    extension_str = " ".join(extensions)
    return f"CEF:{version}|{vendor}|{product}|{device_version}|{signature_id}|{name}|{severity}|{extension_str}"


def _row_to_leef(row: dict, source: str = "RiskUW") -> str:
    """Convert row to LEEF (Log Event Extended Format) string.

    LEEF Format: LEEF:Version|Vendor|Product|Version|EventID|(key=value\\t)*
    """
    extensions = []
    for k, v in row.items():
        if v is not None:
            if isinstance(v, (dict, list)):
                v = json.dumps(v)
            elif isinstance(v, datetime):
                v = v.isoformat()
            elif hasattr(v, '__class__') and v.__class__.__name__ == 'UUID':
                v = str(v)
            # Escape tabs and newlines
            v_str = str(v).replace('\t', '\\t').replace('\n', '\\n')
            extensions.append(f"{k}={v_str}")

    version = "1.0"
    vendor = "RiskUW"
    product = "UnderwritingPlatform"
    product_version = "1.0"
    event_id = row.get("event_type", "AUDIT")

    extension_str = "\t".join(extensions)
    return f"LEEF:{version}|{vendor}|{product}|{product_version}|{event_id}|{extension_str}"


# ──────────────────────────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/audit-trail", response_model=SIEMExportResponse)
def export_audit_trail_json(
    current: CurrentUser,
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    cursor: Optional[str] = Query(None),
):
    """Export audit_trail as newline-delimited JSON with cursor pagination."""
    conn, release = _get_db()
    try:
        cur = conn.cursor()

        params = []
        where = _build_where_clause(
            params, current, date_from, date_to, category, outcome, tenant_id, cursor
        )

        # Fetch one extra to detect has_more
        cur.execute(f"""
            SELECT * FROM audit_trail
            WHERE {where}
            ORDER BY occurred_at ASC, id ASC
            LIMIT %s
        """, params + [limit + 1])

        rows = cur.fetchall()
        cur.close()

        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
            # Next cursor is the occurred_at of the last row
            cursor = rows[-1]["occurred_at"].isoformat() if rows else None
        else:
            cursor = None

        data = [_row_to_json(r) for r in rows]
        return SIEMExportResponse(data=data, cursor=cursor, has_more=has_more, format="json")
    finally:
        release(conn)


@router.get("/audit-trail.cef")
def export_audit_trail_cef(
    current: CurrentUser,
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    cursor: Optional[str] = Query(None),
):
    """Export audit_trail as CEF (Common Event Format) with cursor pagination.

    Returns newline-delimited CEF lines for SIEM ingestion.
    """
    conn, release = _get_db()
    try:
        cur = conn.cursor()

        params = []
        where = _build_where_clause(
            params, current, date_from, date_to, category, outcome, tenant_id, cursor
        )

        cur.execute(f"""
            SELECT * FROM audit_trail
            WHERE {where}
            ORDER BY occurred_at ASC, id ASC
            LIMIT %s
        """, params + [limit + 1])

        rows = cur.fetchall()
        cur.close()

        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
            cursor = rows[-1]["occurred_at"].isoformat() if rows else None
        else:
            cursor = None

        cef_lines = [_row_to_cef(dict(r)) for r in rows]
        output = "\n".join(cef_lines) + ("\n" if cef_lines else "")

        return StreamingResponse(
            io.StringIO(output),
            media_type="text/plain",
            headers={
                "Content-Disposition": f'attachment; filename="audit_trail_{date_from or "all"}.cef"',
                "X-Cursor": cursor or "",
                "X-Has-More": str(has_more).lower(),
            }
        )
    finally:
        release(conn)


@router.get("/audit-trail.leef")
def export_audit_trail_leef(
    current: CurrentUser,
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    cursor: Optional[str] = Query(None),
):
    """Export audit_trail as LEEF (Log Event Extended Format) with cursor pagination.

    Returns tab-delimited LEEF lines for SIEM ingestion.
    """
    conn, release = _get_db()
    try:
        cur = conn.cursor()

        params = []
        where = _build_where_clause(
            params, current, date_from, date_to, category, outcome, tenant_id, cursor
        )

        cur.execute(f"""
            SELECT * FROM audit_trail
            WHERE {where}
            ORDER BY occurred_at ASC, id ASC
            LIMIT %s
        """, params + [limit + 1])

        rows = cur.fetchall()
        cur.close()

        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
            cursor = rows[-1]["occurred_at"].isoformat() if rows else None
        else:
            cursor = None

        leef_lines = [_row_to_leef(dict(r)) for r in rows]
        output = "\n".join(leef_lines) + ("\n" if leef_lines else "")

        return StreamingResponse(
            io.StringIO(output),
            media_type="text/plain",
            headers={
                "Content-Disposition": f'attachment; filename="audit_trail_{date_from or "all"}.leef"',
                "X-Cursor": cursor or "",
                "X-Has-More": str(has_more).lower(),
            }
        )
    finally:
        release(conn)


@router.get("/audit-event", response_model=SIEMExportResponse)
def export_audit_event_json(
    current: CurrentUser,
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    cursor: Optional[str] = Query(None),
):
    """Export audit_event as newline-delimited JSON with cursor pagination."""
    conn, release = _get_db()
    try:
        cur = conn.cursor()

        params = []
        # Use occurred_at for cursor on audit_event too
        where = _build_where_clause(
            params, current, date_from, date_to, category, outcome, tenant_id, cursor
        )

        cur.execute(f"""
            SELECT * FROM audit_event
            WHERE {where}
            ORDER BY occurred_at ASC, id ASC
            LIMIT %s
        """, params + [limit + 1])

        rows = cur.fetchall()
        cur.close()

        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
            cursor = rows[-1]["occurred_at"].isoformat() if rows else None
        else:
            cursor = None

        data = [_row_to_json(r) for r in rows]
        return SIEMExportResponse(data=data, cursor=cursor, has_more=has_more, format="json")
    finally:
        release(conn)


@router.get("/audit-event.cef")
def export_audit_event_cef(
    current: CurrentUser,
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    cursor: Optional[str] = Query(None),
):
    """Export audit_event as CEF (Common Event Format) with cursor pagination."""
    conn, release = _get_db()
    try:
        cur = conn.cursor()

        params = []
        where = _build_where_clause(
            params, current, date_from, date_to, category, outcome, tenant_id, cursor
        )

        cur.execute(f"""
            SELECT * FROM audit_event
            WHERE {where}
            ORDER BY occurred_at ASC, id ASC
            LIMIT %s
        """, params + [limit + 1])

        rows = cur.fetchall()
        cur.close()

        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
            cursor = rows[-1]["occurred_at"].isoformat() if rows else None
        else:
            cursor = None

        cef_lines = [_row_to_cef(dict(r)) for r in rows]
        output = "\n".join(cef_lines) + ("\n" if cef_lines else "")

        return StreamingResponse(
            io.StringIO(output),
            media_type="text/plain",
            headers={
                "Content-Disposition": f'attachment; filename="audit_event_{date_from or "all"}.cef"',
                "X-Cursor": cursor or "",
                "X-Has-More": str(has_more).lower(),
            }
        )
    finally:
        release(conn)


@router.get("/audit-event.leef")
def export_audit_event_leef(
    current: CurrentUser,
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
    cursor: Optional[str] = Query(None),
):
    """Export audit_event as LEEF (Log Event Extended Format) with cursor pagination."""
    conn, release = _get_db()
    try:
        cur = conn.cursor()

        params = []
        where = _build_where_clause(
            params, current, date_from, date_to, category, outcome, tenant_id, cursor
        )

        cur.execute(f"""
            SELECT * FROM audit_event
            WHERE {where}
            ORDER BY occurred_at ASC, id ASC
            LIMIT %s
        """, params + [limit + 1])

        rows = cur.fetchall()
        cur.close()

        has_more = len(rows) > limit
        if has_more:
            rows = rows[:limit]
            cursor = rows[-1]["occurred_at"].isoformat() if rows else None
        else:
            cursor = None

        leef_lines = [_row_to_leef(dict(r)) for r in rows]
        output = "\n".join(leef_lines) + ("\n" if leef_lines else "")

        return StreamingResponse(
            io.StringIO(output),
            media_type="text/plain",
            headers={
                "Content-Disposition": f'attachment; filename="audit_event_{date_from or "all"}.leef"',
                "X-Cursor": cursor or "",
                "X-Has-More": str(has_more).lower(),
            }
        )
    finally:
        release(conn)


@router.get("/health")
def siem_health():
    """Health check endpoint for SIEM export service."""
    return {"status": "ok", "service": "siem-export", "formats": ["json", "cef", "leef"]}