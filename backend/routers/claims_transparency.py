"""
backend/routers/claims_transparency.py
────────────────────────────────────────
Claims Underwriting Transparency API

Endpoints for evidence-led claim decisions and underwriting traceability.
Per RiskUW Claims Underwriting Transparency Design doc.

Routes:
  GET  /claims/{claim_id}/trace              — Full underwriting trace for claim
  GET  /claims/{claim_id}/snapshot           — Underwriting snapshot at policy issue
  GET  /claims/{claim_id}/declarations       — Policy declarations (Q&A)
  GET  /claims/{claim_id}/rule-results       — Rule evaluation results
  GET  /claims/{claim_id}/documents          — Claim documents
  GET  /claims/{claim_id}/evidence           — Extracted claim evidence
  GET  /claims/{claim_id}/comparisons        — Declaration vs evidence comparisons
  POST /claims/{claim_id}/comparisons        — Create/run comparison
  GET  /claims/{claim_id}/review-cases       — Discrepancy review cases
  POST /claims/{claim_id}/review-cases       — Create review case
  PATCH /claims/{claim_id}/review-cases/{case_id} — Update review case
  PATCH /claims/{claim_id}/comparisons/{comp_id} — Update comparison review
  GET  /claims/{claim_id}/audit              — Audit trail
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from typing import Optional
from uuid import UUID
from datetime import date, datetime

from deps import CurrentUser
from services.claims_transparency import (
    # Inputs
    UnderwritingSnapshotInput,
    PolicyDeclarationInput,
    RuleResultInput,
    ClaimDocumentInput,
    ClaimEvidenceInput,
    EvidenceComparisonInput,
    ClaimReviewCaseInput,
    # Service functions
    create_underwriting_snapshot,
    store_policy_declarations,
    store_rule_results,
    create_claim_document,
    create_claim_evidence,
    create_evidence_comparison,
    create_claim_review_case,
    link_comparison_to_review_case,
    log_audit_event,
    get_underwriting_snapshot,
    get_policy_declarations,
    get_rule_results,
    get_claim_documents,
    get_claim_evidence,
    get_evidence_comparisons,
    get_claim_review_cases,
    get_audit_events,
    get_policy_id_for_claim,
    get_claim_by_policy_number as svc_get_claim_by_policy_number,
    update_review_case_status,
    update_comparison_review,
)

router = APIRouter(prefix="/claims", tags=["claims-transparency"])


# ── Pydantic Models ─────────────────────────────────────────────────────────

class SnapshotResponse(BaseModel):
    id: str
    tenant_id: str
    policy_id: str
    application_id: str
    uw_case_id: Optional[str]
    uw_decision_id: Optional[str]
    product_code: str
    product_version: Optional[str]
    rule_bundle_id: Optional[str]
    rule_bundle_version: Optional[str]
    outcome: str
    risk_class: Optional[str]
    premium_loading_pct: Optional[float]
    exclusions: list
    conditions: list
    input_hash: str
    issue_date: date
    created_at: datetime
    created_by: str
    is_immutable: bool
    corrected_at: Optional[datetime]
    corrected_by: Optional[str]
    correction_reason: Optional[str]


class DeclarationResponse(BaseModel):
    id: str
    snapshot_id: str
    question_id: str
    question_text: str
    question_version: str
    question_category: Optional[str]
    response_value: dict
    response_display: Optional[str]
    captured_at: datetime
    capture_channel: Optional[str]
    confirmation_ref: Optional[str]
    source_document_id: Optional[str]
    source_page_ref: Optional[str]
    source_excerpt: Optional[str]


class RuleResultResponse(BaseModel):
    id: str
    snapshot_id: str
    rule_id: str
    rule_version: str
    rule_bundle_id: Optional[str]
    rule_category: Optional[str]
    inputs_json: dict
    result_json: dict
    rationale: Optional[str]
    evaluated_at: datetime
    evaluated_by: Optional[str]
    is_override: bool
    override_reason: Optional[str]
    override_by: Optional[str]
    override_at: Optional[datetime]


class ClaimDocumentResponse(BaseModel):
    id: str
    claim_id: str
    policy_id: str
    document_type: str
    document_subtype: Optional[str]
    original_filename: Optional[str]
    mime_type: Optional[str]
    file_size_bytes: Optional[int]
    storage_bucket: str
    storage_key: str
    storage_region: Optional[str]
    received_at: datetime
    received_from: Optional[str]
    uploaded_by: str
    processing_status: str
    processing_error: Optional[str]
    processed_at: Optional[datetime]
    sensitivity_level: str
    allowed_roles: list[str]


class ClaimEvidenceResponse(BaseModel):
    id: str
    claim_id: str
    document_id: str
    fact_type: str
    fact_subtype: Optional[str]
    fact_value: dict
    fact_display: Optional[str]
    page_number: Optional[int]
    section_reference: Optional[str]
    excerpt_text: Optional[str]
    extraction_method: str
    extraction_model: Optional[str]
    confidence_score: Optional[float]
    is_verified: bool
    verified_by: Optional[str]
    verified_at: Optional[datetime]
    document_date: Optional[date]
    date_confidence: Optional[str]
    sensitivity_level: str


class EvidenceComparisonResponse(BaseModel):
    id: str
    claim_id: str
    snapshot_id: str
    declaration_id: str
    evidence_id: str
    comparison_result: str
    confidence_score: Optional[float]
    timing_category: Optional[str]
    timing_rationale: Optional[str]
    evidence_reliability: Optional[str]
    question_relevance: Optional[bool]
    underwriting_impact: Optional[str]
    impact_details: Optional[dict]
    reviewer_status: Optional[str]
    reviewer_rationale: Optional[str]
    reviewed_by: Optional[str]
    reviewed_at: Optional[datetime]


class CreateComparisonRequest(BaseModel):
    snapshot_id: str
    declaration_id: str
    evidence_id: str
    comparison_result: str = Field(pattern="^(MATCH|NEEDS_REVIEW|CONFIRMED_DISCREPANCY|NOT_MATERIAL)$")
    confidence_score: Optional[float] = Field(default=None, ge=0, le=1)
    timing_category: Optional[str] = Field(default=None, pattern="^(BEFORE_APPLICATION|AT_APPLICATION|AFTER_ISSUE|UNKNOWN_TIMING)$")
    timing_rationale: Optional[str] = None
    evidence_reliability: Optional[str] = Field(default=None, pattern="^(HIGH|MEDIUM|LOW|UNVERIFIED)$")
    question_relevance: Optional[bool] = None
    underwriting_impact: Optional[str] = Field(default=None, pattern="^(WOULD_CHANGE_TERMS|NO_CHANGE|UNKNOWN)$")
    impact_details: Optional[dict] = None


class ClaimReviewCaseResponse(BaseModel):
    id: str
    claim_id: str
    policy_id: str
    case_number: str
    title: str
    description: Optional[str]
    status: str
    priority: str
    assigned_to: Optional[str]
    assigned_at: Optional[datetime]
    specialist_reviewers: list[str]
    materiality_factors: dict
    materiality_conclusion: Optional[str]
    materiality_rationale: Optional[str]
    assessed_by: Optional[str]
    assessed_at: Optional[datetime]
    recommendation: Optional[str]
    recommendation_rationale: Optional[str]
    recommended_by: Optional[str]
    recommended_at: Optional[datetime]
    approval_required: bool
    approval_threshold: Optional[str]
    approved_by: Optional[str]
    approved_at: Optional[datetime]
    approval_rationale: Optional[str]
    approval_decision: Optional[str]
    final_outcome: Optional[str]
    outcome_rationale: Optional[str]
    outcome_by: Optional[str]
    outcome_at: Optional[datetime]
    contestability_months: Optional[int]
    is_within_contestability: Optional[bool]
    created_at: datetime
    updated_at: datetime
    closed_at: Optional[datetime]


class CreateReviewCaseRequest(BaseModel):
    case_number: str
    title: str
    description: Optional[str] = None
    assigned_to: Optional[str] = None
    specialist_reviewers: Optional[list[str]] = None
    priority: str = Field(default="NORMAL", pattern="^(LOW|NORMAL|HIGH|URGENT)$")
    approval_required: bool = True
    approval_threshold: Optional[str] = None
    contestability_months: Optional[int] = None
    is_within_contestability: Optional[bool] = None


class UpdateReviewCaseRequest(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(OPEN|IN_REVIEW|PENDING_APPROVAL|APPROVED|RETURNED|CLOSED)$")
    materiality_factors: Optional[dict] = None
    materiality_conclusion: Optional[str] = Field(default=None, pattern="^(MATERIAL|NOT_MATERIAL|INCONCLUSIVE)$")
    materiality_rationale: Optional[str] = None
    recommendation: Optional[str] = Field(default=None, pattern="^(PAY|INVESTIGATE_FURTHER|APPLY_REMEDY|DECLINE)$")
    recommendation_rationale: Optional[str] = None
    approval_decision: Optional[str] = Field(default=None, pattern="^(APPROVED_RECOMMENDATION|RETURNED|INVESTIGATE_MORE)$")
    approval_rationale: Optional[str] = None
    final_outcome: Optional[str] = Field(default=None, pattern="^(PAID|DENIED|WITHDRAWN|SETTLED)$")
    outcome_rationale: Optional[str] = None


class UpdateComparisonReviewRequest(BaseModel):
    reviewer_status: str = Field(pattern="^(PENDING|CONFIRMED|DISMISSED|ESCALATED)$")
    reviewer_rationale: Optional[str] = None
    evidence_reliability: Optional[str] = Field(default=None, pattern="^(HIGH|MEDIUM|LOW|UNVERIFIED)$")
    question_relevance: Optional[bool] = None
    underwriting_impact: Optional[str] = Field(default=None, pattern="^(WOULD_CHANGE_TERMS|NO_CHANGE|UNKNOWN)$")
    impact_details: Optional[dict] = None


class AuditEventResponse(BaseModel):
    id: int
    claim_id: str
    actor_id: str
    actor_role: Optional[str]
    actor_ip: Optional[str]
    action: str
    object_type: str
    object_id: str
    before_hash: Optional[str]
    after_hash: Optional[str]
    change_summary: Optional[str]
    reason: Optional[str]
    correlation_id: Optional[str]
    occurred_at: datetime


class FullTraceResponse(BaseModel):
    snapshot: Optional[SnapshotResponse]
    declarations: list[DeclarationResponse]
    rule_results: list[RuleResultResponse]
    documents: list[ClaimDocumentResponse]
    evidence: list[ClaimEvidenceResponse]
    comparisons: list[EvidenceComparisonResponse]
    review_cases: list[ClaimReviewCaseResponse]


# ── Endpoints ───────────────────────────────────────────────────────────────

@router.get("/{claim_id}/trace", response_model=FullTraceResponse)
def get_full_trace(
    claim_id: UUID,
    current: CurrentUser,
):
    """
    Get complete underwriting trace for a claim.
    Returns snapshot, declarations, rule results, documents, evidence, comparisons, review cases.
    """
    claim_id_str = str(claim_id)
    # Resolve claim_id -> policy_id
    policy_id = get_policy_id_for_claim(current.tenant_id, claim_id_str)
    if not policy_id:
        # No documents found for this claim, return empty trace
        documents = get_claim_documents(current.tenant_id, claim_id_str)
        evidence = get_claim_evidence(current.tenant_id, claim_id_str)
        comparisons = get_evidence_comparisons(current.tenant_id, claim_id_str)
        review_cases = get_claim_review_cases(current.tenant_id, claim_id_str)
        return FullTraceResponse(
            snapshot=None,
            declarations=[],
            rule_results=[],
            documents=[ClaimDocumentResponse(**d) for d in documents],
            evidence=[ClaimEvidenceResponse(**e) for e in evidence],
            comparisons=[EvidenceComparisonResponse(**c) for c in comparisons],
            review_cases=[ClaimReviewCaseResponse(**rc) for rc in review_cases],
        )

    snap = get_underwriting_snapshot(current.tenant_id, policy_id)

    declarations = []
    rule_results_list = []
    if snap:
        declarations = get_policy_declarations(snap["id"])
        rule_results_list = get_rule_results(snap["id"])

    documents = get_claim_documents(current.tenant_id, claim_id_str)
    evidence = get_claim_evidence(current.tenant_id, claim_id_str)
    comparisons = get_evidence_comparisons(current.tenant_id, claim_id_str)
    review_cases = get_claim_review_cases(current.tenant_id, claim_id_str)

    return FullTraceResponse(
        snapshot=SnapshotResponse(**snap) if snap else None,
        declarations=[DeclarationResponse(**d) for d in declarations],
        rule_results=[RuleResultResponse(**r) for r in rule_results_list],
        documents=[ClaimDocumentResponse(**d) for d in documents],
        evidence=[ClaimEvidenceResponse(**e) for e in evidence],
        comparisons=[EvidenceComparisonResponse(**c) for c in comparisons],
        review_cases=[ClaimReviewCaseResponse(**rc) for rc in review_cases],
    )


@router.get("/{claim_id}/snapshot", response_model=SnapshotResponse)
def get_snapshot(
    claim_id: UUID,
    current: CurrentUser,
):
    """Get underwriting snapshot at policy issue."""
    claim_id_str = str(claim_id)
    policy_id = get_policy_id_for_claim(current.tenant_id, claim_id_str)
    if not policy_id:
        raise HTTPException(status_code=404, detail="No policy found for this claim")
    snap = get_underwriting_snapshot(current.tenant_id, policy_id)
    if not snap:
        raise HTTPException(status_code=404, detail="Underwriting snapshot not found for this policy")
    return SnapshotResponse(**snap)


@router.get("/{claim_id}/declarations", response_model=list[DeclarationResponse])
def get_declarations(
    claim_id: UUID,
    current: CurrentUser,
):
    """Get policy declarations (applicant Q&A) for the claim's policy."""
    claim_id_str = str(claim_id)
    policy_id = get_policy_id_for_claim(current.tenant_id, claim_id_str)
    if not policy_id:
        return []
    snap = get_underwriting_snapshot(current.tenant_id, policy_id)
    if not snap:
        return []
    declarations = get_policy_declarations(snap["id"])
    return [DeclarationResponse(**d) for d in declarations]


