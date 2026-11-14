"""Shared tenant boundary for queue/workbench parent and child records."""
from fastapi import HTTPException

UNDERWRITER_ROLES = {"underwriter", "senior_underwriter", "admin", "super_admin"}


def require_underwriter(current):
    if current.role not in UNDERWRITER_ROLES:
        raise HTTPException(403, "Underwriter role required")


def require_case_access(cur, current, case_id, *, write=False):
    if write:
        require_underwriter(current)
    cur.execute(
        "SELECT id FROM policy_admin_queue WHERE id=%s AND tenant_id=%s FOR UPDATE",
        (case_id, current.tenant_id),
    )
    if not cur.fetchone():
        raise HTTPException(404, "Case not found")


def require_assignee(cur, current, username):
    cur.execute(
        "SELECT username FROM uw_user WHERE username=%s AND tenant_id=%s "
        "AND is_active=true AND is_deleted=false "
        "AND role IN ('underwriter','senior_underwriter','admin','super_admin')",
        (username, current.tenant_id),
    )
    if not cur.fetchone():
        raise HTTPException(400, "Assignee must be an active underwriter in this tenant")
