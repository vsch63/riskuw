"""
backend/routers/compliance.py
─────────────────────────────
Data retention, PII registry, erasure requests — DPDP/IRDAI compliance posture.
Per-country, per-tenant. IRDAI (India) mandatory retentions are enforced.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query, Depends
from pydantic import BaseModel, Field
from deps import CurrentUser
from database import get_conn, release_conn
import psycopg2.extras
import json

router = APIRouter(prefix="/compliance", tags=["Compliance"])


# ── Models ────────────────────────────────────────────────────────────────────────

class RetentionPolicyIn(BaseModel):
    country_code: str = Field(..., min_length=3, max_length=3, pattern="^[A-Z]{3}$")
    entity_type: str = Field(..., min_length=1, max_length=60)
    retention_years: int = Field(..., ge=0, le=50)
    legal_basis: str = Field(..., max_length=20)
    is_mandatory: bool = True
    description: Optional[str] = None


class RetentionPolicyOut(BaseModel):
    id: str
    country_code: str
    entity_type: str
    retention_years: int
    legal_basis: str
    is_mandatory: bool
    description: Optional[str]


class PiiFieldIn(BaseModel):
    table_name: str
    column_name: str
    pii_category: str
    sensitivity: str = "HIGH"
    is_direct_identifier: bool = False
    description: Optional[str] = None
    applies_to_countries: Optional[List[str]] = None


class PiiFieldOut(BaseModel):
    id: str
    table_name: str
    column_name: str
    pii_category: str
    sensitivity: str
    is_direct_identifier: bool
    description: Optional[str]
    applies_to_countries: Optional[List[str]]


class ErasureRequestIn(BaseModel):
    applicant_ref: str
    requestor_email: str
    requestor_role: Optional[str] = "DATA_SUBJECT"
    legal_basis: Optional[str] = "DPDP_S12"
    notes: Optional[str] = None


class ErasureRequestOut(BaseModel):
    id: str
    tenant_id: str
    applicant_ref: str
    requestor_email: str
    requestor_role: str
    status: str
    country_code: str
    legal_basis: str
    irdai_override: bool
    irdai_reason: Optional[str]
    requested_at: str
    reviewed_at: Optional[str]
    reviewed_by: Optional[str]
    executed_at: Optional[str]
    executed_by: Optional[str]
    notes: Optional[str]


class TenantComplianceConfigIn(BaseModel):
    dpdp_enabled: Optional[bool] = None
    gdpr_enabled: Optional[bool] = None
    irdai_mode: Optional[str] = None  # AUTO, ENABLED, DISABLED
    retention_override_years: Optional[dict] = None
    encryption_at_rest: Optional[bool] = None
    encryption_in_transit: Optional[bool] = None
    consent_required: Optional[bool] = None
    consent_version: Optional[str] = None


class TenantComplianceConfigOut(BaseModel):
    tenant_id: str
    dpdp_enabled: bool
    gdpr_enabled: bool
    irdai_mode: str
    retention_override_years: Optional[dict]
    encryption_at_rest: bool
    encryption_in_transit: bool
    consent_required: bool
    consent_version: str
    updated_by: Optional[str]
    updated_at: Optional[str]


class RetentionJobLogOut(BaseModel):
    id: str
    tenant_id: str
    entity_type: str
    country_code: str
    retention_years: int
    records_affected: int
    status: str
    error_message: Optional[str]
    started_at: str
    completed_at: Optional[str]


# ── Helpers ──────────────────────────────────────────────────────────────────────

def _get_tenant_country(tenant_id: str, cur) -> str:
    """Get tenant's default_country (ISO-3 alpha-3).
    Tenant table stores alpha-2 (IN, GB, US); convert to alpha-3 (IND, GBR, USA)."""
    alpha2_to_alpha3 = {
        "IN": "IND", "GB": "GBR", "US": "USA", "CA": "CAN", "AU": "AUS",
        "IN": "IND", "GBR": "GBR", "USA": "USA", "CAN": "CAN", "AUS": "AUS",
    }
    cur.execute("SELECT default_country FROM tenant WHERE id = %s::uuid", (tenant_id,))
    row = cur.fetchone()
    cc = row["default_country"] if row else "IN"
    return alpha2_to_alpha3.get(cc.upper(), cc.upper())


def _get_effective_retention(country_code: str, entity_type: str, cur) -> tuple[int, bool]:
    """
    Get effective retention years and whether it's mandatory.
    Falls back to XXX (generic) if no country-specific rule.
    """
    cur.execute("""
        SELECT retention_years, is_mandatory
        FROM data_retention_policy
        WHERE country_code = %s AND entity_type = %s
    """, (country_code, entity_type))
    row = cur.fetchone()
    if row:
        return row["retention_years"], row["is_mandatory"]
    # Fallback to generic
    cur.execute("""
        SELECT retention_years, is_mandatory
        FROM data_retention_policy
        WHERE country_code = 'XXX' AND entity_type = %s
    """, (entity_type,))
    row = cur.fetchone()
    if row:
        return row["retention_years"], row["is_mandatory"]
    return 0, False


def _check_admin(current: CurrentUser) -> None:
    if current.role not in {"admin", "super_admin"}:
        raise HTTPException(403, "Admin role required")


# ── Retention Policy ─────────────────────────────────────────────────────────────

@router.get("/retention-policy")
def list_retention_policies(
    current: CurrentUser,
    country_code: Optional[str] = Query(None, min_length=3, max_length=3),
    entity_type: Optional[str] = Query(None),
):
    """List retention policies. Admin sees all; others see only their country."""
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        conditions = []
        params = []
        if country_code:
            conditions.append("country_code = %s")
            params.append(country_code.upper())
        elif current.role not in {"admin", "super_admin"}:
            conditions.append("country_code = %s")
            params.append(_get_tenant_country(current.tenant_id, cur))
        if entity_type:
            conditions.append("entity_type = %s")
            params.append(entity_type)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        cur.execute(f"SELECT * FROM data_retention_policy{where} ORDER BY country_code, entity_type", params)
        rows = cur.fetchall()
        cur.close()
        return [dict(r) for r in rows]
    finally:
        release_conn(conn)


@router.post("/retention-policy", status_code=201)
def create_retention_policy(
    body: RetentionPolicyIn,
    current: CurrentUser,
):
    """Create retention policy (admin only)."""
    _check_admin(current)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO data_retention_policy (country_code, entity_type, retention_years, legal_basis, is_mandatory, description)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (country_code, entity_type) DO UPDATE SET
                retention_years = EXCLUDED.retention_years,
                legal_basis = EXCLUDED.legal_basis,
                is_mandatory = EXCLUDED.is_mandatory,
                description = EXCLUDED.description,
                updated_at = now()
            RETURNING id
        """, (body.country_code.upper(), body.entity_type, body.retention_years, body.legal_basis, body.is_mandatory, body.description))
        new_id = cur.fetchone()[0]
        conn.commit()
        cur.close()
        return {"id": str(new_id), "status": "created"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, f"Create failed: {e}")
    finally:
        release_conn(conn)