@router.get("/{claim_id}/rule-results", response_model=list[RuleResultResponse])
def get_rule_results_endpoint(
    claim_id: UUID,
    current: CurrentUser,
):
    """Get rule evaluation results for the claim's policy."""
    claim_id_str = str(claim_id)
    policy_id = get_policy_id_for_claim(current.tenant_id, claim_id_str)
    if not policy_id:
        return []
    snap = get_underwriting_snapshot(current.tenant_id, policy_id)
    if not snap:
        return []
    results = get_rule_results(snap["id"])
    return [RuleResultResponse(**r) for r in results]


@router.get("/{claim_id}/documents", response_model=list[ClaimDocumentResponse])
def get_documents(
    claim_id: UUID,
    current: CurrentUser,
):
    """Get all documents submitted for this claim."""
    claim_id_str = str(claim_id)
    docs = get_claim_documents(current.tenant_id, claim_id_str)
    return [ClaimDocumentResponse(**d) for d in docs]


@router.get("/{claim_id}/evidence", response_model=list[ClaimEvidenceResponse])
def get_evidence(
    claim_id: UUID,
    current: CurrentUser,
):
    """Get all extracted evidence for this claim."""
    claim_id_str = str(claim_id)
    ev = get_claim_evidence(current.tenant_id, claim_id_str)
    return [ClaimEvidenceResponse(**e) for e in ev]


