"""
backend/services/audit_integrity.py
───────────────────────────────────
Integrity verification for audit_event and audit_trail hash chains.

Provides tamper-detection by recomputing the hash chain and comparing
against stored row_hash values.

For audit_event: uses the trigger format (sha256 of id|tenant_id|event_type|occurred_at|prev_hash)
For audit_trail: uses the existing riskuw_audit_hash function for compatibility
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

import psycopg2
import psycopg2.extras

logger = logging.getLogger("uw_platform")


def _format_occurred_at(dt: datetime) -> str:
    """Format datetime to match PostgreSQL's timestamptz::text output."""
    # PostgreSQL format varies:
    # - 0 microseconds: 2026-11-14 07:25:12+00
    # - non-zero: 2026-11-14 07:26:10.247053+00 (6 digits, no trailing zeros)
    # Timezone offset without colon: +00 or -05
    if dt.tzinfo is not None:
        offset = dt.utcoffset()
        if offset is not None:
            total_seconds = int(offset.total_seconds())
            hours = total_seconds // 3600
            minutes = abs(total_seconds % 3600) // 60
            if minutes == 0:
                tz_str = f"{hours:+03d}"
            else:
                tz_str = f"{hours:+03d}{minutes:02d}"
        else:
            tz_str = "+00"
    else:
        tz_str = "+00"

    if dt.microsecond == 0:
        return dt.strftime(f"%Y-%m-%d %H:%M:%S") + tz_str
    else:
        # PostgreSQL shows up to 6 digits, no trailing zeros
        us_str = f"{dt.microsecond:06d}".rstrip('0')
        return dt.strftime(f"%Y-%m-%d %H:%M:%S.{us_str}") + tz_str


@dataclass
class ChainVerificationResult:
    """Result of hash chain verification for one table."""
    table: str
    verified: int
    tampered: list[dict]
    gaps: list[dict]
    first_row_hash: Optional[str]
    last_row_hash: Optional[str]


@dataclass
class AuditIntegrityReport:
    """Full integrity report for both audit tables."""
    audit_event: ChainVerificationResult
    audit_trail: ChainVerificationResult
    overall_ok: bool

    def to_dict(self) -> dict:
        return {
            "audit_event": {
                "verified": self.audit_event.verified,
                "tampered_count": len(self.audit_event.tampered),
                "tampered": self.audit_event.tampered[:10],  # Limit output
                "gaps_count": len(self.audit_event.gaps),
                "gaps": self.audit_event.gaps[:10],
                "first_row_hash": self.audit_event.first_row_hash,
                "last_row_hash": self.audit_event.last_row_hash,
            },
            "audit_trail": {
                "verified": self.audit_trail.verified,
                "tampered_count": len(self.audit_trail.tampered),
                "tampered": self.audit_trail.tampered[:10],
                "gaps_count": len(self.audit_trail.gaps),
                "gaps": self.audit_trail.gaps[:10],
                "first_row_hash": self.audit_trail.first_row_hash,
                "last_row_hash": self.audit_trail.last_row_hash,
            },
            "overall_ok": self.overall_ok,
        }


def _get_db_connection():
    """Get a database connection using environment variables."""
    import os
    conn = psycopg2.connect(
        os.environ["DATABASE_URL"],
        cursor_factory=psycopg2.extras.RealDictCursor,
    )
    conn.autocommit = False
    return conn


def _verify_audit_event_chain(
    conn,
    tenant_id: Optional[str] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
) -> ChainVerificationResult:
    """Verify hash chain for audit_event using trigger format."""
    where_clauses = []
    params = []

    if tenant_id:
        where_clauses.append("tenant_id = %s")
        params.append(tenant_id)

    if since:
        where_clauses.append("occurred_at >= %s")
        params.append(since)
    if until:
        where_clauses.append("occurred_at <= %s")
        params.append(until)

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""
    order_sql = "occurred_at ASC, id ASC"

    sql = f"""
        SELECT id, tenant_id, event_type, occurred_at, prev_hash, row_hash
        FROM audit_event
        {where_sql}
        ORDER BY {order_sql}
    """

    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    if not rows:
        return ChainVerificationResult(
            table="audit_event",
            verified=0,
            tampered=[],
            gaps=[],
            first_row_hash=None,
            last_row_hash=None,
        )

    verified = 0
    tampered = []
    gaps = []
    expected_prev_hash = None
    first_row_hash = None
    last_row_hash = None

    for i, row in enumerate(rows):
        row_id = row["id"]
        row_tenant_id = row["tenant_id"]
        row_event_type = row["event_type"]
        row_occurred_at = row["occurred_at"]
        row_prev_hash = row["prev_hash"]
        row_row_hash = row["row_hash"]

        # Compute expected hash: sha256(id|tenant_id|event_type|occurred_at|prev_hash)
        # Format occurred_at to match PostgreSQL's timestamptz::text output
        occurred_at_str = _format_occurred_at(row_occurred_at)
        parts = [
            str(row_id),
            str(row_tenant_id),
            str(row_event_type),
            occurred_at_str,
            row_prev_hash or "",
        ]
        computed_hash = hashlib.sha256("|".join(parts).encode()).hexdigest()

        # Store first/last
        if i == 0:
            first_row_hash = row_row_hash
        last_row_hash = row_row_hash

        # Check chain link (prev_hash should match previous row_hash)
        if i == 0:
            if row_prev_hash is not None:
                gaps.append({
                    "row_index": i,
                    "row_id": str(row_id),
                    "issue": "first_row_has_prev_hash",
                    "expected": None,
                    "actual": row_prev_hash,
                })
        else:
            if row_prev_hash != expected_prev_hash:
                gaps.append({
                    "row_index": i,
                    "row_id": str(row_id),
                    "issue": "chain_gap",
                    "expected": expected_prev_hash,
                    "actual": row_prev_hash,
                })

        # Verify row_hash matches computed
        if row_row_hash != computed_hash:
            tampered.append({
                "row_index": i,
                "row_id": str(row_id),
                "issue": "hash_mismatch",
                "expected_hash": computed_hash,
                "actual_hash": row_row_hash,
            })
        else:
            verified += 1

        # Update expected_prev_hash for next iteration
        expected_prev_hash = row_row_hash

    return ChainVerificationResult(
        table="audit_event",
        verified=verified,
        tampered=tampered,
        gaps=gaps,
        first_row_hash=first_row_hash,
        last_row_hash=last_row_hash,
    )