# ── PII Registry ─────────────────────────────────────────────────────────────────

@router.get("/pii-registry")
def list_pii_fields(
    current: CurrentUser,
    table_name: Optional[str] = Query(None),
    country_code: Optional[str] = Query(None, min_length=3, max_length=3),
):
    """List PII fields. Filter by table and optionally by country."""
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        conditions = []
        params = []
        if table_name:
            conditions.append("table_name = %s")
            params.append(table_name)
        if country_code:
            conditions.append("(applies_to_countries IS NULL OR %s = ANY(applies_to_countries))")
            params.append(country_code.upper())
        elif current.role not in {"admin", "super_admin"}:
            # Filter to tenant's country
            cc = _get_tenant_country(current.tenant_id, cur)
            conditions.append("(applies_to_countries IS NULL OR %s = ANY(applies_to_countries))")
            params.append(cc)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        cur.execute(f"SELECT * FROM pii_field_registry{where} ORDER BY table_name, column_name", params)
        rows = cur.fetchall()
        cur.close()
        return [dict(r) for r in rows]
    finally:
        release_conn(conn)


@router.post("/pii-registry", status_code=201)
def create_pii_field(
    body: PiiFieldIn,
    current: CurrentUser,
):
    """Register a PII field (admin only)."""
    _check_admin(current)
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO pii_field_registry (table_name, column_name, pii_category, sensitivity, is_direct_identifier, description, applies_to_countries)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (table_name, column_name) DO UPDATE SET
                pii_category = EXCLUDED.pii_category,
                sensitivity = EXCLUDED.sensitivity,
                is_direct_identifier = EXCLUDED.is_direct_identifier,
                description = EXCLUDED.description,
                applies_to_countries = EXCLUDED.applies_to_countries
            RETURNING id
        """, (body.table_name, body.column_name, body.pii_category, body.sensitivity, body.is_direct_identifier, body.description, body.applies_to_countries))
        new_id = cur.fetchone()[0]
        conn.commit()
        cur.close()
        return {"id": str(new_id), "status": "created"}
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, f"Create failed: {e}")
    finally:
        release_conn(conn)


# ── Erasure Requests (DPDP Section 12 / GDPR Article 17) ────────────────────────

@router.get("/erasure-requests")
def list_erasure_requests(
    current: CurrentUser,
    status: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """List erasure requests for tenant."""
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        conditions = ["tenant_id = %s"]
        params = [current.tenant_id]
        if status:
            conditions.append("status = %s")
            params.append(status)
        where = " WHERE " + " AND ".join(conditions)
        cur.execute(f"""
            SELECT * FROM erasure_request
            {where}
            ORDER BY requested_at DESC
            LIMIT %s OFFSET %s
        """, params + [limit, offset])
        rows = cur.fetchall()
        cur.close()
        return [dict(r) for r in rows]
    finally:
        release_conn(conn)


@router.post("/erasure-requests", status_code=201)
def create_erasure_request(
    body: ErasureRequestIn,
    current: CurrentUser,
):
    """
    Submit a right-to-erasure request.
    Auto-detects IRDAI block based on tenant's country and entity retention.
    """
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # Get tenant's country and compliance config
        cc = _get_tenant_country(current.tenant_id, cur)

        # Check if IRDAI applies (country = IND and irdai_mode != DISABLED)
        cur.execute("SELECT irdai_mode FROM tenant_compliance_config WHERE tenant_id = %s::uuid", (current.tenant_id,))
        config = cur.fetchone()
        irdai_mode = config["irdai_mode"] if config else "AUTO"
        irdai_active = irdai_mode == "ENABLED" or (irdai_mode == "AUTO" and cc == "IND")

        # Determine if any mandatory retention blocks erasure for this applicant
        # Check retention for key entity types that might contain this applicant's data
        irdai_override = False
        irdai_reason = None
        if irdai_active:
            # Check if any IND mandatory retention applies to entities holding applicant data
            cur.execute("""
                SELECT entity_type, retention_years
                FROM data_retention_policy
                WHERE country_code = 'IND' AND is_mandatory = true
            """)
            mandatory_policies = cur.fetchall()
            if mandatory_policies:
                irdai_override = True
                entity_types = [p["entity_type"] for p in mandatory_policies]
                irdai_reason = f"IRDAI mandatory retention applies to: {', '.join(entity_types)} (min {min(p['retention_years'] for p in mandatory_policies)} years)"

        cur.execute("""
            INSERT INTO erasure_request
                (tenant_id, applicant_ref, requestor_email, requestor_role, country_code,
                 legal_basis, irdai_override, irdai_reason, notes, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (
            current.tenant_id, body.applicant_ref, body.requestor_email, body.requestor_role,
            cc, body.legal_basis, irdai_override, irdai_reason, body.notes,
            "BLOCKED_IRDAI" if irdai_override else "PENDING"
        ))
        new_id = cur.fetchone()["id"]
        conn.commit()
        cur.close()
        return {"id": str(new_id), "status": "BLOCKED_IRDAI" if irdai_override else "PENDING", "irdai_override": irdai_override, "irdai_reason": irdai_reason}
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, f"Create failed: {e}")
    finally:
        release_conn(conn)


