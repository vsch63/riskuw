"""
backend/services/copilot_config.py
Copilot configuration service.
"""
from uuid import UUID
from typing import Annotated

from fastapi import Depends
from backend.services.feature_flags import FeatureFlagService, FlagContext
from backend.database import get_db


class CopilotConfig:
    """Configuration service for AI Copilot features."""

    COPILOT_FLAG_KEY = "copilot_enabled"
    DEFAULT_MODEL = "qwen2.5:7b-instruct"
    DEFAULT_TEMPERATURE = 0.1
    MAX_TOKENS = 4096

    def __init__(self, flag_service: FeatureFlagService):
        self.flag_service = flag_service

    async def is_enabled(self, tenant_id: UUID) -> bool:
        """Check if copilot is enabled for a tenant."""
        context = FlagContext(tenant_id=tenant_id)
        return await self.flag_service.is_enabled(self.COPILOT_FLAG_KEY, context)

    async def get_model_config(self, tenant_id: UUID) -> dict:
        """Get model configuration for a tenant.

        Returns:
            dict with model_id, temperature, max_tokens, fallback_template
        """
        # For now, return defaults. In future, could fetch tenant-specific overrides.
        return {
            "model_id": self.DEFAULT_MODEL,
            "temperature": self.DEFAULT_TEMPERATURE,
            "max_tokens": self.MAX_TOKENS,
            "fallback_template": "structured_json",
        }

    async def get_rag_config(self, tenant_id: UUID) -> dict:
        """Get RAG configuration for a tenant.

        Returns:
            dict with top_k, similarity_threshold, hybrid_weight
        """
        # For now, return defaults. In future, could fetch tenant-specific overrides.
        return {
            "top_k": 5,
            "similarity_threshold": 0.7,
            "hybrid_weight": 0.5,
        }


async def get_feature_flag_service(db=Depends(get_db)) -> FeatureFlagService:
    """Get FeatureFlagService instance."""
    from backend.services.feature_flags import get_feature_flag_service as _get_ffs
    return await _get_ffs(db)


async def get_copilot_config(
    flag_service: FeatureFlagService = Depends(get_feature_flag_service),
) -> CopilotConfig:
    """FastAPI dependency to get CopilotConfig instance."""
    return CopilotConfig(flag_service)