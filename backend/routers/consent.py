"""
backend/routers/consent.py
──────────────────────────
Consent Management API for DPDP/IRDAI/GDPR Compliance (Task 8).

Endpoints:
- GET /consent/purposes - List consent purpose registry
- POST /consent/purposes - Create consent purpose (admin)
- PATCH /consent/purposes/{code} - Update consent purpose (admin)

- GET /consent/requests - List consent requests
- GET /consent/requests/{applicant_ref} - Get applicant consent summary
- POST /consent/requests - Grant consent
- POST /consent/requests/{applicant_ref}/withdraw - Withdraw consent
- POST /consent/requests/{applicant_ref}/grant-required - Grant all required consents

- GET /consent/log - List consent audit log
- GET /consent/log/{consent_request_id} - Get log for specific request

- GET /consent/policy-versions - List consent policy versions
- POST /consent/policy-versions - Create policy version (admin)
- GET /consent/policy-versions/active - Get active policy version

- GET /consent/compliance - Check tenant consent requirements
- POST /consent/compliance - Set tenant consent requirements (admin)
"""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional, Dict, Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Body, Depends, status
from pydantic import BaseModel, Field, EmailStr

from deps import CurrentUser
from services.consent import (
    ConsentManager,
    ConsentPurpose,
    ConsentRequest,
    ConsentLogEntry,
    ConsentPolicyVersion,
    ApplicantConsentSummary,
    ConsentStatus,
    ConsentMethod,
    LegalBasis,
    get_consent_manager,
)

router = APIRouter(prefix="/consent", tags=["consent"])


# ──────────────────────────────────────────────────────────────────────────────
# Models
# ──────────────────────────────────────────────────────────────────────────────

class ConsentPurposeCreate(BaseModel):
    """Create consent purpose."""
    code: str = Field(..., min_length=1, max_length=40, pattern="^[A-Z_]+$")
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None
    legal_basis: str = Field(..., pattern="^(CONSENT|CONTRACT|LEGAL_OBLIGATION|VITAL_INTERESTS|PUBLIC_TASK|LEGITIMATE_INTEREST)$")
    is_required: bool = False
    display_order: int = 0


class ConsentPurposeUpdate(BaseModel):
    """Update consent purpose."""
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None
    legal_basis: Optional[str] = Field(None, pattern="^(CONSENT|CONTRACT|LEGAL_OBLIGATION|VITAL_INTERESTS|PUBLIC_TASK|LEGITIMATE_INTEREST)$")
    is_required: Optional[bool] = None
    display_order: Optional[int] = None
    is_active: Optional[bool] = None


class ConsentPurposeResponse(BaseModel):
    """Consent purpose response."""
    id: UUID
    code: str
    name: str
    description: Optional[str]
    legal_basis: str
    is_required: bool
    display_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConsentGrantRequest(BaseModel):
    """Grant consent request."""
    applicant_ref: str = Field(..., min_length=1, max_length=100)
    purpose_code: str = Field(..., min_length=1, max_length=40)
    consent_version: str = Field("1.0", max_length=20)
    method: ConsentMethod = ConsentMethod.WEB_FORM
    expires_at: Optional[datetime] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    evidence_ref: Optional[str] = None
    notes: Optional[str] = None


class ConsentWithdrawRequest(BaseModel):
    """Withdraw consent request."""
    purpose_code: str = Field(..., min_length=1, max_length=40)
    reason: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None


class ConsentGrantRequiredRequest(BaseModel):
    """Grant all required consents."""
    # applicant_ref comes from path parameter, not body
    consent_version: str = Field(..., max_length=20)
    method: ConsentMethod = ConsentMethod.WEB_FORM
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None


class ConsentRequestResponse(BaseModel):
    """Consent request response."""
    id: UUID
    tenant_id: UUID
    applicant_ref: str
    purpose_code: str
    status: str
    consent_version: str
    method: str
    granted_at: Optional[datetime]
    withdrawn_at: Optional[datetime]
    expires_at: Optional[datetime]
    ip_address: Optional[str]
    user_agent: Optional[str]
    evidence_ref: Optional[str]
    notes: Optional[str]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ConsentLogResponse(BaseModel):
    """Consent log response."""
    id: UUID
    consent_request_id: UUID
    tenant_id: UUID
    applicant_ref: str
    purpose_code: str
    previous_status: Optional[str]
    new_status: str
    changed_by: str
    change_reason: Optional[str]
    change_method: Optional[str]
    ip_address: Optional[str]
    user_agent: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ConsentPolicyVersionCreate(BaseModel):
    """Create consent policy version."""
    version: str = Field(..., min_length=1, max_length=20)
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1)
    purposes: List[str] = Field(..., min_items=1)
    effective_from: Optional[date] = None
    effective_to: Optional[date] = None