@router.post("/erasure-requests/{request_id}/review")
def review_erasure_request(
    request_id: str,
    current: CurrentUser,
    approve: bool = Query(...),
    notes: Optional[str] = None,
):
    """Admin reviews an erasure request."""
    _check_admin(current)
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT * FROM erasure_request WHERE id = %s::uuid AND tenant_id = %s::uuid", (request_id, current.tenant_id))
        req = cur.fetchone()
        if not req:
            raise HTTPException(404, "Request not found")
        if req["status"] not in {"PENDING", "REVIEWING"}:
            raise HTTPException(400, f"Cannot review request in status {req['status']}")
        if req["irdai_override"] and approve:
            raise HTTPException(400, "Cannot approve: IRDAI mandatory retention blocks erasure. Use execute with irdai_override=true to acknowledge.")
        new_status = "APPROVED" if approve else "REJECTED"
        cur.execute("""
            UPDATE erasure_request SET status = %s, reviewed_at = NOW(), reviewed_by = %s, notes = COALESCE(%s, notes)
            WHERE id = %s::uuid
        """, (new_status, current.username, notes, request_id))
        conn.commit()
        cur.close()
        return {"status": new_status}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, f"Review failed: {e}")
    finally:
        release_conn(conn)


@router.post("/erasure-requests/{request_id}/execute")
def execute_erasure_request(
    request_id: str,
    current: CurrentUser,
    acknowledge_irdai: bool = Query(False, description="Acknowledge IRDAI override and execute anyway (audited)"),
):
    """Execute an approved erasure request. Requires admin."""
    _check_admin(current)
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT * FROM erasure_request WHERE id = %s::uuid AND tenant_id = %s::uuid", (request_id, current.tenant_id))
        req = cur.fetchone()
        if not req:
            raise HTTPException(404, "Request not found")
        if req["status"] != "APPROVED":
            raise HTTPException(400, "Request must be APPROVED before execution")
        if req["irdai_override"] and not acknowledge_irdai:
            raise HTTPException(400, "IRDAI override active. Pass acknowledge_irdai=true to proceed (will be audited).")

        # TODO: Actual data deletion logic per entity_type
        # This is a stub — real implementation would delete/anonymize PII across tables
        cur.execute("""
            UPDATE erasure_request SET status = 'EXECUTED', executed_at = NOW(), executed_by = %s
            WHERE id = %s::uuid
        """, (current.username, request_id))
        conn.commit()
        cur.close()
        return {"status": "EXECUTED", "note": "Execution stub — actual PII deletion not yet implemented"}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, f"Execute failed: {e}")
    finally:
        release_conn(conn)


