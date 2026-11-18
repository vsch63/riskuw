"""
RiskUW Feature Flags Tests

Tests for feature flag service and API.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from backend.services.feature_flags import FeatureFlagService, FlagContext
from backend.models import FeatureFlag, FeatureFlagModel, User
from backend.routers.feature_flags import FeatureFlagCreate, FeatureFlagUpdate


@pytest.fixture
def mock_db():
    return AsyncMock()


@pytest.fixture
def mock_redis():
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.setex = AsyncMock()
    redis.delete = AsyncMock()
    return redis


@pytest.fixture
def feature_flag_service(mock_db, mock_redis):
    service = FeatureFlagService(mock_db)
    service._redis = mock_redis
    return service


@pytest.fixture
def sample_flag():
    return FeatureFlagModel(
        id=uuid4(),
        key="test-flag",
        name="Test Flag",
        description="A test flag",
        enabled=True,
        rollout_percentage=50,
        targeting_rules={"user_roles": ["admin"]},
    )


@pytest.fixture
def sample_context():
    return FlagContext(
        user_id=uuid4(),
        user_email="test@example.com",
        user_role="admin",
        tenant_id=uuid4(),
        custom_attributes={"region": "us-east"},
    )


class TestFeatureFlagService:
    """Tests for FeatureFlagService."""

    @pytest.mark.asyncio
    async def test_get_flag_from_cache(self, feature_flag_service, mock_redis, sample_flag):
        """Test getting flag from Redis cache."""
        cached_data = {
            "id": str(sample_flag.id),
            "key": sample_flag.key,
            "name": sample_flag.name,
            "description": sample_flag.description,
            "enabled": sample_flag.enabled,
            "rollout_percentage": sample_flag.rollout_percentage,
            "targeting_rules": sample_flag.targeting_rules,
        }
        mock_redis.get.return_value = '{"id": "test", "key": "test-flag", "name": "Test Flag", "description": "A test flag", "enabled": true, "rollout_percentage": 50, "targeting_rules": {"user_roles": ["admin"]}}'

        result = await feature_flag_service.get_flag("test-flag")

        assert result is not None
        assert result["key"] == "test-flag"
        mock_redis.get.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_flag_from_db(self, feature_flag_service, mock_db, sample_flag):
        """Test getting flag from database when not in cache."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_flag
        mock_db.execute.return_value = mock_result

        result = await feature_flag_service.get_flag("test-flag")

        assert result is not None
        assert result["key"] == "test-flag"
        assert result["enabled"] is True
        mock_db.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_flag_not_found(self, feature_flag_service, mock_db):
        """Test getting non-existent flag returns None."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        result = await feature_flag_service.get_flag("non-existent")

        assert result is None

    @pytest.mark.asyncio
    async def test_is_enabled_global_disabled(self, feature_flag_service, sample_context):
        """Test flag evaluation when globally disabled."""
        flag_data = {
            "id": str(uuid4()),
            "key": "disabled-flag",
            "name": "Disabled Flag",
            "description": "",
            "enabled": False,
            "rollout_percentage": 0,
            "targeting_rules": {},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("disabled-flag", sample_context)

        assert result is False

    @pytest.mark.asyncio
    async def test_is_enabled_global_enabled_no_rules(self, feature_flag_service, sample_context):
        """Test flag evaluation when globally enabled with no targeting."""
        flag_data = {
            "id": str(uuid4()),
            "key": "enabled-flag",
            "name": "Enabled Flag",
            "description": "",
            "enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("enabled-flag", sample_context)

        assert result is True

    @pytest.mark.asyncio
    async def test_is_enabled_role_targeting_match(self, feature_flag_service, sample_context):
        """Test flag evaluation with role targeting match."""
        flag_data = {
            "id": str(uuid4()),
            "key": "role-targeted",
            "name": "Role Targeted",
            "description": "",
            "enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {"user_roles": ["admin", "super_admin"]},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("role-targeted", sample_context)

        assert result is True

    @pytest.mark.asyncio
    async def test_is_enabled_role_targeting_no_match(self, feature_flag_service):
        """Test flag evaluation with role targeting no match."""
        context = FlagContext(user_role="user")
        flag_data = {
            "id": str(uuid4()),
            "key": "role-targeted",
            "name": "Role Targeted",
            "description": "",
            "enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {"user_roles": ["admin"]},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("role-targeted", context)

        assert result is False

    @pytest.mark.asyncio
    async def test_is_enabled_user_id_targeting(self, feature_flag_service, sample_context):
        """Test flag evaluation with user ID targeting."""
        flag_data = {
            "id": str(uuid4()),
            "key": "user-targeted",
            "name": "User Targeted",
            "description": "",
            "enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {"user_ids": [str(sample_context.user_id)]},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("user-targeted", sample_context)

        assert result is True

    @pytest.mark.asyncio
    async def test_is_enabled_tenant_targeting(self, feature_flag_service, sample_context):
        """Test flag evaluation with tenant targeting."""
        flag_data = {
            "id": str(uuid4()),
            "key": "tenant-targeted",
            "name": "Tenant Targeted",
            "description": "",
            "enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {"tenant_ids": [str(sample_context.tenant_id)]},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("tenant-targeted", sample_context)

        assert result is True

    @pytest.mark.asyncio
    async def test_is_enabled_custom_attribute_targeting(self, feature_flag_service, sample_context):
        """Test flag evaluation with custom attribute targeting."""
        flag_data = {
            "id": str(uuid4()),
            "key": "attr-targeted",
            "name": "Attribute Targeted",
            "description": "",
            "enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {"custom_attributes": {"region": "us-east"}},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("attr-targeted", sample_context)

        assert result is True

    @pytest.mark.asyncio
    async def test_is_enabled_rollout_in_percentage(self, feature_flag_service):
        """Test percentage rollout - user in rollout."""
        context = FlagContext(user_id=uuid4())
        flag_data = {
            "id": str(uuid4()),
            "key": "rollout-flag",
            "name": "Rollout Flag",
            "description": "",
            "enabled": True,
            "rollout_percentage": 100,
            "targeting_rules": {},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("rollout-flag", context)

        # With 100% rollout, should always be true
        assert result is True

    @pytest.mark.asyncio
    async def test_is_enabled_rollout_zero_percent(self, feature_flag_service):
        """Test percentage rollout at 0% with no targeting rules.

        With rollout_percentage=0 and no targeting rules, the global enabled state applies.
        This is the same as test_is_enabled_global_enabled_no_rules.
        """
        context = FlagContext(user_id=uuid4())
        flag_data = {
            "id": str(uuid4()),
            "key": "rollout-flag",
            "name": "Rollout Flag",
            "description": "",
            "enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            result = await feature_flag_service.is_enabled("rollout-flag", context)

        # With no targeting rules and rollout=0, global enabled state applies
        assert result is True

    @pytest.mark.asyncio
    async def test_is_enabled_consistent_hash(self, feature_flag_service):
        """Test consistent hashing for rollout."""
        user_id = uuid4()
        context = FlagContext(user_id=user_id)
        flag_data = {
            "id": str(uuid4()),
            "key": "consistent-flag",
            "name": "Consistent Flag",
            "description": "",
            "enabled": True,
            "rollout_percentage": 50,
            "targeting_rules": {},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            # Same user should get same result
            result1 = await feature_flag_service.is_enabled("consistent-flag", context)
            result2 = await feature_flag_service.is_enabled("consistent-flag", context)

        assert result1 == result2

    @pytest.mark.asyncio
    async def test_get_variant(self, feature_flag_service, sample_context):
        """Test getting flag variant."""
        flag_data = {
            "id": str(uuid4()),
            "key": "variant-flag",
            "name": "Variant Flag",
            "description": "",
            "enabled": True,
            "rollout_percentage": 0,
            "targeting_rules": {},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            variant = await feature_flag_service.get_variant("variant-flag", sample_context)

        assert variant == "treatment"

    @pytest.mark.asyncio
    async def test_get_variant_disabled(self, feature_flag_service, sample_context):
        """Test getting variant for disabled flag."""
        flag_data = {
            "id": str(uuid4()),
            "key": "disabled-flag",
            "name": "Disabled Flag",
            "description": "",
            "enabled": False,
            "rollout_percentage": 0,
            "targeting_rules": {},
        }

        with patch.object(feature_flag_service, 'get_flag', return_value=flag_data):
            variant = await feature_flag_service.get_variant("disabled-flag", sample_context)

        assert variant == "control"

    @pytest.mark.asyncio
    async def test_create_flag(self, feature_flag_service, mock_db):
        """Test creating a new flag."""
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        flag = await feature_flag_service.create_flag(
            key="new-flag",
            name="New Flag",
            description="A new flag",
            enabled=True,
            rollout_percentage=25,
            targeting_rules={"user_roles": ["admin"]},
            created_by=uuid4(),
        )

        assert flag["key"] == "new-flag"
        assert flag["enabled"] is True
        assert flag["rollout_percentage"] == 25
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_flag(self, feature_flag_service, mock_db, sample_flag):
        """Test updating a flag."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_flag
        mock_db.execute.return_value = mock_result
        mock_db.commit = AsyncMock()
        mock_db.refresh = AsyncMock()

        updated = await feature_flag_service.update_flag("test-flag", {"enabled": False})

        assert updated["enabled"] is False
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_flag_not_found(self, feature_flag_service, mock_db):
        """Test updating non-existent flag."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        result = await feature_flag_service.update_flag("non-existent", {"enabled": False})

        assert result is None

    @pytest.mark.asyncio
    async def test_delete_flag(self, feature_flag_service, mock_db, sample_flag):
        """Test deleting a flag."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = sample_flag
        mock_db.execute.return_value = mock_result
        mock_db.commit = AsyncMock()
        mock_db.delete = AsyncMock()

        result = await feature_flag_service.delete_flag("test-flag")

        assert result is True
        mock_db.delete.assert_called_once_with(sample_flag)
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_flag_not_found(self, feature_flag_service, mock_db):
        """Test deleting non-existent flag."""
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        mock_db.execute.return_value = mock_result

        result = await feature_flag_service.delete_flag("non-existent")

        assert result is False


class TestFlagContext:
    """Tests for FlagContext dataclass."""

    def test_to_dict(self):
        """Test context to dict conversion."""
        user_id = uuid4()
        tenant_id = uuid4()
        context = FlagContext(
            user_id=user_id,
            user_email="test@example.com",
            user_role="admin",
            tenant_id=tenant_id,
            custom_attributes={"region": "us-east"},
        )

        result = context.to_dict()

        assert result["user_id"] == str(user_id)
        assert result["user_email"] == "test@example.com"
        assert result["user_role"] == "admin"
        assert result["tenant_id"] == str(tenant_id)
        assert result["custom_attributes"] == {"region": "us-east"}

    def test_to_dict_none_values(self):
        """Test context to dict with None values."""
        context = FlagContext()

        result = context.to_dict()

        assert result["user_id"] is None
        assert result["user_email"] is None
        assert result["user_role"] is None
        assert result["tenant_id"] is None
        assert result["custom_attributes"] == {}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])