def _verify_audit_trail_chain(
    conn,
    tenant_id: Optional[str] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
) -> ChainVerificationResult:
    """Verify hash chain for audit_trail using existing riskuw_audit_hash function."""
    where_clauses = []
    params = []

    if tenant_id:
        where_clauses.append("tenant_id = %s")
        params.append(str(tenant_id))

    if since:
        where_clauses.append("occurred_at >= %s")
        params.append(since)
    if until:
        where_clauses.append("occurred_at <= %s")
        params.append(until)

    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""
    order_sql = "occurred_at ASC, id ASC"

    # Use the existing riskuw_audit_hash function to compute expected hash
    sql = f"""
        SELECT id, tenant_id, event_id, event_category, event_type, occurred_at,
               actor_username, actor_role, actor_ip, entity_type, entity_id, entity_ref,
               before_state, after_state, event_metadata, outcome, failure_reason, source,
               prev_hash, row_hash,
               public.riskuw_audit_hash(prev_hash, audit_trail) as computed_hash
        FROM audit_trail
        {where_sql}
        ORDER BY {order_sql}
    """

    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()

    if not rows:
        return ChainVerificationResult(
            table="audit_trail",
            verified=0,
            tampered=[],
            gaps=[],
            first_row_hash=None,
            last_row_hash=None,
        )

    verified = 0
    tampered = []
    gaps = []
    expected_prev_hash = None
    first_row_hash = None
    last_row_hash = None

    for i, row in enumerate(rows):
        row_id = row["id"]
        row_prev_hash = row["prev_hash"]
        row_row_hash = row["row_hash"]
        row_computed_hash = row["computed_hash"]

        # Store first/last
        if i == 0:
            first_row_hash = row_row_hash
        last_row_hash = row_row_hash

        # Check chain link (prev_hash should match previous row_hash)
        if i == 0:
            if row_prev_hash is not None:
                gaps.append({
                    "row_index": i,
                    "row_id": str(row_id),
                    "issue": "first_row_has_prev_hash",
                    "expected": None,
                    "actual": row_prev_hash,
                })
        else:
            if row_prev_hash != expected_prev_hash:
                gaps.append({
                    "row_index": i,
                    "row_id": str(row_id),
                    "issue": "chain_gap",
                    "expected": expected_prev_hash,
                    "actual": row_prev_hash,
                })

        # Verify row_hash matches computed (using existing function)
        if row_row_hash != row_computed_hash:
            tampered.append({
                "row_index": i,
                "row_id": str(row_id),
                "issue": "hash_mismatch",
                "expected_hash": row_computed_hash,
                "actual_hash": row_row_hash,
            })
        else:
            verified += 1

        # Update expected_prev_hash for next iteration
        expected_prev_hash = row_row_hash

    return ChainVerificationResult(
        table="audit_trail",
        verified=verified,
        tampered=tampered,
        gaps=gaps,
        first_row_hash=first_row_hash,
        last_row_hash=last_row_hash,
    )


def verify_audit_chain(
    conn=None,
    tenant_id: Optional[str] = None,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
) -> AuditIntegrityReport:
    """
    Verify hash chain integrity for audit_event and audit_trail.

    Args:
        conn: Optional database connection (if not provided, creates new one)
        tenant_id: Optional tenant filter
        since: Optional start timestamp
        until: Optional end timestamp

    Returns:
        AuditIntegrityReport with results for both tables
    """
    # Use provided connection or create new one
    owns_connection = conn is None
    if owns_connection:
        conn = _get_db_connection()

    try:
        # Verify audit_event
        event_result = _verify_audit_event_chain(conn, tenant_id, since, until)

        # Verify audit_trail
        trail_result = _verify_audit_trail_chain(conn, tenant_id, since, until)

        overall_ok = (
            len(event_result.tampered) == 0
            and len(event_result.gaps) == 0
            and len(trail_result.tampered) == 0
            and len(trail_result.gaps) == 0
        )

        return AuditIntegrityReport(
            audit_event=event_result,
            audit_trail=trail_result,
            overall_ok=overall_ok,
        )
    finally:
        if owns_connection:
            conn.close()