"""
backend/routers/erasure.py
──────────────────────────
Erasure Request API for DPDP/IRDAI Compliance (Task 7).

Endpoints for managing and executing erasure requests:
- POST /erasure/requests - Create new erasure request
- GET /erasure/requests - List erasure requests
- GET /erasure/requests/{request_id} - Get request status
- POST /erasure/requests/{request_id}/execute - Execute erasure (dry-run or actual)
- POST /erasure/requests/{request_id}/review - Review/approve/reject request
- GET /erasure/pii-fields - List PII field registry
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Optional, List, Dict, Any

import psycopg2
from fastapi import APIRouter, HTTPException, Query, Body, Depends
from pydantic import BaseModel, Field, EmailStr

from deps import CurrentUser
from services.erasure_engine import (
    ErasureEngine,
    ErasureStatus,
    ErasureAction,
    PIIFieldRule,
    DEFAULT_PII_RULES,
    execute_erasure_request,
    create_erasure_request,
)

router = APIRouter(prefix="/erasure", tags=["erasure"])


# ──────────────────────────────────────────────────────────────────────────────
# Models
# ──────────────────────────────────────────────────────────────────────────────

class ErasureRequestCreate(BaseModel):
    """Create erasure request."""
    applicant_ref: str = Field(..., description="Applicant reference to erase")
    requestor_email: EmailStr = Field(..., description="Email of requestor")
    requestor_role: str = Field(..., description="Role of requestor (e.g., DATA_SUBJECT, DPO, SUPER_ADMIN)")
    country_code: str = Field(..., min_length=2, max_length=3, description="Country code (ISO 3166)")
    legal_basis: str = Field(..., description="Legal basis (e.g., DPDP_SEC_12, GDPR_ART_17, USER_REQUEST)")
    irdai_override: bool = Field(False, description="Request IRDAI override (super_admin only)")
    irdai_reason: Optional[str] = Field(None, description="Reason for IRDAI override")


class ErasureRequestReview(BaseModel):
    """Review erasure request."""
    action: str = Field(..., pattern="^(APPROVE|REJECT)$", description="APPROVE or REJECT")
    reviewer_email: EmailStr = Field(..., description="Email of reviewer")
    reviewer_notes: Optional[str] = Field(None, description="Review notes")


class ErasureExecuteRequest(BaseModel):
    """Execute erasure request."""
    dry_run: bool = Field(True, description="If true, only simulate")
    executor_email: EmailStr = Field(..., description="Email of executor")
    irdai_override: bool = Field(False, description="Override IRDAI blocking (super_admin only)")
    irdai_reason: Optional[str] = Field(None, description="Reason for IRDAI override")


class ErasureRequestResponse(BaseModel):
    """Erasure request response."""
    id: str
    tenant_id: str
    applicant_ref: str
    requestor_email: str
    requestor_role: str
    country_code: str
    legal_basis: str
    status: str
    irdai_override: bool
    irdai_reason: Optional[str]
    requested_at: datetime
    reviewed_at: Optional[datetime]
    reviewed_by: Optional[str]
    executed_at: Optional[datetime]
    executed_by: Optional[str]
    notes: Optional[str]

    class Config:
        from_attributes = True


class ErasureExecuteResponse(BaseModel):
    """Erasure execution response."""
    request_id: str
    status: str
    tables_processed: int
    rows_affected: int
    pii_fields_processed: int
    blocked_reason: Optional[str]
    errors: List[str]
    started_at: datetime
    completed_at: datetime


class PIIFieldRuleResponse(BaseModel):
    """PII field rule response."""
    table_name: str
    column_name: str
    action: str
    is_primary_key: bool
    is_foreign_key: bool
    references_table: Optional[str]
    references_column: Optional[str]
    mask_pattern: Optional[str]


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _require_super_admin(current: CurrentUser):
    """Ensure caller is platform super_admin for sensitive operations."""
    if current.role != "super_admin":
        raise HTTPException(403, "Operation requires platform administrator role")


# ──────────────────────────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────────────────────────

@router.post("/requests", response_model=ErasureRequestResponse, status_code=201)
def create_erasure_request_endpoint(
    current: CurrentUser,
    request: ErasureRequestCreate,
):
    """Create a new erasure request.

    Regular users can create requests for their tenant.
    IRDAI override requires super_admin role.
    """
    if request.irdai_override:
        _require_super_admin(current)

    request_id = create_erasure_request(
        tenant_id=current.tenant_id,
        applicant_ref=request.applicant_ref,
        requestor_email=request.requestor_email,
        requestor_role=request.requestor_role,
        country_code=request.country_code.upper(),
        legal_basis=request.legal_basis,
        irdai_override=request.irdai_override,
        irdai_reason=request.irdai_reason,
    )

    # Fetch created request
    engine = ErasureEngine()
    created = engine.get_erasure_status(request_id)
    if not created:
        raise HTTPException(500, "Request created but not found")

    return ErasureRequestResponse(**created)


@router.get("/requests", response_model=List[ErasureRequestResponse])
def list_erasure_requests(
    current: CurrentUser,
    status: Optional[str] = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List erasure requests for current tenant.

    Regular users see only their tenant's requests.
    Super admins can use tenant_id query param (not implemented here - see admin endpoint).
    """
    engine = ErasureEngine()
    requests = engine.list_erasure_requests(
        tenant_id=current.tenant_id,
        status=status,
        limit=limit,
        offset=offset,
    )
    return [ErasureRequestResponse(**r) for r in requests]


