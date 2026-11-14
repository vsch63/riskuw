"""
backend/routers/retention.py
────────────────────────────
Retention Job Engine Admin API (Task 6).

Endpoints for managing and executing retention policies:
- GET /retention/status - Get retention status for all policies
- POST /retention/run - Execute retention job (dry-run or actual)
- GET /retention/overrides - List tenant retention overrides
- POST /retention/overrides - Set tenant retention override
- DELETE /retention/overrides/{table_name} - Remove tenant retention override
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, List, Dict, Any

from fastapi import APIRouter, HTTPException, Query, Depends, Body
from pydantic import BaseModel, Field

from deps import CurrentUser
from services.retention_engine import (
    RetentionEngine,
    RetentionPolicyType,
    DEFAULT_POLICIES,
    run_retention_job,
    get_retention_status,
)

router = APIRouter(prefix="/retention", tags=["retention"])


# ──────────────────────────────────────────────────────────────────────────────
# Models
# ──────────────────────────────────────────────────────────────────────────────

class RetentionPolicyInfo(BaseModel):
    """Retention policy information."""
    table_name: str
    policy_type: str
    retention_years: int
    is_mandatory: bool
    description: str
    cutoff_date: str
    rows_eligible_for_deletion: int


class RetentionStatusResponse(BaseModel):
    """Full retention status response."""
    tenant_id: Optional[str]
    policies: List[RetentionPolicyInfo]
    generated_at: str


class RunRetentionRequest(BaseModel):
    """Request to run retention job."""
    tenant_id: Optional[str] = Field(None, description="Specific tenant (super_admin only)")
    dry_run: bool = Field(True, description="If true, only report what would be deleted")


class RetentionJobResultItem(BaseModel):
    """Single retention job result."""
    policy_type: str
    table_name: str
    rows_deleted: int
    partitions_dropped: List[str]
    errors: List[str]
    started_at: str
    completed_at: str
    success: bool


class RunRetentionResponse(BaseModel):
    """Retention job execution response."""
    results: List[RetentionJobResultItem]
    total_rows_deleted: int
    overall_success: bool


class RetentionOverrideCreate(BaseModel):
    """Create/update retention override."""
    table_name: str = Field(..., description="Table to override (e.g., audit_event, audit_trail)")
    retention_years: int = Field(..., ge=1, le=25, description="Retention period in years (1-25)")


class RetentionOverrideResponse(BaseModel):
    """Retention override response."""
    tenant_id: str
    table_name: str
    retention_years: int
    updated_at: str
    updated_by: Optional[str]


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _require_super_admin(current: CurrentUser):
    """Ensure caller is platform super_admin for cross-tenant operations."""
    if current.role != "super_admin":
        raise HTTPException(403, "Operation requires platform administrator role")


def _get_db():
    from database import get_conn, release_conn
    import psycopg2.extras
    conn = get_conn()
    conn.cursor_factory = psycopg2.extras.RealDictCursor
    return conn, release_conn


# ──────────────────────────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/status", response_model=RetentionStatusResponse)
def get_retention_status_endpoint(
    current: CurrentUser,
    tenant_id: Optional[str] = Query(None, description="Specific tenant (super_admin only)"),
):
    """Get retention status for all policies.

    Regular users see status for their tenant only.
    Super admins can query any tenant or all tenants (tenant_id=null).
    """
    # Determine effective tenant
    if tenant_id:
        _require_super_admin(current)
        effective_tenant = tenant_id
    else:
        effective_tenant = current.tenant_id

    engine = RetentionEngine()
    status = engine.get_retention_status(tenant_id=effective_tenant)

    policies = []
    for table_name, info in status.items():
        policies.append(RetentionPolicyInfo(
            table_name=table_name,
            policy_type=info["policy_type"],
            retention_years=info["retention_years"],
            is_mandatory=info["is_mandatory"],
            description=info["description"],
            cutoff_date=info["cutoff_date"],
            rows_eligible_for_deletion=info["rows_eligible_for_deletion"],
        ))

    return RetentionStatusResponse(
        tenant_id=effective_tenant,
        policies=policies,
        generated_at=datetime.now().isoformat(),
    )


@router.post("/run", response_model=RunRetentionResponse)
def run_retention_job_endpoint(
    current: CurrentUser,
    request: RunRetentionRequest,
):
    """Execute retention job.

    - Regular users can only run for their own tenant
    - Super admins can run for any tenant or all tenants
    - dry_run=true (default) only reports what would be deleted
    - dry_run=false actually deletes data
    """
    # Determine effective tenant
    if request.tenant_id:
        _require_super_admin(current)
        effective_tenant = request.tenant_id
    else:
        effective_tenant = current.tenant_id

    # Execute retention job
    results = run_retention_job(tenant_id=effective_tenant, dry_run=request.dry_run)

    result_items = []
    total_rows_deleted = 0
    overall_success = True

    for result in results:
        item = RetentionJobResultItem(
            policy_type=result.policy_type.value,
            table_name=result.table_name,
            rows_deleted=result.rows_deleted,
            partitions_dropped=result.partitions_dropped,
            errors=result.errors,
            started_at=result.started_at.isoformat(),
            completed_at=result.completed_at.isoformat(),
            success=result.success,
        )
        result_items.append(item)
        total_rows_deleted += result.rows_deleted
        if not result.success:
            overall_success = False

    return RunRetentionResponse(
        results=result_items,
        total_rows_deleted=total_rows_deleted,
        overall_success=overall_success,
    )


@router.get("/overrides", response_model=List[RetentionOverrideResponse])
def list_retention_overrides(
    current: CurrentUser,
    tenant_id: Optional[str] = Query(None, description="Specific tenant (super_admin only)"),
):
    """List tenant retention overrides.

    Regular users see overrides for their tenant only.
    Super admins can query any tenant.
    """
    if tenant_id:
        _require_super_admin(current)
        effective_tenant = tenant_id
    else:
        effective_tenant = current.tenant_id

    conn, release = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT tenant_id, table_name, retention_years, updated_at, updated_by
                FROM tenant_retention_overrides
                WHERE tenant_id = %s
                ORDER BY table_name
            """, (effective_tenant,))
            rows = cur.fetchall()

        return [
            RetentionOverrideResponse(
                tenant_id=str(row["tenant_id"]),
                table_name=row["table_name"],
                retention_years=row["retention_years"],
                updated_at=row["updated_at"].isoformat() if row["updated_at"] else "",
                updated_by=str(row["updated_by"]) if row["updated_by"] else None,
            )
            for row in rows
        ]
    finally:
        release(conn)


