"""
RiskUW Feature Flag Service

Provides feature flag evaluation with support for:
- Boolean flags (on/off)
- Percentage rollout
- User targeting (by ID, email, role)
- Tenant targeting
- Custom attribute targeting
"""

import json
import hashlib
import logging
from dataclasses import dataclass
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models import FeatureFlag, FeatureFlagModel
from backend.services.redis_client import get_redis

logger = logging.getLogger(__name__)


@dataclass
class FlagContext:
    """Context for feature flag evaluation."""
    user_id: Optional[UUID] = None
    user_email: Optional[str] = None
    user_role: Optional[str] = None
    tenant_id: Optional[UUID] = None
    custom_attributes: Optional[dict[str, Any]] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": str(self.user_id) if self.user_id else None,
            "user_email": self.user_email,
            "user_role": self.user_role,
            "tenant_id": str(self.tenant_id) if self.tenant_id else None,
            "custom_attributes": self.custom_attributes or {},
        }


class FeatureFlagService:
    """Service for evaluating feature flags."""

    CACHE_TTL = 60  # seconds
    CACHE_PREFIX = "feature_flag:"

    def __init__(self, db: AsyncSession):
        self.db = db
        self._redis = None

    @property
    async def redis(self):
        if self._redis is None:
            self._redis = await get_redis()
        return self._redis

    async def _get_cache_key(self, flag_key: str) -> str:
        return f"{self.CACHE_PREFIX}{flag_key}"

    async def _get_from_cache(self, flag_key: str) -> Optional[dict]:
        """Get flag from Redis cache."""
        try:
            redis = await self.redis
            cached = await redis.get(await self._get_cache_key(flag_key))
            if cached:
                return json.loads(cached)
        except Exception as e:
            logger.warning(f"Cache read error for {flag_key}: {e}")
        return None

    async def _set_cache(self, flag_key: str, flag_data: dict) -> None:
        """Set flag in Redis cache."""
        try:
            redis = await self.redis
            await redis.setex(
                await self._get_cache_key(flag_key),
                self.CACHE_TTL,
                json.dumps(flag_data)
            )
        except Exception as e:
            logger.warning(f"Cache write error for {flag_key}: {e}")

    async def _invalidate_cache(self, flag_key: str) -> None:
        """Invalidate flag cache."""
        try:
            redis = await self.redis
            await redis.delete(await self._get_cache_key(flag_key))
        except Exception as e:
            logger.warning(f"Cache invalidate error for {flag_key}: {e}")

    async def get_flag(self, flag_key: str) -> Optional[dict]:
        """Get feature flag by key (with caching)."""
        # Try cache first
        cached = await self._get_from_cache(flag_key)
        if cached:
            return cached

        # Fetch from database
        result = await self.db.execute(
            select(FeatureFlag).where(FeatureFlag.c.key == flag_key)
        )
        flag = result.mappings().first()

        if not flag:
            return None

        flag_data = {
            "id": str(flag["id"]),
            "key": flag["key"],
            "name": flag["name"],
            "description": flag["description"],
            "enabled": flag["enabled"],
            "rollout_percentage": flag["rollout_percentage"],
            "targeting_rules": flag["targeting_rules"] or {},
        }

        await self._set_cache(flag_key, flag_data)
        return flag_data

    async def is_enabled(self, flag_key: str, context: FlagContext) -> bool:
        """
        Evaluate if a feature flag is enabled for the given context.

        Evaluation order:
        1. If flag doesn't exist or disabled globally -> False
        2. If targeting rules exist:
           - If context matches targeting rules -> True
           - If context doesn't match and no default -> False (explicit targeting = allowlist)
           - If context doesn't match but default specified -> use default
        3. If rollout_percentage > 0 -> consistent hash-based rollout
        4. Default to global enabled state (no targeting, no rollout)
        """
        flag = await self.get_flag(flag_key)

        if not flag:
            logger.debug(f"Flag {flag_key} not found, defaulting to False")
            return False

        if not flag["enabled"]:
            logger.debug(f"Flag {flag_key} globally disabled")
            return False

        # Check targeting rules
        targeting_rules = flag.get("targeting_rules", {})
        if targeting_rules:
            if await self._matches_targeting(context, targeting_rules):
                logger.debug(f"Flag {flag_key} matched targeting rules for context")
                return True
            # If there are targeting rules but no match, check if there's a default
            if targeting_rules.get("default") is not None:
                return targeting_rules["default"]
            # Targeting rules exist but no match -> explicitly disabled for this context
            return False

        # Check percentage rollout (only applies if > 0)
        rollout = flag.get("rollout_percentage", 0)
        if rollout > 0:
            return self._check_rollout(flag_key, context, rollout)

        # No targeting rules, no rollout -> use global enabled state
        return True

    async def _matches_targeting(self, context: FlagContext, rules: dict) -> bool:
        """Check if context matches targeting rules."""
        # User ID targeting
        if "user_ids" in rules and context.user_id:
            if str(context.user_id) in rules["user_ids"]:
                return True

        # Email targeting
        if "user_emails" in rules and context.user_email:
            if context.user_email in rules["user_emails"]:
                return True

        # Role targeting
        if "user_roles" in rules and context.user_role:
            if context.user_role in rules["user_roles"]:
                return True

        # Tenant targeting
        if "tenant_ids" in rules and context.tenant_id:
            if str(context.tenant_id) in rules["tenant_ids"]:
                return True

        # Custom attribute targeting
        if "custom_attributes" in rules and context.custom_attributes:
            for key, expected_value in rules["custom_attributes"].items():
                actual_value = context.custom_attributes.get(key)
                if actual_value != expected_value:
                    return False
            return True

        return False

    def _check_rollout(self, flag_key: str, context: FlagContext, rollout: int) -> bool:
        """
        Consistent hash-based rollout.
        Uses user_id or tenant_id for consistent assignment.
        """
        # Determine identifier for consistent hashing
        identifier = None
        if context.user_id:
            identifier = str(context.user_id)
        elif context.tenant_id:
            identifier = str(context.tenant_id)
        elif context.user_email:
            identifier = context.user_email
        else:
            # No identifier, can't do consistent rollout
            return False

        # Create hash
        hash_input = f"{flag_key}:{identifier}"
        hash_value = int(hashlib.md5(hash_input.encode()).hexdigest(), 16)
        percentage = (hash_value % 100) + 1  # 1-100

        return percentage <= rollout

    async def get_variant(self, flag_key: str, context: FlagContext) -> str:
        """
        Get feature flag variant (for multivariate flags).
        Returns 'control' or 'treatment' for boolean flags.
        """
        enabled = await self.is_enabled(flag_key, context)
        return "treatment" if enabled else "control"

    async def get_all_flags(self) -> list[dict]:
        """Get all feature flags (admin use)."""
        result = await self.db.execute(select(FeatureFlag).order_by(FeatureFlag.key))
        flags = result.scalars().all()

        return [
            {
                "id": str(f.id),
                "key": f.key,
                "name": f.name,
                "description": f.description,
                "enabled": f.enabled,
                "rollout_percentage": f.rollout_percentage,
                "targeting_rules": f.targeting_rules or {},
                "created_at": f.created_at.isoformat() if f.created_at else None,
                "updated_at": f.updated_at.isoformat() if f.updated_at else None,
            }
            for f in flags
        ]

    async def create_flag(
        self,
        key: str,
        name: str,
        description: str = "",
        enabled: bool = False,
        rollout_percentage: int = 0,
        targeting_rules: Optional[dict] = None,
        created_by: Optional[UUID] = None,
    ) -> dict:
        """Create a new feature flag."""
        from uuid import uuid4

        flag = FeatureFlagModel(
            id=uuid4(),
            key=key,
            name=name,
            description=description,
            enabled=enabled,
            rollout_percentage=rollout_percentage,
            targeting_rules=targeting_rules or {},
            created_by=created_by,
        )
        self.db.add(flag)
        await self.db.commit()
        await self.db.refresh(flag)

        await self._invalidate_cache(key)

        return {
            "id": str(flag.id),
            "key": flag.key,
            "name": flag.name,
            "description": flag.description,
            "enabled": flag.enabled,
            "rollout_percentage": flag.rollout_percentage,
            "targeting_rules": flag.targeting_rules or {},
        }

    async def update_flag(self, flag_key: str, updates: dict) -> Optional[dict]:
        """Update a feature flag."""
        result = await self.db.execute(
            select(FeatureFlag).where(FeatureFlag.key == flag_key)
        )
        flag = result.scalar_one_or_none()

        if not flag:
            return None

        for field, value in updates.items():
            if hasattr(flag, field):
                setattr(flag, field, value)

        await self.db.commit()
        await self.db.refresh(flag)

        await self._invalidate_cache(flag_key)

        return {
            "id": str(flag.id),
            "key": flag.key,
            "name": flag.name,
            "description": flag.description,
            "enabled": flag.enabled,
            "rollout_percentage": flag.rollout_percentage,
            "targeting_rules": flag.targeting_rules or {},
        }

    async def delete_flag(self, flag_key: str) -> bool:
        """Delete a feature flag."""
        result = await self.db.execute(
            select(FeatureFlag).where(FeatureFlag.key == flag_key)
        )
        flag = result.scalar_one_or_none()

        if not flag:
            return False

        await self.db.delete(flag)
        await self.db.commit()

        await self._invalidate_cache(flag_key)
        return True


# Dependency injection helper
async def get_feature_flag_service(db: AsyncSession) -> FeatureFlagService:
    return FeatureFlagService(db)