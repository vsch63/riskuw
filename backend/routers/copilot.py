"""
RiskUW AI Copilot API Router

Provides REST endpoints for:
- Case Summary generation
- Explain This Decision
- Guideline Q&A
- Feedback submission
- Override analytics
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from starlette import status

from backend.deps import CurrentUser, get_current_user
from backend.services.copilot_config import CopilotConfig, get_copilot_config
from backend.services.copilot_service import CopilotService, get_copilot_service
from backend.services.feature_flags import FeatureFlagService, FlagContext
from backend.database import get_db
from backend.services.error_handler import (
    raise_tenant_mismatch,
    raise_copilot_feature_disabled,
    raise_not_found_error,
)


router = APIRouter(prefix="/copilot", tags=["copilot"])


# ─── Request/Response Models ────────────────────────────────────────────────

class SummaryRequest(BaseModel):
    """Request to generate case summary."""
    case_id: UUID


class SummaryResponse(BaseModel):
    """Response with run_id for polling."""
    run_id: UUID
    status: str = "pending"


class ExplainRequest(BaseModel):
    """Request to explain a decision."""
    case_id: UUID


class ExplainResponse(BaseModel):
    """Response with run_id for polling."""
    run_id: UUID
    status: str = "pending"


class GuidelineAskRequest(BaseModel):
    """Request to ask a guideline question."""
    question: str = Field(..., min_length=1, max_length=2000)
    case_id: UUID | None = None
    product_code: str | None = None
    reinsurer_code: str | None = None


class GuidelinePassage(BaseModel):
    """A retrieved guideline passage."""
    doc_id: UUID
    version: str
    page: int | None = None
    section_heading: str | None = None
    content: str
    similarity_score: float


class GuidelineAskResponse(BaseModel):
    """Response for guideline Q&A."""
    answer: str
    passages: list[GuidelinePassage]
    found: bool


class RunStatusResponse(BaseModel):
    """Status of a copilot run."""
    run_id: UUID
    status: str
    output: dict | None = None
    sources: list[dict] | None = None
    model_id: str | None = None
    prompt_version: str | None = None
    error: str | None = None


class FeedbackRequest(BaseModel):
    """Feedback submission."""
    run_id: UUID
    action: str = Field(..., pattern="^(accepted|edited|dismissed|escalated)$")
    edited_text: str | None = None
    reason: str | None = None


class FeedbackResponse(BaseModel):
    """Feedback submission response."""
    feedback_id: UUID
    status: str = "recorded"


class OverrideAnalyticsResponse(BaseModel):
    """Override analytics response."""
    period_start: str
    period_end: str
    total_decisions: int
    override_rate: float
    by_rule: list[dict]
    by_product: list[dict]
    by_underwriter: list[dict]
    turnaround_p50: float
    turnaround_p95: float


# ─── Dependency: Check Copilot Enabled ──────────────────────────────────────

async def check_copilot_enabled(
    current_user: CurrentUser,
    copilot_config: CopilotConfig = Depends(get_copilot_config),
) -> None:
    """Dependency to verify Copilot is enabled for the tenant."""
    tenant_id = UUID(current_user.tenant_id) if current_user.tenant_id else None
    if not tenant_id:
        raise_tenant_mismatch("Tenant context required")

    enabled = await copilot_config.is_enabled(tenant_id)
    if not enabled:
        raise_copilot_feature_disabled("Copilot not enabled for this tenant. Contact your administrator.")


# ─── Endpoints ──────────────────────────────────────────────────────────────

@router.post(
    "/cases/{case_id}/summary",
    response_model=SummaryResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(check_copilot_enabled)],
)
async def generate_summary(
    case_id: UUID,
    current_user: CurrentUser,
    copilot_service: CopilotService = Depends(get_copilot_service),
) -> SummaryResponse:
    """
    Generate a case summary for the underwriter.

    Returns 202 Accepted with a run_id for polling the result.
    Poll GET /copilot/runs/{run_id} until status is 'completed' or 'failed'.
    """
    tenant_id = UUID(current_user.tenant_id)
    run_id = await copilot_service.generate_summary(
        case_id=case_id,
        tenant_id=tenant_id,
        user=current_user.username,
    )
    return SummaryResponse(run_id=run_id, status="pending")


@router.get(
    "/runs/{run_id}",
    response_model=RunStatusResponse,
    dependencies=[Depends(check_copilot_enabled)],
)
async def get_run_status(
    run_id: UUID,
    current_user: CurrentUser,
    copilot_service: CopilotService = Depends(get_copilot_service),
) -> RunStatusResponse:
    """Get the status and result of a copilot run."""
    tenant_id = UUID(current_user.tenant_id)
    run = await copilot_service.get_run(run_id, tenant_id)

    if not run:
        raise_not_found_error("COPILOT_CASE_NOT_FOUND", "Run not found")

    return RunStatusResponse(
        run_id=run["id"],
        status=run["status"],
        output=run.get("output_json"),
        sources=run.get("sources"),
        model_id=run.get("model_id"),
        prompt_version=run.get("prompt_version"),
        error=run.get("error"),
    )


@router.post(
    "/cases/{case_id}/explain",
    response_model=ExplainResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(check_copilot_enabled)],
)
async def explain_decision(
    case_id: UUID,
    current_user: CurrentUser,
    copilot_service: CopilotService = Depends(get_copilot_service),
) -> ExplainResponse:
    """
    Explain why a case was referred/declined.

    Returns 202 Accepted with a run_id for polling the result.
    Poll GET /copilot/runs/{run_id} until status is 'completed' or 'failed'.
    """
    tenant_id = UUID(current_user.tenant_id)
    run_id = await copilot_service.explain_decision(
        case_id=case_id,
        tenant_id=tenant_id,
        user=current_user.username,
    )
    return ExplainResponse(run_id=run_id, status="pending")


@router.post(
    "/guidelines/ask",
    response_model=GuidelineAskResponse,
    dependencies=[Depends(check_copilot_enabled)],
)
async def ask_guidelines(
    request: GuidelineAskRequest,
    current_user: CurrentUser,
    copilot_service: CopilotService = Depends(get_copilot_service),
) -> GuidelineAskResponse:
    """
    Ask a question about underwriting guidelines.

    Searches approved guidelines matching the case context (product, reinsurer, effective dates)
    and returns an answer with cited passages.
    """
    tenant_id = UUID(current_user.tenant_id)
    result = await copilot_service.ask_guidelines(
        question=request.question,
        case_id=request.case_id,
        product_code=request.product_code,
        reinsurer_code=request.reinsurer_code,
        tenant_id=tenant_id,
        user=current_user.username,
    )

    return GuidelineAskResponse(
        answer=result["answer"],
        passages=[
            GuidelinePassage(
                doc_id=UUID(p["doc_id"]),
                version=p["version"],
                page=p.get("page"),
                section_heading=p.get("section_heading"),
                content=p["content"],
                similarity_score=p["similarity_score"],
            )
            for p in result["passages"]
        ],
        found=result["found"],
    )


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(check_copilot_enabled)],
)
async def submit_feedback(
    request: FeedbackRequest,
    current_user: CurrentUser,
    copilot_service: CopilotService = Depends(get_copilot_service),
) -> FeedbackResponse:
    """
    Submit feedback on a copilot run.

    Actions: accepted | edited | dismissed | escalated
    Feedback is recorded for analytics only — never triggers ML training.
    """
    tenant_id = UUID(current_user.tenant_id)
    feedback_id = await copilot_service.submit_feedback(
        run_id=request.run_id,
        action=request.action,
        edited_text=request.edited_text,
        reason=request.reason,
        tenant_id=tenant_id,
        user=current_user.username,
    )
    return FeedbackResponse(feedback_id=feedback_id, status="recorded")


@router.get(
    "/analytics/overrides",
    response_model=OverrideAnalyticsResponse,
    dependencies=[Depends(check_copilot_enabled)],
)
async def get_override_analytics(
    current_user: CurrentUser,
    copilot_service: CopilotService = Depends(get_copilot_service),
) -> OverrideAnalyticsResponse:
    """
    Get override analytics for the tenant.

    Aggregated from uw_decision — no LLM involved (Phase 1C).
    """
    import sys
    tenant_id = UUID(current_user.tenant_id)
    analytics = await copilot_service.get_override_analytics(tenant_id)
    print(f"DEBUG Analytics data: {analytics}", file=sys.stderr)
    for k, v in analytics.items():
        print(f"DEBUG   {k}: {v} ({type(v).__name__})", file=sys.stderr)
    return OverrideAnalyticsResponse(**analytics)