class ConsentPolicyVersionResponse(BaseModel):
    """Consent policy version response."""
    id: UUID
    tenant_id: UUID
    version: str
    title: str
    content: str
    purposes: List[str]
    effective_from: date
    effective_to: Optional[date]
    is_active: bool
    created_by: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True


class ApplicantConsentSummaryResponse(BaseModel):
    """Applicant consent summary response."""
    applicant_ref: str
    tenant_id: UUID
    purposes: List[Dict[str, Any]]
    has_required_consent: bool
    missing_required: List[str]
    policy_version: Optional[str]
    updated_at: datetime


class ConsentComplianceResponse(BaseModel):
    """Tenant consent compliance config."""
    consent_required: bool
    consent_version: str


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

def _require_admin(current: CurrentUser):
    """Require admin role for sensitive operations."""
    if current.role not in ("admin", "super_admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Operation requires administrator role")


def _require_super_admin(current: CurrentUser):
    """Require super_admin role for platform operations."""
    if current.role != "super_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Operation requires platform administrator role")


def _to_purpose_response(p: ConsentPurpose) -> ConsentPurposeResponse:
    return ConsentPurposeResponse(
        id=p.id, code=p.code, name=p.name, description=p.description,
        legal_basis=p.legal_basis, is_required=p.is_required,
        display_order=p.display_order, is_active=p.is_active,
        created_at=p.created_at, updated_at=p.updated_at,
    )


def _to_request_response(r: ConsentRequest) -> ConsentRequestResponse:
    return ConsentRequestResponse(
        id=r.id, tenant_id=r.tenant_id, applicant_ref=r.applicant_ref,
        purpose_code=r.purpose_code, status=r.status.value,
        consent_version=r.consent_version, method=r.method.value,
        granted_at=r.granted_at, withdrawn_at=r.withdrawn_at,
        expires_at=r.expires_at, ip_address=r.ip_address,
        user_agent=r.user_agent, evidence_ref=r.evidence_ref,
        notes=r.notes, created_by=r.created_by,
        created_at=r.created_at, updated_at=r.updated_at,
    )


def _to_log_response(l: ConsentLogEntry) -> ConsentLogResponse:
    return ConsentLogResponse(
        id=l.id, consent_request_id=l.consent_request_id,
        tenant_id=l.tenant_id, applicant_ref=l.applicant_ref,
        purpose_code=l.purpose_code, previous_status=l.previous_status,
        new_status=l.new_status, changed_by=l.changed_by,
        change_reason=l.change_reason, change_method=l.change_method,
        ip_address=l.ip_address, user_agent=l.user_agent,
        created_at=l.created_at,
    )


def _to_policy_response(p: ConsentPolicyVersion) -> ConsentPolicyVersionResponse:
    return ConsentPolicyVersionResponse(
        id=p.id, tenant_id=p.tenant_id, version=p.version,
        title=p.title, content=p.content, purposes=p.purposes,
        effective_from=p.effective_from, effective_to=p.effective_to,
        is_active=p.is_active, created_by=p.created_by,
        created_at=p.created_at,
    )


# ──────────────────────────────────────────────────────────────────────────────
# Consent Purpose Registry
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/purposes", response_model=List[ConsentPurposeResponse])
def list_consent_purposes(
    current: CurrentUser,
    active_only: bool = Query(True, description="Only return active purposes"),
):
    """List all consent purposes from registry."""
    manager = get_consent_manager()
    purposes = manager.get_purposes(active_only=active_only)
    return [_to_purpose_response(p) for p in purposes]


