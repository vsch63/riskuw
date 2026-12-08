"""
backend/routers/queue.py
─────────────────────────
GET  /queue/               — paginated queue with filters
GET  /queue/{id}           — single case
POST /queue/assign         — assign to underwriter
POST /queue/decide         — manual UW decision
POST /queue/aps/request    — raise APS request
GET  /queue/aps/{case_id}  — APS requests for a case
POST /queue/aps/update     — update APS status
GET  /queue/underwriters   — list eligible UW users

Tables: policy_admin_queue · aps_request · uw_user · audit_trail
"""
from fastapi import APIRouter, Request
from pydantic import BaseModel
from deps import CurrentUser
from services.case_access import require_case_access, require_assignee, require_underwriter
from backend.services.error_handler import (
    raise_not_found_error,
    raise_unprocessable_error,
    raise_insufficient_permissions,
)

router = APIRouter(prefix="/queue", tags=["queue"])


def _get_db(request: Request):
    from database import get_conn, release_conn
    import psycopg2.extras
    conn = get_conn(request, use_request_conn=True)
    conn.cursor_factory = psycopg2.extras.RealDictCursor
    def _release(c):
        release_conn(c, request)
    return conn, _release


def _row(r) -> dict:
    return dict(r) if hasattr(r, "keys") else {}


# ── Queue list ────────────────────────────────────────────────────────────────

@router.get("/")
def list_queue(
    request: Request,
    current: CurrentUser,
    page_size: int = 50,
    page: int = 1,
    status: str | None = None,
):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        tenant_id = current.tenant_id if current else "00000000-0000-0000-0000-000000000001"
        where = "WHERE tenant_id = %s"
        params: list = [tenant_id]
        if status:
            where += " AND status = %s"
            params.append(status)
        offset = (page - 1) * page_size
        cur.execute(
            f"""
            SELECT id, applicant_ref, applicant_name, product_code,
                   face_amount, age, gender, outcome, risk_class,
                   net_debit_points, approved_premium, status,
                   decision_date AS created_at, source, case_id
            FROM policy_admin_queue
            {where}
            ORDER BY decision_date DESC
            LIMIT %s OFFSET %s
            """,
            (*params, page_size, offset),
        )
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


@router.get("/count")
def queue_count(request: Request, current: CurrentUser):
    """Count of actionable (not yet decided) cases for the sidebar badge.
    Declared BEFORE /{case_id} so the static path wins route matching."""
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        tenant_id = current.tenant_id
        cur.execute(
            "SELECT COUNT(*) AS n FROM policy_admin_queue "
            "WHERE tenant_id = %s "
            "AND status IN ('UNPROCESSED','PENDING','IN_PROGRESS','IN_REVIEW')",
            (tenant_id,),
        )
        row = cur.fetchone()
        cur.close()
        # Rows are dict-like in this app (see _row helper); COUNT(*) is aliased `n`
        return {"pending": int(row["n"] or 0) if row else 0}
    finally:
        release(conn)


@router.get("/underwriters")
def list_underwriters(request: Request, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT username, full_name, role FROM uw_user "
            "WHERE role IN ('underwriter','senior_underwriter','admin','super_admin') "
            "AND is_active=true AND is_deleted=false AND tenant_id=%s ORDER BY username",
            (current.tenant_id,),
        )
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