@router.get("/{claim_id}/comparisons", response_model=list[EvidenceComparisonResponse])
def get_comparisons(
    claim_id: UUID,
    current: CurrentUser,
):
    """Get all declaration vs evidence comparisons for this claim."""
    claim_id_str = str(claim_id)
    comps = get_evidence_comparisons(current.tenant_id, claim_id_str)
    return [EvidenceComparisonResponse(**c) for c in comps]


@router.post("/{claim_id}/comparisons", response_model=EvidenceComparisonResponse, status_code=status.HTTP_201_CREATED)
def create_comparison(
    claim_id: UUID,
    req: CreateComparisonRequest,
    current: CurrentUser,
):
    """Create or update a declaration vs evidence comparison."""
    claim_id_str = str(claim_id)
    comp_id = create_evidence_comparison(EvidenceComparisonInput(
        tenant_id=current.tenant_id,
        claim_id=claim_id_str,
        snapshot_id=req.snapshot_id,
        declaration_id=req.declaration_id,
        evidence_id=req.evidence_id,
        comparison_result=req.comparison_result,
        confidence_score=req.confidence_score,
        timing_category=req.timing_category,
        timing_rationale=req.timing_rationale,
        evidence_reliability=req.evidence_reliability,
        question_relevance=req.question_relevance,
        underwriting_impact=req.underwriting_impact,
        impact_details=req.impact_details,
    ))

    # Log audit event
    log_audit_event(
        tenant_id=current.tenant_id,
        claim_id=claim_id_str,
        actor_id=current.username,
        actor_role=current.role,
        action="COMPARE",
        object_type="COMPARISON",
        object_id=comp_id,
        change_summary=f"Created comparison: {req.comparison_result}",
        reason="Automated or manual comparison creation",
    )

    comp = get_evidence_comparisons(current.tenant_id, claim_id_str)
    for c in comp:
        if c["id"] == comp_id:
            return EvidenceComparisonResponse(**c)
    raise HTTPException(500, "Comparison created but not found")


