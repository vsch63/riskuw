"""
RiskUW AI Copilot - Canonical Case Context Builder

Builds a versioned, complete case context from the canonical underwriting tables
for use by the Copilot service. All numbers are copied from the database —
no computation is done here.

Version: v1
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from backend.database import get_conn, release_conn


def _row_to_dict(row: Any) -> dict:
    """Convert a RealDictRow to a plain dict."""
    if row is None:
        return {}
    if hasattr(row, "keys"):
        return dict(row)
    return {}


def _decimal_to_str(value: Decimal | None) -> str | None:
    """Convert Decimal to string for JSON serialization."""
    if value is None:
        return None
    return str(value)


async def build_case_context(case_id: str, tenant_id: str) -> dict[str, Any]:
    """
    Build a complete case context for Copilot.

    Queries all relevant tables in a single transaction and returns a structured
    dictionary with schema_version "v1" for forward compatibility.

    Args:
        case_id: UUID of the uw_case
        tenant_id: UUID of the tenant (for RLS)

    Returns:
        Dictionary with all case context sections
    """
    conn = get_conn()
    try:
        cur = conn.cursor()

        # Set tenant context for RLS
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        # 1. Get the base case with application and decision
        cur.execute("""
            SELECT
                c.id as case_id,
                c.case_number,
                c.application_id,
                c.product_type,
                c.status as case_status,
                c.decision_pathway,
                c.product_code,
                c.applicant_age,
                c.face_amount as case_face_amount,
                a.id as application_id,
                a.application_number,
                a.product_type as app_product_type,
                a.product_code as app_product_code,
                a.channel,
                a.applicant_ref,
                a.age,
                a.gender,
                a.state,
                a.citizenship,
                a.face_amount,
                a.coverage_term_yrs,
                a.is_replacement,
                a.status as app_status,
                d.id as decision_id,
                d.outcome,
                d.risk_class,
                d.total_debit_points,
                d.total_credit_points,
                d.net_debit_points,
                d.approved_face_amount,
                d.approved_premium,
                d.decline_reason_code,
                d.adverse_action_text,
                d.findings_json,
                d.is_override,
                d.primary_reason,
                am.full_name,
                am.email,
                am.mobile,
                am.occupation,
                am.annual_income,
                am.medical_profile
            FROM uw_case c
            JOIN application a ON c.application_id = a.id
            LEFT JOIN uw_decision d ON d.case_id = c.id AND d.is_final = true
            LEFT JOIN applicant_master am ON am.applicant_ref = a.applicant_ref AND am.tenant_id = c.tenant_id
            WHERE c.id = %s::uuid AND c.tenant_id = %s::uuid
        """, (case_id, tenant_id))

        base = _row_to_dict(cur.fetchone())
        if not base:
            raise ValueError(f"Case {case_id} not found for tenant {tenant_id}")

        # 2. Get rules_fired from findings_json
        findings = base.get("findings_json") or {}
        rules_fired = findings.get("rules_fired", []) if isinstance(findings, dict) else []

        # 3. Get requirements from case_requirements (via policy_admin_queue)
        cur.execute("""
            SELECT cr.requirement_type, cr.description, cr.status, cr.requested_at, cr.received_at, cr.notes
            FROM case_requirements cr
            JOIN policy_admin_queue paq ON paq.id = cr.case_ref_id
            WHERE paq.case_id = %s AND paq.tenant_id = %s::uuid
            ORDER BY cr.requested_at
        """, (case_id, tenant_id))

        requirements_rows = [_row_to_dict(row) for row in cur.fetchall()]
        open_reqs = [r for r in requirements_rows if r["status"] in ("REQUESTED", "PENDING")]
        received_reqs = [r for r in requirements_rows if r["status"] in ("RECEIVED", "COMPLETED")]

        # 4. Compute exposure using SAR engine logic (reuse existing)
        # For now, we'll extract what's available from the case/decision
        # The full SAR computation requires benefit lines which aren't in the canonical tables directly
        # We'll use the exposure data from the decision if available

        # 5. Build referral reasons from rules_fired + outstanding requirements
        # First format the rules to normalize the schema
        formatted_rules = _format_rules_fired(rules_fired)
        referral_reasons = []

        # From rules_fired with hard_stop = true
        for rule in formatted_rules:
            if rule.get("hard_stop") is True:
                referral_reasons.append({
                    "text": rule.get("rationale") or f"Rule {rule.get('rule_id', 'unknown')} triggered hard stop",
                    "source_ref": f"rule:{rule.get('rule_id', 'unknown')}"
                })

        # From outstanding requirements
        for req in open_reqs:
            referral_reasons.append({
                "text": f"Outstanding requirement: {req.get('requirement_type', 'Unknown')} - {req.get('description', '')}",
                "source_ref": f"requirement:{req.get('requirement_type', 'unknown')}"
            })

        # From decision outcome
        if base.get("outcome") in ("REFERRED", "POSTPONED"):
            if base.get("primary_reason"):
                referral_reasons.append({
                    "text": base["primary_reason"],
                    "source_ref": f"decision:{base.get('decision_id', 'unknown')}"
                })

        # 6. Get authority limits (from configuration or defaults)
        # These would come from uw_user or role configuration
        authority_limits = {
            "uw_authority": "1000000",
            "senior_uw_authority": "5000000",
            "ri_authority": "unlimited"
        }

        # 7. Build the complete context
        context = {
            "schema_version": "v1",
            "applicant": {
                "ref": base.get("applicant_ref"),
                "name": base.get("full_name"),
                "age": base.get("age") or base.get("applicant_age"),
                "gender": base.get("gender"),
                "state": base.get("state"),
                "email": base.get("email"),
                "occupation": base.get("occupation"),
                "annual_income": _decimal_to_str(base.get("annual_income")),
            },
            "proposal": {
                "application_id": str(base.get("application_id")) if base.get("application_id") else None,
                "application_number": base.get("application_number"),
                "product_type": base.get("product_type") or base.get("app_product_type"),
                "product_code": base.get("product_code") or base.get("app_product_code"),
                "face_amount": _decimal_to_str(base.get("face_amount") or base.get("case_face_amount")),
                "coverage_term_yrs": base.get("coverage_term_yrs"),
                "channel": base.get("channel"),
                "is_replacement": base.get("is_replacement"),
            },
            "benefits": _get_benefits(cur, case_id, tenant_id),
            "exposure": _build_exposure_section(base, rules_fired),
            "rules_fired": _format_rules_fired(rules_fired),
            "requirements": {
                "open": [_format_requirement(r) for r in open_reqs],
                "received": [_format_requirement(r) for r in received_reqs],
            },
            "decision": {
                "outcome": base.get("outcome"),
                "risk_class": base.get("risk_class"),
                "net_debit_points": base.get("net_debit_points"),
                "approved_premium": _decimal_to_str(base.get("approved_premium")),
                "primary_reason": base.get("primary_reason"),
                "is_override": base.get("is_override"),
            },
            "referral_reasons": referral_reasons,
            "authority_limits": authority_limits,
        }

        cur.close()
        return context

    finally:
        release_conn(conn)


def _get_benefits(cur: Any, case_id: str, tenant_id: str) -> list[dict]:
    """Get benefit lines for the case from proposal/benefit tables."""
    # Try to get from uw_case -> application -> benefit configuration
    # For now, return empty list as benefit details are in product configuration
    # In future, join with uw_proposal_benefit or similar table
    return []


def _build_exposure_section(base: dict, rules_fired: list) -> dict:
    """Build exposure section from available data."""
    # Extract SAR total from decision findings if available
    sar_total = None
    findings = base.get("findings_json") or {}
    if isinstance(findings, dict):
        raw_result = findings.get("raw_result", {})
        if isinstance(raw_result, dict):
            sar_total = raw_result.get("total_sar") or raw_result.get("sar_total")

    # FCL/NML status from rules - use formatted rules for consistent schema
    formatted_rules = _format_rules_fired(rules_fired)
    fcl_status = "NOT_APPLICABLE"
    nml_status = "NOT_APPLICABLE"

    for rule in formatted_rules:
        if isinstance(rule, dict):
            rule_id = str(rule.get("rule_id", "")).upper()
            if "FCL" in rule_id or "FREE_COVER" in rule_id:
                fcl_status = "EXCEEDED" if rule.get("hard_stop") else "WITHIN_LIMIT"
            if "NML" in rule_id or "NON_MEDICAL" in rule_id:
                nml_status = "EXCEEDED" if rule.get("hard_stop") else "WITHIN_LIMIT"

    notes = []
    if sar_total:
        notes.append(f"Total Sum at Risk: {sar_total}")

    return {
        "sar_total": _decimal_to_str(sar_total) if sar_total else "NOT_CALCULATED",
        "fcl_status": fcl_status,
        "nml_status": nml_status,
        "notes": notes,
    }


def _format_rules_fired(rules_fired: list) -> list[dict]:
    """Format rules_fired into standard structure.

    Handles both legacy schema (rule, name, hard_stop, inputs, result, rationale)
    and current schema from findings_json (rule_id, rule_name, category, debit_points).
    """
    formatted = []
    for rule in rules_fired:
        if not isinstance(rule, dict):
            continue

        # Support both schema formats
        rule_id = rule.get("rule_id") or rule.get("rule")
        rule_name = rule.get("rule_name") or rule.get("name") or rule_id
        hard_stop = rule.get("hard_stop", False)
        # If hard_stop not explicitly set, infer from category or debit_points
        if not hard_stop and isinstance(rule.get("category"), str):
            hard_stop = rule["category"] in ("HARD_STOP", "CONFIGURATION_ERROR", "BLOCKING")
        debit_points = rule.get("debit_points", rule.get("points", 0))

        formatted.append({
            "rule_id": rule_id,
            "rule_name": rule_name,
            "hard_stop": hard_stop,
            "debit_points": debit_points,
            "inputs": rule.get("inputs", {}),
            "result": rule.get("result", {}),
            "rationale": rule.get("rationale") or rule.get("reason") or rule.get("rule_name"),
        })
    return formatted


def _format_requirement(req: dict) -> dict:
    """Format requirement into standard structure."""
    return {
        "type": req.get("requirement_type"),
        "description": req.get("description"),
        "status": req.get("status"),
        "requested_at": req.get("requested_at").isoformat() if req.get("requested_at") else None,
        "received_at": req.get("received_at").isoformat() if req.get("received_at") else None,
        "notes": req.get("notes"),
    }