@router.post("/overrides", response_model=RetentionOverrideResponse)
def set_retention_override(
    current: CurrentUser,
    request: RetentionOverrideCreate,
    tenant_id: Optional[str] = Query(None, description="Target tenant (super_admin only)"),
):
    """Set or update tenant retention override.

    - Regular users can only set overrides for their own tenant
    - Super admins can set overrides for any tenant
    - IRDAI-mandated tables (policy, policy_document, uw_decision) cannot be overridden
    """
    if tenant_id:
        _require_super_admin(current)
        effective_tenant = tenant_id
    else:
        effective_tenant = current.tenant_id

    engine = RetentionEngine()
    success = engine.set_tenant_retention_override(
        tenant_id=effective_tenant,
        table_name=request.table_name,
        years=request.retention_years,
    )

    if not success:
        raise HTTPException(400, f"Cannot override retention for {request.table_name} - IRDAI mandated or invalid table")

    # Fetch the created/updated override
    conn, release = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT tenant_id, table_name, retention_years, updated_at, updated_by
                FROM tenant_retention_overrides
                WHERE tenant_id = %s AND table_name = %s
            """, (effective_tenant, request.table_name))
            row = cur.fetchone()

        if not row:
            raise HTTPException(500, "Override created but not found")

        return RetentionOverrideResponse(
            tenant_id=str(row["tenant_id"]),
            table_name=row["table_name"],
            retention_years=row["retention_years"],
            updated_at=row["updated_at"].isoformat() if row["updated_at"] else "",
            updated_by=str(row["updated_by"]) if row["updated_by"] else None,
        )
    finally:
        release(conn)


@router.delete("/overrides/{table_name}")
def delete_retention_override(
    current: CurrentUser,
    table_name: str,
    tenant_id: Optional[str] = Query(None, description="Target tenant (super_admin only)"),
):
    """Delete tenant retention override (revert to default).

    - Regular users can only delete overrides for their own tenant
    - Super admins can delete overrides for any tenant
    """
    if tenant_id:
        _require_super_admin(current)
        effective_tenant = tenant_id
    else:
        effective_tenant = current.tenant_id

    conn, release = _get_db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                DELETE FROM tenant_retention_overrides
                WHERE tenant_id = %s AND table_name = %s
                RETURNING tenant_id
            """, (effective_tenant, table_name))
            row = cur.fetchone()

        if not row:
            raise HTTPException(404, f"Override for {table_name} not found")

        conn.commit()
        return {"message": f"Retention override for {table_name} deleted", "tenant_id": str(row["tenant_id"])}
    finally:
        release(conn)


@router.get("/policies", response_model=List[Dict[str, Any]])
def list_default_policies():
    """List all default retention policies (read-only reference)."""
    return [
        {
            "policy_type": policy.policy_type.value,
            "table_name": policy.table_name,
            "retention_years": policy.retention_years,
            "partition_column": policy.partition_column,
            "tenant_id_column": policy.tenant_id_column,
            "is_mandatory": policy.is_mandatory,
            "description": policy.description,
        }
        for policy in DEFAULT_POLICIES
    ]