@router.get("/{claim_id}/review-cases", response_model=list[ClaimReviewCaseResponse])
def get_review_cases(
    claim_id: UUID,
    current: CurrentUser,
):
    """Get all discrepancy review cases for this claim."""
    claim_id_str = str(claim_id)
    cases = get_claim_review_cases(current.tenant_id, claim_id_str)
    return [ClaimReviewCaseResponse(**c) for c in cases]


@router.post("/{claim_id}/review-cases", response_model=ClaimReviewCaseResponse, status_code=status.HTTP_201_CREATED)
def create_review_case(
    claim_id: UUID,
    req: CreateReviewCaseRequest,
    current: CurrentUser,
):
    """Create a new discrepancy review case."""
    claim_id_str = str(claim_id)
    case_id = create_claim_review_case(ClaimReviewCaseInput(
        tenant_id=current.tenant_id,
        claim_id=claim_id_str,
        policy_id=claim_id_str,  # placeholder
        case_number=req.case_number,
        title=req.title,
        description=req.description,
        assigned_to=req.assigned_to,
        specialist_reviewers=req.specialist_reviewers,
        priority=req.priority,
        approval_required=req.approval_required,
        approval_threshold=req.approval_threshold,
        contestability_months=req.contestability_months,
        is_within_contestability=req.is_within_contestability,
        created_by=current.username,
    ))

    # Log audit event
    log_audit_event(
        tenant_id=current.tenant_id,
        claim_id=claim_id_str,
        actor_id=current.username,
        actor_role=current.role,
        action="CREATE",
        object_type="REVIEW_CASE",
        object_id=case_id,
        change_summary=f"Created review case: {req.case_number}",
        reason="Discrepancy review initiated",
    )

    cases = get_claim_review_cases(current.tenant_id, claim_id_str)
    for c in cases:
        if c["id"] == case_id:
            return ClaimReviewCaseResponse(**c)
    raise HTTPException(500, "Review case created but not found")


