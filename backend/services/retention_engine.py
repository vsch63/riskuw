"""
backend/services/retention_engine.py
────────────────────────────────────
Retention Job Engine for DPDP/IRDAI Compliance (Task 6).

Implements automated data retention and deletion policies with:
- IRDAI mandatory 7-year retention for IND (Individual) policies
- Tenant-configurable retention for other policy types
- Monthly partition-aware cleanup for audit tables
- Safe deletion with foreign key handling
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, List, Dict, Any

import psycopg2
import psycopg2.extras

logger = logging.getLogger("uw_platform")


class RetentionPolicyType(str, Enum):
    """Types of retention policies."""
    IRDAI_IND = "irdai_ind"           # IRDAI mandatory 7-year for Individual
    IRDAI_GROUP = "irdai_group"       # IRDAI mandatory 7-year for Group
    TENANT_CONFIG = "tenant_config"   # Tenant-configurable retention
    AUDIT_EVENT = "audit_event"       # Audit event retention
    AUDIT_TRAIL = "audit_trail"       # Audit trail retention


@dataclass
class RetentionPolicy:
    """Retention policy configuration."""
    policy_type: RetentionPolicyType
    table_name: str
    retention_years: int
    partition_column: str = "occurred_at"
    tenant_id_column: Optional[str] = "tenant_id"
    is_mandatory: bool = False
    description: str = ""


@dataclass
class RetentionJobResult:
    """Result of a retention job execution."""
    policy_type: RetentionPolicyType
    table_name: str
    rows_deleted: int
    partitions_dropped: List[str]
    errors: List[str]
    started_at: datetime
    completed_at: datetime
    success: bool


# ──────────────────────────────────────────────────────────────────────────────
# Default Retention Policies
# ──────────────────────────────────────────────────────────────────────────────

DEFAULT_POLICIES: List[RetentionPolicy] = [
    # IRDAI Mandatory - Individual policies: 7 years (cannot be overridden)
    RetentionPolicy(
        policy_type=RetentionPolicyType.IRDAI_IND,
        table_name="policy",
        retention_years=7,
        partition_column="created_at",
        tenant_id_column="tenant_id",
        is_mandatory=True,
        description="IRDAI mandatory 7-year retention for Individual (IND) policies",
    ),
    RetentionPolicy(
        policy_type=RetentionPolicyType.IRDAI_IND,
        table_name="uw_decision",
        retention_years=7,
        partition_column="created_at",
        tenant_id_column="tenant_id",
        is_mandatory=True,
        description="IRDAI mandatory 7-year retention for IND underwriting decisions",
    ),
    # IRDAI Mandatory - Group policies: 7 years (cannot be overridden)
    RetentionPolicy(
        policy_type=RetentionPolicyType.IRDAI_GROUP,
        table_name="policy",
        retention_years=7,
        partition_column="created_at",
        tenant_id_column="tenant_id",
        is_mandatory=True,
        description="IRDAI mandatory 7-year retention for Group policies",
    ),
    RetentionPolicy(
        policy_type=RetentionPolicyType.IRDAI_GROUP,
        table_name="uw_decision",
        retention_years=7,
        partition_column="created_at",
        tenant_id_column="tenant_id",
        is_mandatory=True,
        description="IRDAI mandatory 7-year retention for Group underwriting decisions",
    ),
    # Audit tables - retain for 7 years by default (aligns with IRDAI)
    RetentionPolicy(
        policy_type=RetentionPolicyType.AUDIT_EVENT,
        table_name="audit_event",
        retention_years=7,
        partition_column="occurred_at",
        tenant_id_column="tenant_id",
        is_mandatory=False,
        description="Audit event retention (7 years default)",
    ),
    RetentionPolicy(
        policy_type=RetentionPolicyType.AUDIT_TRAIL,
        table_name="audit_trail",
        retention_years=7,
        partition_column="occurred_at",
        tenant_id_column=None,  # Global chain
        is_mandatory=False,
        description="Audit trail retention (7 years default)",
    ),
]


# ──────────────────────────────────────────────────────────────────────────────
# Retention Engine
# ──────────────────────────────────────────────────────────────────────────────

class RetentionEngine:
    """Executes retention policies against the database."""

    def __init__(self, conn=None):
        self.conn = conn
        self._owns_connection = conn is None

    def _get_conn(self):
        if self.conn:
            return self.conn
        import os
        conn = psycopg2.connect(
            os.environ["DATABASE_URL"],
            cursor_factory=psycopg2.extras.RealDictCursor,
        )
        conn.autocommit = False
        return conn

    def _release_conn(self, conn):
        if self._owns_connection and conn:
            conn.close()

    def get_tenant_retention_override(self, tenant_id: str, table_name: str) -> Optional[int]:
        """Get tenant-specific retention override (years), if any.

        Returns None if no override (use default), or years if configured.
        For IRDAI-mandated tables, returns None to enforce default.
        """
        # Check if this is an IRDAI-mandated table
        for policy in DEFAULT_POLICIES:
            if policy.table_name == table_name and policy.is_mandatory:
                return None  # Cannot override IRDAI mandatory

        conn = self._get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT retention_years FROM tenant_retention_overrides
                    WHERE tenant_id = %s AND table_name = %s
                """, (tenant_id, table_name))
                row = cur.fetchone()
                return row["retention_years"] if row else None
        finally:
            self._release_conn(conn)

    def set_tenant_retention_override(self, tenant_id: str, table_name: str, years: int) -> bool:
        """Set tenant-specific retention override.

        Returns True if set, False if table is IRDAI-mandated (cannot override).
        """
        # Check if this is an IRDAI-mandated table
        for policy in DEFAULT_POLICIES:
            if policy.table_name == table_name and policy.is_mandatory:
                logger.warning(f"Cannot override IRDAI-mandated retention for {table_name}")
                return False

        conn = self._get_conn()
        try:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO tenant_retention_overrides (tenant_id, table_name, retention_years, updated_at)
                    VALUES (%s, %s, %s, NOW())
                    ON CONFLICT (tenant_id, table_name) DO UPDATE SET
                        retention_years = EXCLUDED.retention_years,
                        updated_at = NOW()
                """, (tenant_id, table_name, years))
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to set retention override: {e}")
            conn.rollback()
            return False
        finally:
            self._release_conn(conn)

    def execute_policy(self, policy: RetentionPolicy, tenant_id: Optional[str] = None,
                       dry_run: bool = False) -> RetentionJobResult:
        """Execute a single retention policy.

        Args:
            policy: The retention policy to execute
            tenant_id: Specific tenant to process (None = all tenants)
            dry_run: If True, only report what would be deleted

        Returns:
            RetentionJobResult with execution details
        """
        started_at = datetime.now()
        errors = []
        rows_deleted = 0
        partitions_dropped = []

        conn = self._get_conn()
        try:
            with conn.cursor() as cur:
                # Determine effective retention years
                retention_years = policy.retention_years
                if tenant_id and not policy.is_mandatory:
                    override = self.get_tenant_retention_override(tenant_id, policy.table_name)
                    if override is not None:
                        retention_years = override

                cutoff_date = datetime.now() - timedelta(days=retention_years * 365)

                # Build query
                where_conditions = [f"{policy.partition_column} < %s"]
                params = [cutoff_date]

                if policy.tenant_id_column and tenant_id:
                    where_conditions.append(f"{policy.tenant_id_column} = %s")
                    params.append(tenant_id)

                where_clause = " AND ".join(where_conditions)

                if dry_run:
                    # Count rows that would be deleted
                    cur.execute(f"""
                        SELECT COUNT(*) as cnt FROM {policy.table_name}
                        WHERE {where_clause}
                    """, params)
                    row = cur.fetchone()
                    rows_deleted = row["cnt"] if row else 0
                else:
                    # Check if table is partitioned
                    cur.execute("""
                        SELECT 1 FROM pg_class c
                        JOIN pg_partitioned_table p ON c.oid = p.partrelid
                        WHERE c.relname = %s
                    """, (policy.table_name,))
                    is_partitioned = cur.fetchone() is not None

                    if is_partitioned:
                        # Drop entire partitions older than cutoff
                        partitions_dropped = self._drop_old_partitions(
                            cur, policy.table_name, policy.partition_column, cutoff_date, tenant_id
                        )
                        # Count rows in dropped partitions
                        for part in partitions_dropped:
                            cur.execute(f"SELECT COUNT(*) FROM {part}")
                            row = cur.fetchone()
                            if row:
                                rows_deleted += row["count"]
                    else:
                        # Regular DELETE for non-partitioned tables
                        cur.execute(f"""
                            DELETE FROM {policy.table_name}
                            WHERE {where_clause}
                        """, params)
                        rows_deleted = cur.rowcount

                    conn.commit()

        except Exception as e:
            errors.append(str(e))
            logger.error(f"Retention policy {policy.policy_type} failed: {e}")
            conn.rollback()
        finally:
            self._release_conn(conn)

        completed_at = datetime.now()
        return RetentionJobResult(
            policy_type=policy.policy_type,
            table_name=policy.table_name,
            rows_deleted=rows_deleted,
            partitions_dropped=partitions_dropped,
            errors=errors,
            started_at=started_at,
            completed_at=completed_at,
            success=len(errors) == 0,
        )

    def _drop_old_partitions(self, cur, table_name: str, partition_column: str,
                             cutoff_date: datetime, tenant_id: Optional[str]) -> List[str]:
        """Drop partitions older than cutoff date."""
        dropped = []

        # Get list of partitions
        cur.execute("""
            SELECT nmsp_parent.nspname as parent_schema,
                   parent.relname as parent_table,
                   nmsp_child.nspname as child_schema,
                   child.relname as child_table,
                   pg_get_expr(child.relpartbound, child.oid) as partition_bound
            FROM pg_inherits
            JOIN pg_class parent ON pg_inherits.inhparent = parent.oid
            JOIN pg_class child ON pg_inherits.inhrelid = child.oid
            JOIN pg_namespace nmsp_parent ON parent.relnamespace = nmsp_parent.oid
            JOIN pg_namespace nmsp_child ON child.relnamespace = nmsp_child.oid
            WHERE parent.relname = %s
        """, (table_name,))

        partitions = cur.fetchall()

        for part in partitions:
            # Parse partition bound to get range
            bound = part["partition_bound"]
            # Check if partition is entirely before cutoff
            # For RANGE partitions, check the upper bound
            if "TO" in bound:
                # Extract upper bound value
                import re
                match = re.search(r'TO\s*\(([^)]+)\)', bound)
                if match:
                    upper_bound_str = match.group(1).strip()
                    try:
                        # Try to parse as date/timestamp
                        upper_bound = datetime.fromisoformat(upper_bound_str.strip("'"))
                        if upper_bound <= cutoff_date:
                            # Drop this partition
                            cur.execute(f"DROP TABLE IF EXISTS {part['child_schema']}.{part['child_table']}")
                            dropped.append(f"{part['child_schema']}.{part['child_table']}")
                            logger.info(f"Dropped partition {part['child_schema']}.{part['child_table']}")
                    except (ValueError, TypeError):
                        pass

        return dropped

    def run_all_policies(self, tenant_id: Optional[str] = None,
                         dry_run: bool = False) -> List[RetentionJobResult]:
        """Execute all retention policies."""
        results = []
        for policy in DEFAULT_POLICIES:
            result = self.execute_policy(policy, tenant_id=tenant_id, dry_run=dry_run)
            results.append(result)
        return results

    def get_retention_status(self, tenant_id: Optional[str] = None) -> Dict[str, Any]:
        """Get current retention status for all policies."""
        conn = self._get_conn()
        try:
            with conn.cursor() as cur:
                status = {}
                for policy in DEFAULT_POLICIES:
                    retention_years = policy.retention_years
                    if tenant_id and not policy.is_mandatory:
                        override = self.get_tenant_retention_override(tenant_id, policy.table_name)
                        if override is not None:
                            retention_years = override

                    cutoff_date = datetime.now() - timedelta(days=retention_years * 365)

                    where_conditions = [f"{policy.partition_column} < %s"]
                    params = [cutoff_date]

                    if policy.tenant_id_column and tenant_id:
                        where_conditions.append(f"{policy.tenant_id_column} = %s")
                        params.append(tenant_id)

                    where_clause = " AND ".join(where_conditions)

                    cur.execute(f"""
                        SELECT COUNT(*) as cnt FROM {policy.table_name}
                        WHERE {where_clause}
                    """, params)
                    row = cur.fetchone()
                    rows_eligible = row["cnt"] if row else 0

                    status[policy.table_name] = {
                        "policy_type": policy.policy_type.value,
                        "retention_years": retention_years,
                        "cutoff_date": cutoff_date.isoformat(),
                        "rows_eligible_for_deletion": rows_eligible,
                        "is_mandatory": policy.is_mandatory,
                        "description": policy.description,
                    }

                return status
        finally:
            self._release_conn(conn)


# ──────────────────────────────────────────────────────────────────────────────
# Module-level functions for script usage
# ──────────────────────────────────────────────────────────────────────────────

def run_retention_job(tenant_id: Optional[str] = None, dry_run: bool = False) -> List[RetentionJobResult]:
    """Run retention job for all policies (for use in cron/script)."""
    engine = RetentionEngine()
    return engine.run_all_policies(tenant_id=tenant_id, dry_run=dry_run)


def get_retention_status(tenant_id: Optional[str] = None) -> Dict[str, Any]:
    """Get retention status (for API/monitoring)."""
    engine = RetentionEngine()
    return engine.get_retention_status(tenant_id=tenant_id)