# ── Tenant Compliance Config ────────────────────────────────────────────────────

@router.get("/tenant-config")
def get_tenant_compliance_config(current: CurrentUser):
    """Get compliance config for current tenant."""
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("SELECT * FROM tenant_compliance_config WHERE tenant_id = %s::uuid", (current.tenant_id,))
        row = cur.fetchone()
        if not row:
            # Return defaults - get country before closing cursor
            cc = _get_tenant_country(current.tenant_id, cur)
            cur.close()
            return {
                "tenant_id": current.tenant_id,
                "dpdp_enabled": True,
                "gdpr_enabled": False,
                "irdai_mode": "AUTO",
                "retention_override_years": None,
                "encryption_at_rest": True,
                "encryption_in_transit": True,
                "consent_required": True,
                "consent_version": "1.0",
                "updated_by": None,
                "updated_at": None,
            }
        cur.close()
        return dict(row)
    finally:
        release_conn(conn)


@router.put("/tenant-config")
def upsert_tenant_compliance_config(
    body: TenantComplianceConfigIn,
    current: CurrentUser,
):
    """Upsert compliance config for tenant (admin only)."""
    _check_admin(current)
    conn = get_conn()
    try:
        cur = conn.cursor()
        # Build dynamic update - get field names and values
        dump = body.model_dump(exclude_unset=True)
        field_names = list(dump.keys())
        field_values = [json.dumps(dump[f]) if f == "retention_override_years" else dump[f] for f in field_names]
        if not field_names:
            raise HTTPException(400, "No fields to update")

        # Params for INSERT VALUES: tenant_id, field1, field2, ..., updated_by
        params = [current.tenant_id] + field_values + [current.username]

        # ON CONFLICT DO UPDATE uses EXCLUDED.column_name references, not new placeholders
        set_clause = ", ".join(f"{f} = EXCLUDED.{f}" for f in field_names)
        cur.execute(f"""
            INSERT INTO tenant_compliance_config (tenant_id, {", ".join(field_names)}, updated_by, updated_at)
            VALUES (%s, {", ".join(["%s"] * len(field_names))}, %s, NOW())
            ON CONFLICT (tenant_id) DO UPDATE SET
                {set_clause},
                updated_by = EXCLUDED.updated_by,
                updated_at = NOW()
        """, params)
        conn.commit()
        cur.close()
        return {"status": "updated"}
    except HTTPException:
        raise
    except Exception as e:
        conn.rollback()
        raise HTTPException(500, f"Update failed: {e}")
    finally:
        release_conn(conn)


