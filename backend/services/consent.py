"""
backend/services/consent.py
───────────────────────────
Consent Management Service for DPDP/IRDAI/GDPR Compliance (Task 8).

Manages granular consent per applicant, per purpose with versioning and audit trail.
Supports:
- Consent Purpose Registry (standard purposes with legal basis)
- Consent Request lifecycle (grant, withdraw, expire)
- Consent Log (immutable audit trail)
- Consent Policy Versioning (tenant-specific consent forms)
- Integration with tenant_compliance_config.consent_required/consent_version
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Optional, List, Dict, Any
from uuid import UUID, uuid4

import psycopg2
from psycopg2.extras import RealDictCursor


class ConsentStatus(str, Enum):
    """Consent request status values."""
    GRANTED = "GRANTED"
    WITHDRAWN = "WITHDRAWN"
    EXPIRED = "EXPIRED"
    PENDING = "PENDING"


class ConsentMethod(str, Enum):
    """How consent was obtained."""
    WEB_FORM = "WEB_FORM"
    API = "API"
    PAPER = "PAPER"
    VOICE = "VOICE"
    IMPLIED = "IMPLIED"


class LegalBasis(str, Enum):
    """GDPR/DPDP legal bases for processing."""
    CONSENT = "CONSENT"
    CONTRACT = "CONTRACT"
    LEGAL_OBLIGATION = "LEGAL_OBLIGATION"
    VITAL_INTERESTS = "VITAL_INTERESTS"
    PUBLIC_TASK = "PUBLIC_TASK"
    LEGITIMATE_INTEREST = "LEGITIMATE_INTEREST"


# ──────────────────────────────────────────────────────────────────────────────
# Data Classes
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class ConsentPurpose:
    """Consent purpose from registry."""
    id: UUID
    code: str
    name: str
    description: Optional[str]
    legal_basis: str
    is_required: bool
    display_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime
    created_by: Optional[str] = None
    updated_by: Optional[str] = None


@dataclass
class ConsentRequest:
    """Individual consent grant/withdrawal."""
    id: UUID
    tenant_id: UUID
    applicant_ref: str
    purpose_code: str
    status: ConsentStatus
    consent_version: str
    method: ConsentMethod
    granted_at: Optional[datetime]
    withdrawn_at: Optional[datetime]
    expires_at: Optional[datetime]
    ip_address: Optional[str]
    user_agent: Optional[str]
    evidence_ref: Optional[str]
    notes: Optional[str]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime
    updated_by: Optional[str] = None


@dataclass
class ConsentLogEntry:
    """Immutable audit log entry."""
    id: UUID
    consent_request_id: UUID
    tenant_id: UUID
    applicant_ref: str
    purpose_code: str
    previous_status: Optional[str]
    new_status: str
    changed_by: str
    change_reason: Optional[str]
    change_method: Optional[str]
    ip_address: Optional[str]
    user_agent: Optional[str]
    created_at: datetime


@dataclass
class ConsentPolicyVersion:
    """Tenant-specific consent policy version."""
    id: UUID
    tenant_id: UUID
    version: str
    title: str
    content: str
    purposes: List[str]
    effective_from: date
    effective_to: Optional[date]
    is_active: bool
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime
    updated_by: Optional[str] = None


@dataclass
class ApplicantConsentSummary:
    """Summary of all consent for an applicant."""
    applicant_ref: str
    tenant_id: UUID
    purposes: List[Dict[str, Any]]
    has_required_consent: bool
    missing_required: List[str]
    policy_version: Optional[str]
    updated_at: datetime


# ──────────────────────────────────────────────────────────────────────────────
# ConsentManager
# ──────────────────────────────────────────────────────────────────────────────

class ConsentManager:
    """Core consent management operations."""

    def __init__(self, db_url: Optional[str] = None):
        self.db_url = db_url or os.environ.get("DATABASE_URL")
        if not self.db_url:
            raise ValueError("DATABASE_URL not configured")

    # ── Connection ────────────────────────────────────────────────────────────

    def _conn(self):
        return psycopg2.connect(self.db_url, cursor_factory=RealDictCursor)

    # ── Consent Purpose Registry ──────────────────────────────────────────────

    def get_purposes(self, active_only: bool = True) -> List[ConsentPurpose]:
        """Get all consent purposes from registry."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                sql = "SELECT * FROM consent_purpose"
                if active_only:
                    sql += " WHERE is_active = true"
                sql += " ORDER BY display_order, code"
                cur.execute(sql)
                return [ConsentPurpose(**row) for row in cur.fetchall()]

    def get_purpose(self, code: str) -> Optional[ConsentPurpose]:
        """Get a single consent purpose by code."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM consent_purpose WHERE code = %s", (code,))
                row = cur.fetchone()
                return ConsentPurpose(**row) if row else None

    def create_purpose(
        self,
        code: str,
        name: str,
        description: Optional[str],
        legal_basis: str,
        is_required: bool = False,
        display_order: int = 0,
        created_by: Optional[str] = None,
    ) -> ConsentPurpose:
        """Create a new consent purpose (admin only)."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO consent_purpose (code, name, description, legal_basis, is_required, display_order, created_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                """, (code.upper(), name, description, legal_basis, is_required, display_order, created_by))
                row = cur.fetchone()
                conn.commit()
                return ConsentPurpose(**row)

    def update_purpose(
        self,
        code: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
        legal_basis: Optional[str] = None,
        is_required: Optional[bool] = None,
        display_order: Optional[int] = None,
        is_active: Optional[bool] = None,
    ) -> Optional[ConsentPurpose]:
        """Update a consent purpose."""
        updates = []
        params = []
        if name is not None:
            updates.append("name = %s"); params.append(name)
        if description is not None:
            updates.append("description = %s"); params.append(description)
        if legal_basis is not None:
            updates.append("legal_basis = %s"); params.append(legal_basis)
        if is_required is not None:
            updates.append("is_required = %s"); params.append(is_required)
        if display_order is not None:
            updates.append("display_order = %s"); params.append(display_order)
        if is_active is not None:
            updates.append("is_active = %s"); params.append(is_active)
        if not updates:
            return self.get_purpose(code)
        updates.append("updated_at = NOW()")
        params.append(code)
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute(f"""
                    UPDATE consent_purpose SET {', '.join(updates)} WHERE code = %s RETURNING *
                """, params)
                row = cur.fetchone()
                conn.commit()
                return ConsentPurpose(**row) if row else None

    # ── Consent Requests ──────────────────────────────────────────────────────

    def grant_consent(
        self,
        tenant_id: UUID,
        applicant_ref: str,
        purpose_code: str,
        consent_version: str = "1.0",
        method: ConsentMethod = ConsentMethod.WEB_FORM,
        granted_at: Optional[datetime] = None,
        expires_at: Optional[datetime] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        evidence_ref: Optional[str] = None,
        notes: Optional[str] = None,
        created_by: Optional[str] = None,
    ) -> ConsentRequest:
        """Grant consent for an applicant for a specific purpose.

        If consent already exists and is GRANTED, returns existing.
        If consent exists but was WITHDRAWN/EXPIRED, creates new GRANTED record.
        """
        purpose = self.get_purpose(purpose_code)
        if not purpose:
            raise ValueError(f"Invalid consent purpose: {purpose_code}")

        now = granted_at or datetime.now()

        with self._conn() as conn:
            with conn.cursor() as cur:
                # Check for existing consent
                cur.execute("""
                    SELECT * FROM consent_request
                    WHERE tenant_id = %s AND applicant_ref = %s AND purpose_code = %s
                    ORDER BY created_at DESC LIMIT 1
                """, (tenant_id, applicant_ref, purpose_code))
                existing = cur.fetchone()

                if existing and existing["status"] == ConsentStatus.GRANTED.value:
                    # Already granted, return existing
                    row = dict(existing)
                    row["status"] = ConsentStatus(row["status"])
                    row["method"] = ConsentMethod(row["method"])
                    return ConsentRequest(**row)

                # Insert new consent request
                cur.execute("""
                    INSERT INTO consent_request (
                        tenant_id, applicant_ref, purpose_code, status, consent_version,
                        method, granted_at, expires_at, ip_address, user_agent,
                        evidence_ref, notes, created_by
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                """, (
                    tenant_id, applicant_ref, purpose_code,
                    ConsentStatus.GRANTED.value, consent_version, method.value,
                    now, expires_at, ip_address, user_agent,
                    evidence_ref, notes, created_by or applicant_ref
                ))
                row = cur.fetchone()
                new_id = row["id"]

                # Log the change
                cur.execute("""
                    INSERT INTO consent_log (
                        consent_request_id, tenant_id, applicant_ref, purpose_code,
                        previous_status, new_status, changed_by, change_reason,
                        change_method, ip_address, user_agent
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    new_id, tenant_id, applicant_ref, purpose_code,
                    existing["status"] if existing else None,
                    ConsentStatus.GRANTED.value,
                    created_by or applicant_ref,
                    "Consent granted",
                    method.value,
                    ip_address, user_agent
                ))
                conn.commit()
                row = dict(row)
                row["status"] = ConsentStatus(row["status"])
                row["method"] = ConsentMethod(row["method"])
                return ConsentRequest(**row)

    def withdraw_consent(
        self,
        tenant_id: UUID,
        applicant_ref: str,
        purpose_code: str,
        withdrawn_by: str,
        reason: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> ConsentRequest:
        """Withdraw consent for an applicant for a specific purpose.

        Fails if purpose is_required (cannot withdraw required consent).
        """
        purpose = self.get_purpose(purpose_code)
        if not purpose:
            raise ValueError(f"Invalid consent purpose: {purpose_code}")
        if purpose.is_required:
            raise ValueError(f"Cannot withdraw required consent: {purpose_code}")

        with self._conn() as conn:
            with conn.cursor() as cur:
                # Get current consent
                cur.execute("""
                    SELECT * FROM consent_request
                    WHERE tenant_id = %s AND applicant_ref = %s AND purpose_code = %s
                    ORDER BY created_at DESC LIMIT 1
                """, (tenant_id, applicant_ref, purpose_code))
                existing = cur.fetchone()

                if not existing:
                    raise ValueError(f"No consent found for applicant {applicant_ref}, purpose {purpose_code}")

                if existing["status"] == ConsentStatus.WITHDRAWN.value:
                    row = dict(existing)
                    row["status"] = ConsentStatus(row["status"])
                    row["method"] = ConsentMethod(row["method"])
                    return ConsentRequest(**row)

                # Update to withdrawn
                cur.execute("""
                    UPDATE consent_request
                    SET status = %s, withdrawn_at = NOW(), updated_at = NOW()
                    WHERE id = %s
                    RETURNING *
                """, (ConsentStatus.WITHDRAWN.value, existing["id"]))
                row = cur.fetchone()

                # Log the change
                cur.execute("""
                    INSERT INTO consent_log (
                        consent_request_id, tenant_id, applicant_ref, purpose_code,
                        previous_status, new_status, changed_by, change_reason,
                        change_method, ip_address, user_agent
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """, (
                    existing["id"], tenant_id, applicant_ref, purpose_code,
                    existing["status"], ConsentStatus.WITHDRAWN.value,
                    withdrawn_by, reason or "Consent withdrawn by applicant",
                    "API", ip_address, user_agent
                ))
                conn.commit()
                row = dict(row)
                row["status"] = ConsentStatus(row["status"])
                row["method"] = ConsentMethod(row["method"])
                return ConsentRequest(**row)

    def expire_consent(
        self,
        tenant_id: UUID,
        applicant_ref: str,
        purpose_code: str,
        expired_by: str = "SYSTEM",
    ) -> Optional[ConsentRequest]:
        """Mark consent as expired (typically run by scheduled job)."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE consent_request
                    SET status = %s, updated_at = NOW()
                    WHERE tenant_id = %s AND applicant_ref = %s AND purpose_code = %s
                      AND status = %s AND expires_at IS NOT NULL AND expires_at < NOW()
                    RETURNING *
                """, (ConsentStatus.EXPIRED.value, tenant_id, applicant_ref, purpose_code, ConsentStatus.GRANTED.value))
                row = cur.fetchone()
                if row:
                    cur.execute("""
                        INSERT INTO consent_log (
                            consent_request_id, tenant_id, applicant_ref, purpose_code,
                            previous_status, new_status, changed_by, change_reason,
                            change_method
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (
                        row["id"], tenant_id, applicant_ref, purpose_code,
                        ConsentStatus.GRANTED.value, ConsentStatus.EXPIRED.value,
                        expired_by, "Consent expired", "SYSTEM"
                    ))
                    conn.commit()
                    row = dict(row)
                    row["status"] = ConsentStatus(row["status"])
                    row["method"] = ConsentMethod(row["method"])
                    return ConsentRequest(**row)
                return None

    def get_consent(
        self,
        tenant_id: UUID,
        applicant_ref: str,
        purpose_code: str,
    ) -> Optional[ConsentRequest]:
        """Get current consent status for applicant/purpose."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT * FROM consent_request
                    WHERE tenant_id = %s AND applicant_ref = %s AND purpose_code = %s
                    ORDER BY created_at DESC LIMIT 1
                """, (tenant_id, applicant_ref, purpose_code))
                row = cur.fetchone()
                if row:
                    row = dict(row)
                    row["status"] = ConsentStatus(row["status"])
                    row["method"] = ConsentMethod(row["method"])
                    return ConsentRequest(**row)
                return None

    def list_consent_requests(
        self,
        tenant_id: UUID,
        applicant_ref: Optional[str] = None,
        purpose_code: Optional[str] = None,
        status: Optional[ConsentStatus] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[ConsentRequest]:
        """List consent requests with filters."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                sql = "SELECT * FROM consent_request WHERE tenant_id = %s"
                params = [tenant_id]
                if applicant_ref:
                    sql += " AND applicant_ref = %s"; params.append(applicant_ref)
                if purpose_code:
                    sql += " AND purpose_code = %s"; params.append(purpose_code)
                if status:
                    sql += " AND status = %s"; params.append(status.value)
                sql += " ORDER BY created_at DESC LIMIT %s OFFSET %s"
                params.extend([limit, offset])
                cur.execute(sql, params)
                results = []
                for row in cur.fetchall():
                    row = dict(row)
                    row["status"] = ConsentStatus(row["status"])
                    row["method"] = ConsentMethod(row["method"])
                    results.append(ConsentRequest(**row))
                return results

    def get_applicant_consent_summary(
        self,
        tenant_id: UUID,
        applicant_ref: str,
    ) -> ApplicantConsentSummary:
        """Get complete consent summary for an applicant."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                # Get all purposes
                purposes = self.get_purposes(active_only=True)

                # Get current consent for each purpose
                cur.execute("""
                    SELECT DISTINCT ON (purpose_code) purpose_code, status, consent_version, granted_at, withdrawn_at, expires_at, updated_at
                    FROM consent_request
                    WHERE tenant_id = %s AND applicant_ref = %s
                    ORDER BY purpose_code, created_at DESC
                """, (tenant_id, applicant_ref))
                consents = {row["purpose_code"]: row for row in cur.fetchall()}

                # Build purpose summaries
                purpose_summaries = []
                missing_required = []
                has_required = True

                for purpose in purposes:
                    consent = consents.get(purpose.code)
                    purpose_summaries.append({
                        "purpose_code": purpose.code,
                        "purpose_name": purpose.name,
                        "legal_basis": purpose.legal_basis,
                        "is_required": purpose.is_required,
                        "status": consent["status"] if consent else "NOT_GRANTED",
                        "consent_version": consent["consent_version"] if consent else None,
                        "granted_at": consent["granted_at"] if consent else None,
                        "withdrawn_at": consent["withdrawn_at"] if consent else None,
                        "expires_at": consent["expires_at"] if consent else None,
                    })
                    if purpose.is_required and (not consent or consent["status"] != ConsentStatus.GRANTED.value):
                        missing_required.append(purpose.code)
                        has_required = False

                # Get active policy version
                cur.execute("""
                    SELECT version FROM consent_policy_version
                    WHERE tenant_id = %s AND is_active = true AND effective_from <= CURRENT_DATE
                    AND (effective_to IS NULL OR effective_to >= CURRENT_DATE)
                    ORDER BY effective_from DESC LIMIT 1
                """, (tenant_id,))
                policy_row = cur.fetchone()
                policy_version = policy_row["version"] if policy_row else None

                updated_at = max([c["updated_at"] for c in consents.values()]) if consents else datetime.now()

                return ApplicantConsentSummary(
                    applicant_ref=applicant_ref,
                    tenant_id=tenant_id,
                    purposes=purpose_summaries,
                    has_required_consent=has_required,
                    missing_required=missing_required,
                    policy_version=policy_version,
                    updated_at=updated_at,
                )

    # ── Consent Log (Audit Trail) ────────────────────────────────────────────

    def get_consent_log(
        self,
        tenant_id: UUID,
        applicant_ref: Optional[str] = None,
        purpose_code: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[ConsentLogEntry]:
        """Get consent audit log entries."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                sql = "SELECT * FROM consent_log WHERE tenant_id = %s"
                params = [tenant_id]
                if applicant_ref:
                    sql += " AND applicant_ref = %s"; params.append(applicant_ref)
                if purpose_code:
                    sql += " AND purpose_code = %s"; params.append(purpose_code)
                sql += " ORDER BY created_at DESC LIMIT %s OFFSET %s"
                params.extend([limit, offset])
                cur.execute(sql, params)
                return [ConsentLogEntry(**row) for row in cur.fetchall()]

    def get_consent_log_for_request(self, consent_request_id: UUID) -> List[ConsentLogEntry]:
        """Get audit log for a specific consent request."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT * FROM consent_log
                    WHERE consent_request_id = %s
                    ORDER BY created_at ASC
                """, (str(consent_request_id),))
                return [ConsentLogEntry(**row) for row in cur.fetchall()]

    # ── Consent Policy Versions ──────────────────────────────────────────────

    def create_policy_version(
        self,
        tenant_id: UUID,
        version: str,
        title: str,
        content: str,
        purposes: List[str],
        effective_from: Optional[date] = None,
        effective_to: Optional[date] = None,
        created_by: Optional[str] = None,
    ) -> ConsentPolicyVersion:
        """Create a new consent policy version for a tenant."""
        # Validate purposes exist
        for p in purposes:
            if not self.get_purpose(p):
                raise ValueError(f"Invalid purpose code: {p}")

        # Deactivate current active version
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE consent_policy_version
                    SET is_active = false, updated_at = NOW()
                    WHERE tenant_id = %s AND is_active = true
                """, (tenant_id,))

                eff_from = effective_from or date.today()
                cur.execute("""
                    INSERT INTO consent_policy_version (
                        tenant_id, version, title, content, purposes,
                        effective_from, effective_to, is_active, created_by
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, true, %s)
                    RETURNING *
                """, (tenant_id, version, title, content, purposes, eff_from, effective_to, created_by))
                row = cur.fetchone()
                conn.commit()
                return ConsentPolicyVersion(**row)

    def get_policy_versions(
        self,
        tenant_id: UUID,
        active_only: bool = False,
    ) -> List[ConsentPolicyVersion]:
        """Get all policy versions for a tenant."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                sql = "SELECT * FROM consent_policy_version WHERE tenant_id = %s"
                params = [tenant_id]
                if active_only:
                    sql += " AND is_active = true"
                sql += " ORDER BY effective_from DESC"
                cur.execute(sql, params)
                return [ConsentPolicyVersion(**row) for row in cur.fetchall()]

    def get_active_policy_version(self, tenant_id: UUID) -> Optional[ConsentPolicyVersion]:
        """Get the currently active policy version for a tenant."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT * FROM consent_policy_version
                    WHERE tenant_id = %s AND is_active = true
                    AND effective_from <= CURRENT_DATE
                    AND (effective_to IS NULL OR effective_to >= CURRENT_DATE)
                    ORDER BY effective_from DESC LIMIT 1
                """, (tenant_id,))
                row = cur.fetchone()
                return ConsentPolicyVersion(**row) if row else None

    # ── Compliance Integration ────────────────────────────────────────────────

    def check_consent_required(self, tenant_id: UUID) -> Dict[str, Any]:
        """Check tenant compliance config for consent requirements."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT consent_required, consent_version
                    FROM tenant_compliance_config
                    WHERE tenant_id = %s
                """, (tenant_id,))
                row = cur.fetchone()
                if not row:
                    return {"consent_required": False, "consent_version": "1.0"}
                return {
                    "consent_required": row["consent_required"],
                    "consent_version": row["consent_version"] or "1.0",
                }

    def set_consent_required(
        self,
        tenant_id: UUID,
        consent_required: bool,
        consent_version: str = "1.0",
    ) -> Dict[str, Any]:
        """Update tenant consent requirements (admin)."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO tenant_compliance_config (tenant_id, consent_required, consent_version)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (tenant_id) DO UPDATE SET
                        consent_required = EXCLUDED.consent_required,
                        consent_version = EXCLUDED.consent_version,
                        updated_at = NOW()
                    RETURNING consent_required, consent_version
                """, (tenant_id, consent_required, consent_version))
                row = cur.fetchone()
                conn.commit()
                return dict(row) if row else {"consent_required": consent_required, "consent_version": consent_version}

    # ── Bulk Operations ──────────────────────────────────────────────────────

    def grant_required_consents(
        self,
        tenant_id: UUID,
        applicant_ref: str,
        consent_version: str,
        method: ConsentMethod = ConsentMethod.WEB_FORM,
        created_by: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> List[ConsentRequest]:
        """Grant all required consents for an applicant at once (onboarding)."""
        purposes = self.get_purposes(active_only=True)
        required = [p for p in purposes if p.is_required]
        results = []
        for purpose in required:
            try:
                req = self.grant_consent(
                    tenant_id=tenant_id,
                    applicant_ref=applicant_ref,
                    purpose_code=purpose.code,
                    consent_version=consent_version,
                    method=method,
                    created_by=created_by or applicant_ref,
                    ip_address=ip_address,
                    user_agent=user_agent,
                )
                results.append(req)
            except ValueError:
                # Already granted
                existing = self.get_consent(tenant_id, applicant_ref, purpose.code)
                if existing:
                    results.append(existing)
        return results

    def withdraw_all_consents(
        self,
        tenant_id: UUID,
        applicant_ref: str,
        withdrawn_by: str,
        reason: str = "All consent withdrawn",
    ) -> List[ConsentRequest]:
        """Withdraw all withdrawable consents for an applicant."""
        with self._conn() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT DISTINCT ON (purpose_code) purpose_code, id
                    FROM consent_request
                    WHERE tenant_id = %s AND applicant_ref = %s AND status = %s
                    ORDER BY purpose_code, created_at DESC
                """, (tenant_id, applicant_ref, ConsentStatus.GRANTED.value))
                current = cur.fetchall()

        results = []
        for row in current:
            purpose = self.get_purpose(row["purpose_code"])
            if purpose and not purpose.is_required:
                try:
                    req = self.withdraw_consent(
                        tenant_id=tenant_id,
                        applicant_ref=applicant_ref,
                        purpose_code=row["purpose_code"],
                        withdrawn_by=withdrawn_by,
                        reason=reason,
                    )
                    results.append(req)
                except ValueError:
                    pass
        return results


# ──────────────────────────────────────────────────────────────────────────────
# Module-level helpers
# ──────────────────────────────────────────────────────────────────────────────

_default_manager: Optional[ConsentManager] = None


def get_consent_manager() -> ConsentManager:
    """Get or create default ConsentManager instance."""
    global _default_manager
    if _default_manager is None:
        _default_manager = ConsentManager()
    return _default_manager