@router.patch("/{claim_id}/review-cases/{case_id}", response_model=ClaimReviewCaseResponse)
def update_review_case(
    claim_id: UUID,
    case_id: str,
    req: UpdateReviewCaseRequest,
    current: CurrentUser,
):
    """Update review case with review progress, materiality assessment, or decision."""
    claim_id_str = str(claim_id)
    ok = update_review_case_status(
        case_id=case_id,
        status=req.status or "IN_REVIEW",
        actor_id=current.username,
        rationale=req.materiality_rationale,
        materiality_factors=req.materiality_factors,
        materiality_conclusion=req.materiality_conclusion,
        materiality_rationale=req.materiality_rationale,
        recommendation=req.recommendation,
        recommendation_rationale=req.recommendation_rationale,
        approval_decision=req.approval_decision,
        approval_rationale=req.approval_rationale,
        final_outcome=req.final_outcome,
        outcome_rationale=req.outcome_rationale,
    )
    if not ok:
        raise HTTPException(404, "Review case not found")

    # Log audit event
    action = "DECIDE" if req.final_outcome else "APPROVE" if req.approval_decision else "UPDATE"
    log_audit_event(
        tenant_id=current.tenant_id,
        claim_id=claim_id_str,
        actor_id=current.username,
        actor_role=current.role,
        action=action,
        object_type="REVIEW_CASE",
        object_id=case_id,
        change_summary=f"Review case updated: status={req.status}, outcome={req.final_outcome}",
        reason=req.outcome_rationale or req.approval_rationale or req.materiality_rationale,
    )

    cases = get_claim_review_cases(current.tenant_id, claim_id_str)
    for c in cases:
        if c["id"] == case_id:
            return ClaimReviewCaseResponse(**c)
    raise HTTPException(500, "Review case updated but not found")