# ── Effective Retention (for UI display) ─────────────────────────────────────────

@router.get("/effective-retention")
def get_effective_retention(
    current: CurrentUser,
    entity_type: Optional[str] = Query(None),
):
    """
    Get effective retention for tenant's country, including any overrides.
    Returns {entity_type: {retention_years, is_mandatory, source, override_applied}}
    """
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cc = _get_tenant_country(current.tenant_id, cur)

        # Get tenant overrides
        cur.execute("SELECT retention_override_years FROM tenant_compliance_config WHERE tenant_id = %s::uuid", (current.tenant_id,))
        config = cur.fetchone()
        overrides = config["retention_override_years"] if config and config["retention_override_years"] else {}

        # Get policies for tenant's country (or all if admin)
        conditions = ["country_code = %s"]
        params = [cc]
        if entity_type:
            conditions.append("entity_type = %s")
            params.append(entity_type)
        where = " WHERE " + " AND ".join(conditions)
        cur.execute(f"SELECT * FROM data_retention_policy{where} ORDER BY entity_type", params)
        policies = cur.fetchall()

        # Also get generic (XXX) fallback for any missing
        cur.execute("SELECT * FROM data_retention_policy WHERE country_code = 'XXX' ORDER BY entity_type")
        generic = {r["entity_type"]: r for r in cur.fetchall()}

        cur.close()

        result = {}
        all_entities = set(p["entity_type"] for p in policies) | set(generic.keys()) | set(overrides.keys())
        for et in sorted(all_entities):
            policy = next((p for p in policies if p["entity_type"] == et), None)
            gen = generic.get(et)
            override_years = overrides.get(et)

            if policy:
                base_years = policy["retention_years"]
                is_mandatory = policy["is_mandatory"]
                legal_basis = policy["legal_basis"]
                source = f"policy:{cc}"
            elif gen:
                base_years = gen["retention_years"]
                is_mandatory = gen["is_mandatory"]
                legal_basis = gen["legal_basis"]
                source = "policy:XXX"
            else:
                base_years = 0
                is_mandatory = False
                legal_basis = "NONE"
                source = "none"

            effective_years = base_years
            override_applied = False
            if override_years and override_years > base_years:
                effective_years = override_years
                override_applied = True
                source += f" + override:{override_years}"

            result[et] = {
                "entity_type": et,
                "retention_years": effective_years,
                "base_retention_years": base_years,
                "is_mandatory": is_mandatory,
                "legal_basis": legal_basis,
                "source": source,
                "override_applied": override_applied,
                "override_years": override_years,
            }
        return result
    finally:
        release_conn(conn)


# ── Retention Job Log ────────────────────────────────────────────────────────────

@router.get("/retention-jobs")
def list_retention_jobs(
    current: CurrentUser,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """List retention job runs for tenant."""
    conn = get_conn()
    try:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute("""
            SELECT * FROM retention_job_log
            WHERE tenant_id = %s::uuid
            ORDER BY started_at DESC
            LIMIT %s OFFSET %s
        """, (current.tenant_id, limit, offset))
        rows = cur.fetchall()
        cur.close()
        return [dict(r) for r in rows]
    finally:
        release_conn(conn)
