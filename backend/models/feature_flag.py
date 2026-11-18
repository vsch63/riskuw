"""
backend/models/feature_flag.py
SQLAlchemy Table for feature_flags and a simple class for testing.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import (
    Column,
    String,
    Boolean,
    Integer,
    TIMESTAMP,
    func,
    UUID as SQLUUID,
    ForeignKey,
    Table,
    MetaData,
)
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData()

feature_flags_table = Table(
    "feature_flags",
    metadata,
    Column("id", SQLUUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()),
    Column("key", String(100), unique=True, nullable=False),
    Column("name", String(200), nullable=False),
    Column("description", String, nullable=True),
    Column("enabled", Boolean, default=False, nullable=False),
    Column("rollout_percentage", Integer, default=0, nullable=False),
    Column("targeting_rules", JSONB, default={}, nullable=False),
    Column("created_at", TIMESTAMP(timezone=True), server_default=func.now(), nullable=False),
    Column("updated_at", TIMESTAMP(timezone=True), server_default=func.now(), nullable=False),
    Column("created_by", SQLUUID(as_uuid=True), ForeignKey("uw_user.id"), nullable=True),
)

# Export the table as FeatureFlag for SQLAlchemy queries
FeatureFlag = feature_flags_table


@dataclass
class FeatureFlagModel:
    """Simple model class for testing and mocking."""
    id: UUID
    key: str
    name: str
    description: str
    enabled: bool
    rollout_percentage: int
    targeting_rules: dict
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    created_by: Optional[UUID] = None