@router.post("/purposes", response_model=ConsentPurposeResponse, status_code=201)
def create_consent_purpose(
    current: CurrentUser,
    request: ConsentPurposeCreate,
):
    """Create a new consent purpose (admin only)."""
    _require_admin(current)
    manager = get_consent_manager()
    try:
        purpose = manager.create_purpose(
            code=request.code,
            name=request.name,
            description=request.description,
            legal_basis=request.legal_basis,
            is_required=request.is_required,
            display_order=request.display_order,
            created_by=current.username,
        )
    except psycopg2.errors.UniqueViolation:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Purpose code '{request.code}' already exists")
    return _to_purpose_response(purpose)


@router.patch("/purposes/{code}", response_model=ConsentPurposeResponse)
def update_consent_purpose(
    current: CurrentUser,
    code: str,
    request: ConsentPurposeUpdate,
):
    """Update a consent purpose (admin only)."""
    _require_admin(current)
    manager = get_consent_manager()
    purpose = manager.update_purpose(
        code=code.upper(),
        name=request.name,
        description=request.description,
        legal_basis=request.legal_basis,
        is_required=request.is_required,
        display_order=request.display_order,
        is_active=request.is_active,
    )
    if not purpose:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Purpose '{code}' not found")
    return _to_purpose_response(purpose)