@router.get("/requests/{request_id}", response_model=ErasureRequestResponse)
def get_erasure_request(
    current: CurrentUser,
    request_id: str,
):
    """Get erasure request details."""
    engine = ErasureEngine()
    request = engine.get_erasure_status(request_id)

    if not request:
        raise HTTPException(404, "Erasure request not found")

    # Tenant isolation
    if str(request["tenant_id"]) != current.tenant_id and current.role != "super_admin":
        raise HTTPException(403, "Access denied")

    return ErasureRequestResponse(**request)


@router.post("/requests/{request_id}/execute", response_model=ErasureExecuteResponse)
def execute_erasure_request_endpoint(
    current: CurrentUser,
    request_id: str,
    request: ErasureExecuteRequest,
):
    """Execute an erasure request.

    - Regular users can execute requests for their tenant
    - Super admins can execute for any tenant
    - IRDAI override requires super_admin role
    - dry_run=true (default) only simulates
    """
    engine = ErasureEngine()
    erasure_request = engine.get_erasure_status(request_id)

    if not erasure_request:
        raise HTTPException(404, "Erasure request not found")

    # Tenant isolation
    if str(erasure_request["tenant_id"]) != current.tenant_id and current.role != "super_admin":
        raise HTTPException(403, "Access denied")

    # Check request status - only APPROVED or BLOCKED_IRDAI (with override) can be executed
    if erasure_request["status"] not in ("APPROVED", "BLOCKED_IRDAI"):
        raise HTTPException(400, f"Cannot execute request in status: {erasure_request['status']}")

    # IRDAI override check
    if request.irdai_override:
        _require_super_admin(current)

    result = execute_erasure_request(
        request_id=request_id,
        requestor_email=request.executor_email,
        irdai_override=request.irdai_override,
        irdai_reason=request.irdai_reason,
        dry_run=request.dry_run,
    )

    return ErasureExecuteResponse(
        request_id=result.request_id,
        status=result.status.value,
        tables_processed=result.tables_processed,
        rows_affected=result.rows_affected,
        pii_fields_processed=result.pii_fields_processed,
        blocked_reason=result.blocked_reason,
        errors=result.errors,
        started_at=result.started_at,
        completed_at=result.completed_at or datetime.now(),
    )