@router.patch("/{claim_id}/comparisons/{comp_id}", response_model=EvidenceComparisonResponse)
def update_comparison_review_endpoint(
    claim_id: UUID,
    comp_id: str,
    req: UpdateComparisonReviewRequest,
    current: CurrentUser,
):
    """Update comparison with reviewer conclusion (materiality assessment)."""
    claim_id_str = str(claim_id)
    ok = update_comparison_review(
        comparison_id=comp_id,
        reviewer_status=req.reviewer_status,
        reviewer_rationale=req.reviewer_rationale,
        reviewed_by=current.username,
        evidence_reliability=req.evidence_reliability,
        question_relevance=req.question_relevance,
        underwriting_impact=req.underwriting_impact,
        impact_details=req.impact_details,
    )
    if not ok:
        raise HTTPException(404, "Comparison not found")

    # Log audit event
    log_audit_event(
        tenant_id=current.tenant_id,
        claim_id=claim_id_str,
        actor_id=current.username,
        actor_role=current.role,
        action="OVERRIDE" if req.reviewer_status in ("CONFIRMED", "DISMISSED") else "UPDATE",
        object_type="COMPARISON",
        object_id=comp_id,
        change_summary=f"Comparison review: {req.reviewer_status}",
        reason=req.reviewer_rationale,
    )

    comps = get_evidence_comparisons(current.tenant_id, claim_id_str)
    for c in comps:
        if c["id"] == comp_id:
            return EvidenceComparisonResponse(**c)
    raise HTTPException(500, "Comparison updated but not found")


@router.get("/{claim_id}/audit", response_model=list[AuditEventResponse])
def get_audit_trail(
    claim_id: UUID,
    current: CurrentUser,
    limit: int = Query(default=100, le=500),
):
    """Get immutable audit trail for this claim."""
    claim_id_str = str(claim_id)
    events = get_audit_events(current.tenant_id, claim_id_str, limit)
    return [AuditEventResponse(**e) for e in events]


class PolicyNumberLookupResponse(BaseModel):
    policy_id: str
    policy_number: str
    claim_id: str | None
    documents: list[dict] = []


@router.get("/by-policy/{policy_number}", response_model=PolicyNumberLookupResponse)
def get_claim_by_policy_number_endpoint(
    policy_number: str,
    current: CurrentUser,
):
    """
    Look up claim by policy number.
    Returns the claim_id associated with the policy (if any) for use in Claims Workspace.
    """
    result = svc_get_claim_by_policy_number(current.tenant_id, policy_number)
    if not result:
        raise HTTPException(status_code=404, detail="Policy not found")
    return PolicyNumberLookupResponse(
        policy_id=result["policy_id"],
        policy_number=policy_number,
        claim_id=result.get("claim_id"),
        documents=result.get("documents", []),
    )