# ──────────────────────────────────────────────────────────────────────────────
# Consent Requests
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/requests", response_model=List[ConsentRequestResponse])
def list_consent_requests(
    current: CurrentUser,
    applicant_ref: Optional[str] = Query(None, description="Filter by applicant"),
    purpose_code: Optional[str] = Query(None, description="Filter by purpose"),
    status: Optional[ConsentStatus] = Query(None, description="Filter by status"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List consent requests for current tenant."""
    manager = get_consent_manager()
    requests = manager.list_consent_requests(
        tenant_id=current.tenant_id,
        applicant_ref=applicant_ref,
        purpose_code=purpose_code,
        status=status,
        limit=limit,
        offset=offset,
    )
    return [_to_request_response(r) for r in requests]


@router.get("/requests/{applicant_ref}", response_model=ApplicantConsentSummaryResponse)
def get_applicant_consent_summary(
    current: CurrentUser,
    applicant_ref: str,
):
    """Get complete consent summary for an applicant."""
    manager = get_consent_manager()
    summary = manager.get_applicant_consent_summary(
        tenant_id=current.tenant_id,
        applicant_ref=applicant_ref,
    )
    return ApplicantConsentSummaryResponse(
        applicant_ref=summary.applicant_ref,
        tenant_id=summary.tenant_id,
        purposes=summary.purposes,
        has_required_consent=summary.has_required_consent,
        missing_required=summary.missing_required,
        policy_version=summary.policy_version,
        updated_at=summary.updated_at,
    )


@router.post("/requests", response_model=ConsentRequestResponse, status_code=201)
def grant_consent(
    current: CurrentUser,
    request: ConsentGrantRequest,
):
    """Grant consent for an applicant for a specific purpose."""
    manager = get_consent_manager()
    try:
        consent = manager.grant_consent(
            tenant_id=current.tenant_id,
            applicant_ref=request.applicant_ref,
            purpose_code=request.purpose_code.upper(),
            consent_version=request.consent_version,
            method=request.method,
            expires_at=request.expires_at,
            ip_address=request.ip_address,
            user_agent=request.user_agent,
            evidence_ref=request.evidence_ref,
            notes=request.notes,
            created_by=current.username,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    except psycopg2.errors.ForeignKeyViolation:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Invalid purpose code: {request.purpose_code}")
    return _to_request_response(consent)


@router.post("/requests/{applicant_ref}/withdraw", response_model=ConsentRequestResponse)
def withdraw_consent(
    current: CurrentUser,
    applicant_ref: str,
    request: ConsentWithdrawRequest,
):
    """Withdraw consent for an applicant for a specific purpose."""
    manager = get_consent_manager()
    try:
        consent = manager.withdraw_consent(
            tenant_id=current.tenant_id,
            applicant_ref=applicant_ref,
            purpose_code=request.purpose_code.upper(),
            withdrawn_by=current.username,
            reason=request.reason,
            ip_address=request.ip_address,
            user_agent=request.user_agent,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return _to_request_response(consent)


@router.post("/requests/{applicant_ref}/grant-required", response_model=List[ConsentRequestResponse])
def grant_required_consents(
    current: CurrentUser,
    applicant_ref: str,
    request: ConsentGrantRequiredRequest,
):
    """Grant all required consents for an applicant (onboarding)."""
    manager = get_consent_manager()
    consents = manager.grant_required_consents(
        tenant_id=current.tenant_id,
        applicant_ref=applicant_ref,
        consent_version=request.consent_version,
        method=request.method,
        created_by=current.username,
        ip_address=request.ip_address,
        user_agent=request.user_agent,
    )
    return [_to_request_response(c) for c in consents]


# ──────────────────────────────────────────────────────────────────────────────
# Consent Log (Audit Trail)
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/log", response_model=List[ConsentLogResponse])
def list_consent_log(
    current: CurrentUser,
    applicant_ref: Optional[str] = Query(None, description="Filter by applicant"),
    purpose_code: Optional[str] = Query(None, description="Filter by purpose"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """List consent audit log entries for current tenant."""
    manager = get_consent_manager()
    logs = manager.get_consent_log(
        tenant_id=current.tenant_id,
        applicant_ref=applicant_ref,
        purpose_code=purpose_code,
        limit=limit,
        offset=offset,
    )
    return [_to_log_response(l) for l in logs]


@router.get("/log/{consent_request_id}", response_model=List[ConsentLogResponse])
def get_consent_log_for_request(
    current: CurrentUser,
    consent_request_id: UUID,
):
    """Get audit log for a specific consent request."""
    manager = get_consent_manager()
    logs = manager.get_consent_log_for_request(consent_request_id)
    # Verify tenant access
    if logs and logs[0].tenant_id != current.tenant_id and current.role != "super_admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Access denied")
    return [_to_log_response(l) for l in logs]


# ──────────────────────────────────────────────────────────────────────────────
# Consent Policy Versions
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/policy-versions", response_model=List[ConsentPolicyVersionResponse])
def list_policy_versions(
    current: CurrentUser,
    active_only: bool = Query(False, description="Only return active version"),
):
    """List all consent policy versions for current tenant."""
    manager = get_consent_manager()
    versions = manager.get_policy_versions(
        tenant_id=current.tenant_id,
        active_only=active_only,
    )
    return [_to_policy_response(v) for v in versions]


@router.get("/policy-versions/active", response_model=ConsentPolicyVersionResponse)
def get_active_policy_version(
    current: CurrentUser,
):
    """Get the currently active consent policy version."""
    manager = get_consent_manager()
    version = manager.get_active_policy_version(current.tenant_id)
    if not version:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No active policy version found")
    return _to_policy_response(version)


@router.post("/policy-versions", response_model=ConsentPolicyVersionResponse, status_code=201)
def create_policy_version(
    current: CurrentUser,
    request: ConsentPolicyVersionCreate,
):
    """Create a new consent policy version (admin only)."""
    _require_admin(current)
    manager = get_consent_manager()
    try:
        version = manager.create_policy_version(
            tenant_id=current.tenant_id,
            version=request.version,
            title=request.title,
            content=request.content,
            purposes=request.purposes,
            effective_from=request.effective_from,
            effective_to=request.effective_to,
            created_by=current.username,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return _to_policy_response(version)


# ──────────────────────────────────────────────────────────────────────────────
# Compliance Integration
# ──────────────────────────────────────────────────────────────────────────────

@router.get("/compliance", response_model=ConsentComplianceResponse)
def get_consent_compliance(
    current: CurrentUser,
):
    """Get tenant consent compliance configuration."""
    manager = get_consent_manager()
    config = manager.check_consent_required(current.tenant_id)
    return ConsentComplianceResponse(**config)


@router.post("/compliance", response_model=ConsentComplianceResponse)
def set_consent_compliance(
    current: CurrentUser,
    consent_required: bool = Body(..., embed=True),
    consent_version: str = Body("1.0", embed=True),
):
    """Set tenant consent compliance configuration (admin only)."""
    _require_admin(current)
    manager = get_consent_manager()
    config = manager.set_consent_required(
        tenant_id=current.tenant_id,
        consent_required=consent_required,
        consent_version=consent_version,
    )
    return ConsentComplianceResponse(**config)


# ──────────────────────────────────────────────────────────────────────────────
# Import psycopg2 for exception handling
# ──────────────────────────────────────────────────────────────────────────────

import psycopg2
import psycopg2.errors