@router.post("/requests/{request_id}/review", response_model=ErasureRequestResponse)
def review_erasure_request(
    current: CurrentUser,
    request_id: str,
    request: ErasureRequestReview,
):
    """Review an erasure request (APPROVE or REJECT).

    Typically done by DPO or compliance officer.
    """
    engine = ErasureEngine()
    erasure_request = engine.get_erasure_status(request_id)

    if not erasure_request:
        raise HTTPException(404, "Erasure request not found")

    # Tenant isolation
    if str(erasure_request["tenant_id"]) != current.tenant_id and current.role != "super_admin":
        raise HTTPException(403, "Access denied")

    if erasure_request["status"] != "PENDING":
        raise HTTPException(400, f"Request is not in PENDING status: {erasure_request['status']}")

    conn = psycopg2.connect(os.environ["DATABASE_URL"])
    try:
        with conn.cursor() as cur:
            new_status = "APPROVED" if request.action == "APPROVE" else "REJECTED"
            cur.execute("""
                UPDATE erasure_request
                SET status = %s, reviewed_at = NOW(), reviewed_by = %s, notes = %s
                WHERE id = %s
            """, (new_status, request.reviewer_email, request.reviewer_notes, request_id))
            conn.commit()
    finally:
        conn.close()

    # Fetch updated
    updated = engine.get_erasure_status(request_id)
    return ErasureRequestResponse(**updated)


@router.get("/pii-fields", response_model=List[PIIFieldRuleResponse])
def list_pii_fields(current: CurrentUser):
    """List all PII field rules (registry + defaults). Requires authentication."""
    rules = []

    # From DEFAULT_PII_RULES
    for rule in DEFAULT_PII_RULES:
        rules.append(PIIFieldRuleResponse(
            table_name=rule.table_name,
            column_name=rule.column_name,
            action=rule.action.value,
            is_primary_key=rule.is_primary_key,
            is_foreign_key=rule.is_foreign_key,
            references_table=rule.references_table,
            references_column=rule.references_column,
            mask_pattern=rule.mask_pattern,
        ))

    # From database registry
    engine = ErasureEngine()
    engine._load_pii_rules()
    for rule in engine._pii_rules:
        # Check if already in defaults
        exists = any(r.table_name == rule.table_name and r.column_name == rule.column_name for r in rules)
        if not exists:
            rules.append(PIIFieldRuleResponse(
                table_name=rule.table_name,
                column_name=rule.column_name,
                action=rule.action.value,
                is_primary_key=rule.is_primary_key,
                is_foreign_key=rule.is_foreign_key,
                references_table=rule.references_table,
                references_column=rule.references_column,
                mask_pattern=rule.mask_pattern,
            ))

    return rules


@router.get("/pii-fields/{table_name}", response_model=List[PIIFieldRuleResponse])
def get_pii_fields_for_table(current: CurrentUser, table_name: str):
    """Get PII field rules for a specific table. Requires authentication."""
    rules = []

    for rule in DEFAULT_PII_RULES:
        if rule.table_name == table_name:
            rules.append(PIIFieldRuleResponse(
                table_name=rule.table_name,
                column_name=rule.column_name,
                action=rule.action.value,
                is_primary_key=rule.is_primary_key,
                is_foreign_key=rule.is_foreign_key,
                references_table=rule.references_table,
                references_column=rule.references_column,
                mask_pattern=rule.mask_pattern,
            ))

    engine = ErasureEngine()
    engine._load_pii_rules()
    for rule in engine._pii_rules:
        if rule.table_name == table_name:
            exists = any(r.table_name == rule.table_name and r.column_name == rule.column_name for r in rules)
            if not exists:
                rules.append(PIIFieldRuleResponse(
                    table_name=rule.table_name,
                    column_name=rule.column_name,
                    action=rule.action.value,
                    is_primary_key=rule.is_primary_key,
                    is_foreign_key=rule.is_foreign_key,
                    references_table=rule.references_table,
                    references_column=rule.references_column,
                    mask_pattern=rule.mask_pattern,
                ))

    return rules