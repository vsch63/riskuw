"""
Test copilot configuration service.
"""
import pytest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from backend.services.copilot_config import CopilotConfig
from backend.services.feature_flags import FeatureFlagService, FlagContext


@pytest.fixture
def mock_flag_service():
    return AsyncMock(spec=FeatureFlagService)


@pytest.fixture
def copilot_config(mock_flag_service):
    return CopilotConfig(flag_service=mock_flag_service)


class TestCopilotConfig:
    """Tests for CopilotConfig service."""

    @pytest.mark.asyncio
    async def test_copilot_feature_flag_integration(self, copilot_config):
        """Test that copilot_enabled flag controls access."""
        assert hasattr(copilot_config, 'COPILOT_FLAG_KEY')
        assert copilot_config.COPILOT_FLAG_KEY == 'copilot_enabled'

    @pytest.mark.asyncio
    async def test_is_enabled_calls_flag_service(self, copilot_config, mock_flag_service):
        """Test that is_enabled delegates to feature flag service."""
        tenant_id = uuid4()
        mock_flag_service.is_enabled.return_value = True

        result = await copilot_config.is_enabled(tenant_id)

        assert result is True
        mock_flag_service.is_enabled.assert_called_once()
        call_args = mock_flag_service.is_enabled.call_args
        assert call_args[0][0] == 'copilot_enabled'
        # The second argument is a FlagContext created internally
        context_arg = call_args[0][1]
        assert hasattr(context_arg, 'tenant_id')
        assert context_arg.tenant_id == tenant_id

    @pytest.mark.asyncio
    async def test_is_enabled_false_when_flag_disabled(self, copilot_config, mock_flag_service):
        """Test that is_enabled returns False when flag is disabled."""
        tenant_id = uuid4()
        mock_flag_service.is_enabled.return_value = False

        result = await copilot_config.is_enabled(tenant_id)

        assert result is False

    @pytest.mark.asyncio
    async def test_get_model_config_returns_defaults(self, copilot_config):
        """Test that get_model_config returns default configuration."""
        tenant_id = uuid4()
        config = await copilot_config.get_model_config(tenant_id)

        assert config["model_id"] == "qwen2.5:7b-instruct"
        assert config["temperature"] == 0.1
        assert config["max_tokens"] == 4096
        assert "fallback_template" in config

    @pytest.mark.asyncio
    async def test_get_rag_config_returns_defaults(self, copilot_config):
        """Test that get_rag_config returns default configuration."""
        tenant_id = uuid4()
        config = await copilot_config.get_rag_config(tenant_id)

        assert config["top_k"] == 5
        assert config["similarity_threshold"] == 0.7
        assert config["hybrid_weight"] == 0.5