@router.get("/{case_id}")
def get_case(request: Request, case_id: str, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        tenant_id = current.tenant_id if current else "00000000-0000-0000-0000-000000000001"
        cur.execute(
            "SELECT * FROM policy_admin_queue WHERE id=%s AND tenant_id = %s",
            (case_id, tenant_id),
        )
        row = cur.fetchone()
        cur.close()
        if not row:
            raise_not_found_error("UW_CASE_NOT_FOUND", f"Case not found: {case_id}")
        return _row(row)
    finally:
        release(conn)


# ── Assign ────────────────────────────────────────────────────────────────────

class AssignRequest(BaseModel):
    case_id: str
    assigned_to: str


@router.post("/assign")
def assign_case(request: Request, body: AssignRequest, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        require_case_access(cur, current, body.case_id, write=True)
        require_assignee(cur, current, body.assigned_to)
        from routers.workbench import _ensure_assignment
        _ensure_assignment(cur, int(body.case_id))
        cur.execute("UPDATE case_assignments SET assigned_to=%s, assigned_by=%s, updated_at=now() WHERE case_ref_id=%s",
                    (body.assigned_to, current.username, body.case_id))
        tenant_id = current.tenant_id if current else "00000000-0000-0000-0000-000000000001"
        cur.execute(
            "UPDATE policy_admin_queue SET status='IN_REVIEW' WHERE id=%s AND tenant_id = %s",
            (body.case_id, tenant_id),
        )
        conn.commit()
        cur.close()
        return {"status": "assigned", "case_id": body.case_id, "assigned_to": body.assigned_to}
    finally:
        release(conn)


# ── Decide ────────────────────────────────────────────────────────────────────

class DecideRequest(BaseModel):
    case_id: str
    outcome: str
    risk_class: str | None = None
    notes: str | None = None
    table_rating: int | None = None
    flat_extra: float | None = None


@router.post("/decide")
def decide_case(request: Request, body: DecideRequest, current: CurrentUser):
    require_underwriter(current)
    if body.outcome not in {"APPROVED", "APPROVED_STP", "APPROVED_RATED", "REFERRED", "DECLINED", "POSTPONED"}:
        raise_unprocessable_error("VALIDATION_INVALID_ENUM", "Invalid final outcome")
    if not (body.notes or "").strip():
        raise_unprocessable_error("VALIDATION_MISSING_FIELD", "A reason is required for the final decision")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        # Resolve queue id from case_id (UUID)
        # case_id can be either the queue integer id or the uw_case UUID
        queue_id = None
        case_ref_id = None
        try:
            # Try as integer queue id first
            queue_id = int(body.case_id)
            # Get the case_ref_id from queue
            cur.execute("SELECT case_id FROM policy_admin_queue WHERE id=%s AND tenant_id=%s", (queue_id, current.tenant_id))
            row = cur.fetchone()
            if row:
                case_ref_id = str(row["case_id"] if isinstance(row, dict) else row[0])
        except ValueError:
            # Treat as UUID case_id
            case_ref_id = body.case_id
            # Get queue id from case_ref_id
            cur.execute("SELECT id FROM policy_admin_queue WHERE case_id=%s AND tenant_id=%s", (case_ref_id, current.tenant_id))
            row = cur.fetchone()
            if row:
                queue_id = row["id"] if isinstance(row, dict) else row[0]

        if not queue_id or not case_ref_id:
            raise_not_found_error("UW_CASE_NOT_FOUND", f"Case not found: {body.case_id}")

        # Check access using queue id
        cur.execute("SELECT id FROM policy_admin_queue WHERE id=%s AND tenant_id=%s FOR UPDATE", (queue_id, current.tenant_id))
        if not cur.fetchone():
            raise_not_found_error("UW_CASE_NOT_FOUND", f"Case not found: {body.case_id}")

        cur.execute("SELECT COUNT(*) AS count FROM case_requirements WHERE case_ref_id=%s AND status='REQUESTED'", (queue_id,))
        pending = cur.fetchone()
        if body.outcome in {"APPROVED", "APPROVED_STP", "APPROVED_RATED", "DECLINED"} and (pending[0] if isinstance(pending, tuple) else pending["count"]):
            raise_unprocessable_error("UW_REQUIREMENTS_OUTSTANDING", "Resolve pending requirements before deciding")
        tenant_id = current.tenant_id if current else "00000000-0000-0000-0000-000000000001"
        cur.execute(
            "UPDATE policy_admin_queue SET outcome=%s, risk_class=%s, reason=%s, status='PROCESSED', processed_at=now() WHERE id=%s AND tenant_id = %s",
            (body.outcome, body.risk_class, body.notes.strip(), queue_id, tenant_id),
        )
        cur.execute("INSERT INTO case_notes (case_ref_id, author, note) VALUES (%s,%s,%s)",
                    (queue_id, current.username, f"[DECISION] {body.outcome}: {body.notes.strip()}"))
        conn.commit()
        cur.close()
        return {"status": "decided", "case_id": case_ref_id, "outcome": body.outcome}
    finally:
        release(conn)


# ── APS ───────────────────────────────────────────────────────────────────────

def _aps_case(cur, current, identifier):
    """Resolve a UUID case or its explicitly linked numeric queue row."""
    cur.execute(
        "SELECT c.id::text AS case_id, c.application_id FROM uw_case c "
        "WHERE c.tenant_id=%s AND (c.id::text=%s OR c.id::text IN "
        "(SELECT case_id FROM policy_admin_queue WHERE id::text=%s AND tenant_id=%s))",
        (current.tenant_id, identifier, identifier, current.tenant_id),
    )
    row = cur.fetchone()
    if not row:
        raise_not_found_error("UW_CASE_NOT_FOUND", "Linked underwriting case not found")
    return dict(row) if hasattr(row, "keys") else dict(zip(["case_id", "application_id"], row))


class APSRequest(BaseModel):
    case_id: str
    physician_name: str | None = None
    physician_address: str | None = None
    physician_phone: str | None = None
    notes: str | None = None
    rule_name: str | None = None


@router.post("/aps/request")
def create_aps_request(request: Request, body: APSRequest, current: CurrentUser):
    require_underwriter(current)
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        case = _aps_case(cur, current, body.case_id)
        cur.execute(
            """
            INSERT INTO aps_request
                (case_id, application_id, tenant_id, physician_name, physician_address,
                 physician_phone, notes, rule_name, status, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'PENDING', %s)
            RETURNING id::text
            """,
            (
                case["case_id"], case["application_id"], current.tenant_id, body.physician_name, body.physician_address,
                body.physician_phone, body.notes, body.rule_name, current.username,
            ),
        )
        inserted = cur.fetchone()
        new_id = inserted[0] if isinstance(inserted, tuple) else inserted["id"]
        conn.commit()
        cur.close()
        return {"status": "created", "aps_request_id": new_id}
    finally:
        release(conn)


@router.get("/aps/{case_id}")
def get_aps_requests(request: Request, case_id: str, current: CurrentUser):
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        case = _aps_case(cur, current, case_id)
        cur.execute(
            "SELECT * FROM aps_request WHERE case_id::text=%s AND tenant_id=%s ORDER BY requested_at DESC",
            (case["case_id"], current.tenant_id),
        )
        rows = cur.fetchall()
        cur.close()
        return [_row(r) for r in rows]
    finally:
        release(conn)


class APSUpdate(BaseModel):
    aps_id: str
    status: str
    notes: str | None = None
    document_ref: str | None = None


@router.post("/aps/update")
def update_aps(request: Request, body: APSUpdate, current: CurrentUser):
    require_underwriter(current)
    if body.status not in {"PENDING", "RECEIVED", "WAIVED", "CANCELLED"}:
        raise_unprocessable_error("VALIDATION_INVALID_ENUM", "Invalid APS status")
    conn, release = _get_db(request)
    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE aps_request SET status=%s, notes=%s, document_ref=%s, "
            "received_at=CASE WHEN %s='RECEIVED' THEN now() ELSE received_at END, "
            "updated_at=now() WHERE id=%s::uuid AND tenant_id=%s RETURNING id",
            (body.status, body.notes, body.document_ref, body.status, body.aps_id, current.tenant_id),
        )
        if not cur.fetchone():
            raise_not_found_error("DB_RECORD_NOT_FOUND", "APS request not found")
        conn.commit()
        cur.close()
        return {"status": "updated", "aps_id": body.aps_id}
    finally:
        release(conn)
