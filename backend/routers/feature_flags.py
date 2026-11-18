"""
RiskUW Feature Flags API Router

Provides REST API for feature flag management (admin only).
"""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.database import get_db
from backend.deps import AdminOnly, CurrentUser, get_current_user
from backend.services.feature_flags import FeatureFlagService, FlagContext

router = APIRouter(prefix="/api/v1/feature-flags", tags=["feature-flags"])


class FeatureFlagCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=100, pattern="^[a-z0-9-]+$")
    name: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    enabled: bool = False
    rollout_percentage: int = Field(default=0, ge=0, le=100)
    targeting_rules: dict[str, Any] = Field(default_factory=dict)


class FeatureFlagUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    enabled: bool | None = None
    rollout_percentage: int | None = Field(default=None, ge=0, le=100)
    targeting_rules: dict[str, Any] | None = None


class FeatureFlagResponse(BaseModel):
    id: str
    key: str
    name: str
    description: str
    enabled: bool
    rollout_percentage: int
    targeting_rules: dict[str, Any]
    created_at: str | None = None
    updated_at: str | None = None


class FeatureFlagEvaluate(BaseModel):
    flag_key: str
    user_id: str | None = None
    user_email: str | None = None
    user_role: str | None = None
    tenant_id: str | None = None
    custom_attributes: dict[str, Any] = Field(default_factory=dict)


class FeatureFlagEvaluateResponse(BaseModel):
    flag_key: str
    enabled: bool
    variant: str


@router.get("", response_model=list[FeatureFlagResponse])
async def list_feature_flags(
    current_user: AdminOnly,
    db: AsyncSession = Depends(get_db),
):
    """List all feature flags (super admin only)."""
    service = FeatureFlagService(db)
    flags = await service.get_all_flags()
    return flags


@router.post("", response_model=FeatureFlagResponse, status_code=status.HTTP_201_CREATED)
async def create_feature_flag(
    flag_data: FeatureFlagCreate,
    current_user: AdminOnly,
    db: AsyncSession = Depends(get_db),
):
    """Create a new feature flag (super admin only)."""
    service = FeatureFlagService(db)

    # Check if key already exists
    existing = await service.get_flag(flag_data.key)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Feature flag with key '{flag_data.key}' already exists"
        )

    flag = await service.create_flag(
        key=flag_data.key,
        name=flag_data.name,
        description=flag_data.description,
        enabled=flag_data.enabled,
        rollout_percentage=flag_data.rollout_percentage,
        targeting_rules=flag_data.targeting_rules,
        created_by=current_user.id,
    )
    return flag


@router.get("/{flag_key}", response_model=FeatureFlagResponse)
async def get_feature_flag(
    flag_key: str,
    current_user: AdminOnly,
    db: AsyncSession = Depends(get_db),
):
    """Get a feature flag by key (super admin only)."""
    service = FeatureFlagService(db)
    flag = await service.get_flag(flag_key)

    if not flag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Feature flag '{flag_key}' not found"
        )

    return flag


@router.patch("/{flag_key}", response_model=FeatureFlagResponse)
async def update_feature_flag(
    flag_key: str,
    updates: FeatureFlagUpdate,
    current_user: AdminOnly,
    db: AsyncSession = Depends(get_db),
):
    """Update a feature flag (super admin only)."""
    service = FeatureFlagService(db)

    # Convert to dict, excluding None values
    update_data = {k: v for k, v in updates.model_dump().items() if v is not None}

    flag = await service.update_flag(flag_key, update_data)

    if not flag:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Feature flag '{flag_key}' not found"
        )

    return flag


@router.delete("/{flag_key}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_feature_flag(
    flag_key: str,
    current_user: AdminOnly,
    db: AsyncSession = Depends(get_db),
):
    """Delete a feature flag (super admin only)."""
    service = FeatureFlagService(db)
    deleted = await service.delete_flag(flag_key)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Feature flag '{flag_key}' not found"
        )


@router.post("/evaluate", response_model=FeatureFlagEvaluateResponse)
async def evaluate_feature_flag(
    evaluation: FeatureFlagEvaluate,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Evaluate a feature flag for the current user context."""
    service = FeatureFlagService(db)

    context = FlagContext(
        user_id=UUID(evaluation.user_id) if evaluation.user_id else current_user.id,
        user_email=evaluation.user_email or current_user.email,
        user_role=evaluation.user_role or current_user.role,
        tenant_id=UUID(evaluation.tenant_id) if evaluation.tenant_id else current_user.tenant_id,
        custom_attributes=evaluation.custom_attributes,
    )

    enabled = await service.is_enabled(evaluation.flag_key, context)
    variant = await service.get_variant(evaluation.flag_key, context)

    return FeatureFlagEvaluateResponse(
        flag_key=evaluation.flag_key,
        enabled=enabled,
        variant=variant,
    )


@router.get("/evaluate/{flag_key}", response_model=FeatureFlagEvaluateResponse)
async def evaluate_feature_flag_get(
    flag_key: str,
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Evaluate a feature flag for the current user (GET convenience endpoint)."""
    service = FeatureFlagService(db)

    context = FlagContext(
        user_id=current_user.id,
        user_email=current_user.email,
        user_role=current_user.role,
        tenant_id=current_user.tenant_id,
    )

    enabled = await service.is_enabled(flag_key, context)
    variant = await service.get_variant(flag_key, context)

    return FeatureFlagEvaluateResponse(
        flag_key=flag_key,
        enabled=enabled,
        variant=variant,
    )


@router.post("/bulk-evaluate", response_model=list[FeatureFlagEvaluateResponse])
async def bulk_evaluate_feature_flags(
    flag_keys: list[str],
    current_user: CurrentUser,
    db: AsyncSession = Depends(get_db),
):
    """Evaluate multiple feature flags at once."""
    service = FeatureFlagService(db)

    context = FlagContext(
        user_id=current_user.id,
        user_email=current_user.email,
        user_role=current_user.role,
        tenant_id=current_user.tenant_id,
    )

    results = []
    for flag_key in flag_keys:
        enabled = await service.is_enabled(flag_key, context)
        variant = await service.get_variant(flag_key, context)
        results.append(FeatureFlagEvaluateResponse(
            flag_key=flag_key,
            enabled=enabled,
            variant=variant,
        ))

    return results