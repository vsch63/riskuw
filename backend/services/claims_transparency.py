"""
backend/services/claims_transparency.py
────────────────────────────────────────
Claims Underwriting Transparency Service

Implements the evidence-led claim decision and underwriting traceability
design per RiskUW Claims Underwriting Transparency Design doc.

Provides:
- Underwriting snapshot creation at policy issue
- Policy declaration extraction and storage
- Rule result capture for traceability
- Claim document ingestion and evidence extraction
- Declaration vs evidence comparison engine
- Discrepancy review workflow
- Immutable audit trail
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from database import get_conn, release_conn

log = logging.getLogger("uw_platform.claims_transparency")


# ── Data Classes ────────────────────────────────────────────────────────────

@dataclass
class UnderwritingSnapshotInput:
    """Input payload for creating an underwriting snapshot."""
    tenant_id: str
    policy_id: str
    application_id: str
    uw_case_id: str | None
    uw_decision_id: str | None
    product_code: str
    product_version: str | None
    rule_bundle_id: str | None
    rule_bundle_version: str | None
    outcome: str
    risk_class: str | None
    premium_loading_pct: float | None
    exclusions: list[dict]
    conditions: list[dict]
    input_payload: dict  # full evaluation input for hashing
    issue_date: date
    created_by: str


@dataclass
class PolicyDeclarationInput:
    """Individual applicant declaration."""
    snapshot_id: str
    application_id: str
    question_id: str
    question_text: str
    question_version: str
    question_category: str | None
    response_value: Any
    response_display: str | None
    captured_at: datetime
    capture_channel: str | None
    confirmation_ref: str | None
    source_document_id: str | None
    source_page_ref: str | None
    source_excerpt: str | None


@dataclass
class RuleResultInput:
    """Structured rule evaluation result."""
    tenant_id: str
    snapshot_id: str
    rule_id: str
    rule_version: str
    rule_bundle_id: str | None
    rule_category: str | None
    inputs_json: dict
    result_json: dict
    rationale: str | None
    evaluated_by: str | None
    is_override: bool = False
    override_reason: str | None = None
    override_by: str | None = None


@dataclass
class ClaimDocumentInput:
    """Claim document metadata."""
    tenant_id: str
    claim_id: str
    policy_id: str
    document_type: str
    document_subtype: str | None
    original_filename: str | None
    mime_type: str | None
    file_size_bytes: int | None
    storage_bucket: str
    storage_key: str
    storage_region: str | None
    received_from: str | None
    uploaded_by: str
    sensitivity_level: str = "RESTRICTED"
    allowed_roles: list[str] | None = None


@dataclass
class ClaimEvidenceInput:
    """Extracted fact from claim document."""
    tenant_id: str
    claim_id: str
    document_id: str
    fact_type: str
    fact_subtype: str | None
    fact_value: dict
    fact_display: str | None
    page_number: int | None
    section_reference: str | None
    excerpt_text: str | None
    extraction_method: str
    extraction_model: str | None
    confidence_score: float | None
    document_date: date | None
    date_confidence: str | None
    created_by: str
    sensitivity_level: str = "RESTRICTED"


@dataclass
class EvidenceComparisonInput:
    """Comparison between declaration and claim evidence."""
    tenant_id: str
    claim_id: str
    snapshot_id: str
    declaration_id: str
    evidence_id: str
    comparison_result: str
    confidence_score: float | None
    timing_category: str | None
    timing_rationale: str | None
    evidence_reliability: str | None
    question_relevance: bool | None
    underwriting_impact: str | None
    impact_details: dict | None


@dataclass
class ClaimReviewCaseInput:
    """Discrepancy review case."""
    tenant_id: str
    claim_id: str
    policy_id: str
    case_number: str
    title: str
    description: str | None
    assigned_to: str | None
    specialist_reviewers: list[str] | None
    created_by: str
    priority: str = "NORMAL"
    approval_required: bool = True
    approval_threshold: str | None = None
    contestability_months: int | None = None
    is_within_contestability: bool | None = None


# ── Service Functions ───────────────────────────────────────────────────────

def _compute_input_hash(payload: dict) -> str:
    """Compute SHA-256 hash of canonical input payload for integrity."""
    # Sort keys for deterministic hashing
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def create_underwriting_snapshot(inp: UnderwritingSnapshotInput) -> str:
    """
    Create immutable underwriting snapshot at policy issue.
    Called from persist_canonical_case after UW decision is finalized.
    """
    input_hash = _compute_input_hash(inp.input_payload)

    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO underwriting_snapshots (
                tenant_id, policy_id, application_id, uw_case_id, uw_decision_id,
                product_code, product_version, rule_bundle_id, rule_bundle_version,
                outcome, risk_class, premium_loading_pct, exclusions, conditions,
                input_hash, issue_date, created_by
            ) VALUES (
                %s,%s,%s,%s,%s, %s,%s,%s,%s, %s,%s,%s,%s,%s, %s,%s,%s
            )
            ON CONFLICT (tenant_id, policy_id) DO UPDATE SET
                application_id = EXCLUDED.application_id,
                uw_case_id = EXCLUDED.uw_case_id,
                uw_decision_id = EXCLUDED.uw_decision_id,
                product_code = EXCLUDED.product_code,
                product_version = EXCLUDED.product_version,
                rule_bundle_id = EXCLUDED.rule_bundle_id,
                rule_bundle_version = EXCLUDED.rule_bundle_version,
                outcome = EXCLUDED.outcome,
                risk_class = EXCLUDED.risk_class,
                premium_loading_pct = EXCLUDED.premium_loading_pct,
                exclusions = EXCLUDED.exclusions,
                conditions = EXCLUDED.conditions,
                input_hash = EXCLUDED.input_hash,
                issue_date = EXCLUDED.issue_date,
                created_by = EXCLUDED.created_by,
                is_immutable = true,
                corrected_at = NULL,
                corrected_by = NULL,
                correction_reason = NULL
            RETURNING id
            """,
            (
                inp.tenant_id, inp.policy_id, inp.application_id,
                inp.uw_case_id, inp.uw_decision_id,
                inp.product_code, inp.product_version, inp.rule_bundle_id, inp.rule_bundle_version,
                inp.outcome, inp.risk_class, inp.premium_loading_pct,
                json.dumps(inp.exclusions), json.dumps(inp.conditions),
                input_hash, inp.issue_date, inp.created_by,
            ),
        )
        snapshot_id = str(cur.fetchone()[0])
        conn.commit()
        log.info(f"Created underwriting snapshot {snapshot_id} for policy {inp.policy_id}")
        return snapshot_id
    finally:
        cur.close()
        release(conn)


def store_policy_declarations(declarations: list[PolicyDeclarationInput]) -> list[str]:
    """Store individual applicant declarations linked to snapshot."""
    if not declarations:
        return []

    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    ids = []
    try:
        for d in declarations:
            cur.execute(
                """
                INSERT INTO policy_declarations (
                    tenant_id, snapshot_id, application_id,
                    question_id, question_text, question_version, question_category,
                    response_value, response_display, captured_at, capture_channel,
                    confirmation_ref, source_document_id, source_page_ref, source_excerpt
                ) VALUES (
                    %s,%s,%s, %s,%s,%s,%s, %s,%s,%s,%s, %s,%s,%s,%s
                )
                ON CONFLICT (snapshot_id, question_id) DO UPDATE SET
                    response_value = EXCLUDED.response_value,
                    response_display = EXCLUDED.response_display,
                    captured_at = EXCLUDED.captured_at,
                    capture_channel = EXCLUDED.capture_channel,
                    confirmation_ref = EXCLUDED.confirmation_ref,
                    source_document_id = EXCLUDED.source_document_id,
                    source_page_ref = EXCLUDED.source_page_ref,
                    source_excerpt = EXCLUDED.source_excerpt
                RETURNING id
                """,
                (
                    d.tenant_id, d.snapshot_id, d.application_id,
                    d.question_id, d.question_text, d.question_version, d.question_category,
                    json.dumps(d.response_value), d.response_display, d.captured_at,
                    d.capture_channel, d.confirmation_ref,
                    d.source_document_id, d.source_page_ref, d.source_excerpt,
                ),
            )
            ids.append(str(cur.fetchone()[0]))
        conn.commit()
        log.info(f"Stored {len(ids)} policy declarations for snapshot {declarations[0].snapshot_id}")
        return ids
    finally:
        cur.close()
        release(conn)


def store_rule_results(results: list[RuleResultInput]) -> list[str]:
    """Store structured rule evaluation results for traceability."""
    if not results:
        return []

    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    ids = []
    try:
        for r in results:
            cur.execute(
                """
                INSERT INTO rule_results (
                    tenant_id, snapshot_id,
                    rule_id, rule_version, rule_bundle_id, rule_category,
                    inputs_json, result_json, rationale, evaluated_by,
                    is_override, override_reason, override_by
                ) VALUES (
                    %s,%s, %s,%s,%s,%s, %s,%s,%s,%s, %s,%s,%s
                )
                ON CONFLICT (snapshot_id, rule_id) DO UPDATE SET
                    rule_version = EXCLUDED.rule_version,
                    rule_bundle_id = EXCLUDED.rule_bundle_id,
                    rule_category = EXCLUDED.rule_category,
                    inputs_json = EXCLUDED.inputs_json,
                    result_json = EXCLUDED.result_json,
                    rationale = EXCLUDED.rationale,
                    evaluated_by = EXCLUDED.evaluated_by,
                    is_override = EXCLUDED.is_override,
                    override_reason = EXCLUDED.override_reason,
                    override_by = EXCLUDED.override_by,
                    override_at = CASE WHEN EXCLUDED.is_override THEN now() ELSE rule_results.override_at END
                RETURNING id
                """,
                (
                    r.tenant_id, r.snapshot_id,
                    r.rule_id, r.rule_version, r.rule_bundle_id, r.rule_category,
                    json.dumps(r.inputs_json), json.dumps(r.result_json),
                    r.rationale, r.evaluated_by,
                    r.is_override, r.override_reason, r.override_by,
                ),
            )
            ids.append(str(cur.fetchone()[0]))
        conn.commit()
        log.info(f"Stored {len(ids)} rule results for snapshot {results[0].snapshot_id}")
        return ids
    finally:
        cur.close()
        release(conn)


def create_claim_document(inp: ClaimDocumentInput) -> str:
    """Register a claim document with metadata."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO claim_documents (
                tenant_id, claim_id, policy_id,
                document_type, document_subtype, original_filename,
                mime_type, file_size_bytes,
                storage_bucket, storage_key, storage_region,
                received_from, uploaded_by,
                sensitivity_level, allowed_roles
            ) VALUES (
                %s,%s,%s, %s,%s,%s, %s,%s, %s,%s,%s, %s,%s, %s,%s
            )
            RETURNING id
            """,
            (
                inp.tenant_id, inp.claim_id, inp.policy_id,
                inp.document_type, inp.document_subtype, inp.original_filename,
                inp.mime_type, inp.file_size_bytes,
                inp.storage_bucket, inp.storage_key, inp.storage_region,
                inp.received_from, inp.uploaded_by,
                inp.sensitivity_level, inp.allowed_roles or ['claims_user','claims_supervisor','medical_reviewer','underwriter'],
            ),
        )
        doc_id = str(cur.fetchone()[0])
        conn.commit()
        log.info(f"Registered claim document {doc_id} for claim {inp.claim_id}")
        return doc_id
    finally:
        cur.close()
        release(conn)


def create_claim_evidence(inp: ClaimEvidenceInput) -> str:
    """Store extracted evidence from claim document."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO claim_evidence (
                tenant_id, claim_id, document_id,
                fact_type, fact_subtype, fact_value, fact_display,
                page_number, section_reference, excerpt_text,
                extraction_method, extraction_model, confidence_score,
                is_verified, document_date, date_confidence,
                sensitivity_level, created_by
            ) VALUES (
                %s,%s,%s, %s,%s,%s,%s, %s,%s,%s, %s,%s,%s, %s,%s,%s, %s,%s
            )
            RETURNING id
            """,
            (
                inp.tenant_id, inp.claim_id, inp.document_id,
                inp.fact_type, inp.fact_subtype, json.dumps(inp.fact_value), inp.fact_display,
                inp.page_number, inp.section_reference, inp.excerpt_text,
                inp.extraction_method, inp.extraction_model, inp.confidence_score,
                False, inp.document_date, inp.date_confidence,
                inp.sensitivity_level, inp.created_by,
            ),
        )
        ev_id = str(cur.fetchone()[0])
        conn.commit()
        log.info(f"Created claim evidence {ev_id} for document {inp.document_id}")
        return ev_id
    finally:
        cur.close()
        release(conn)


def create_evidence_comparison(inp: EvidenceComparisonInput) -> str:
    """Create comparison between declaration and claim evidence."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO evidence_comparisons (
                tenant_id, claim_id, snapshot_id, declaration_id, evidence_id,
                comparison_result, confidence_score,
                timing_category, timing_rationale,
                evidence_reliability, question_relevance,
                underwriting_impact, impact_details
            ) VALUES (
                %s,%s,%s,%s,%s, %s,%s, %s,%s, %s,%s, %s,%s
            )
            ON CONFLICT (declaration_id, evidence_id) DO UPDATE SET
                comparison_result = EXCLUDED.comparison_result,
                confidence_score = EXCLUDED.confidence_score,
                timing_category = EXCLUDED.timing_category,
                timing_rationale = EXCLUDED.timing_rationale,
                evidence_reliability = EXCLUDED.evidence_reliability,
                question_relevance = EXCLUDED.question_relevance,
                underwriting_impact = EXCLUDED.underwriting_impact,
                impact_details = EXCLUDED.impact_details
            RETURNING id
            """,
            (
                inp.tenant_id, inp.claim_id, inp.snapshot_id,
                inp.declaration_id, inp.evidence_id,
                inp.comparison_result, inp.confidence_score,
                inp.timing_category, inp.timing_rationale,
                inp.evidence_reliability, inp.question_relevance,
                inp.underwriting_impact, json.dumps(inp.impact_details) if inp.impact_details else None,
            ),
        )
        comp_id = str(cur.fetchone()[0])
        conn.commit()
        log.info(f"Created evidence comparison {comp_id}")
        return comp_id
    finally:
        cur.close()
        release(conn)


def create_claim_review_case(inp: ClaimReviewCaseInput) -> str:
    """Create a discrepancy review case."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO claim_review_cases (
                tenant_id, claim_id, policy_id,
                case_number, title, description,
                status, priority,
                assigned_to, assigned_at, specialist_reviewers,
                approval_required, approval_threshold,
                contestability_months, is_within_contestability,
                created_by
            ) VALUES (
                %s,%s,%s, %s,%s,%s, %s,%s, %s,%s,%s, %s,%s, %s,%s, %s
            )
            RETURNING id
            """,
            (
                inp.tenant_id, inp.claim_id, inp.policy_id,
                inp.case_number, inp.title, inp.description,
                'OPEN', inp.priority,
                inp.assigned_to, datetime.utcnow() if inp.assigned_to else None,
                inp.specialist_reviewers or [],
                inp.approval_required, inp.approval_threshold,
                inp.contestability_months, inp.is_within_contestability,
                inp.created_by,
            ),
        )
        case_id = str(cur.fetchone()[0])
        conn.commit()
        log.info(f"Created claim review case {case_id} ({inp.case_number})")
        return case_id
    finally:
        cur.close()
        release(conn)


def link_comparison_to_review_case(review_case_id: str, comparison_id: str, added_by: str) -> str:
    """Link a comparison to a review case."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO claim_review_comparisons (review_case_id, comparison_id, added_by)
            VALUES (%s, %s, %s)
            ON CONFLICT DO NOTHING
            RETURNING id
            """,
            (review_case_id, comparison_id, added_by),
        )
        row = cur.fetchone()
        conn.commit()
        return str(row[0]) if row else None
    finally:
        cur.close()
        release(conn)


def log_audit_event(
    tenant_id: str,
    claim_id: str,
    actor_id: str,
    actor_role: str | None,
    action: str,
    object_type: str,
    object_id: str,
    before_hash: str | None = None,
    after_hash: str | None = None,
    change_summary: str | None = None,
    reason: str | None = None,
    correlation_id: str | None = None,
    actor_ip: str | None = None,
) -> int:
    """Log immutable audit event."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            """
            INSERT INTO claim_audit_events (
                tenant_id, claim_id, actor_id, actor_role, actor_ip,
                action, object_type, object_id,
                before_hash, after_hash, change_summary,
                reason, correlation_id
            ) VALUES (
                %s,%s,%s,%s,%s, %s,%s,%s, %s,%s,%s, %s,%s
            )
            RETURNING id
            """,
            (
                tenant_id, claim_id, actor_id, actor_role, actor_ip,
                action, object_type, object_id,
                before_hash, after_hash, change_summary,
                reason, correlation_id,
            ),
        )
        event_id = cur.fetchone()[0]
        conn.commit()
        return event_id
    finally:
        cur.close()
        release(conn)


def get_underwriting_snapshot(tenant_id: str, policy_id: str) -> dict | None:
    """Retrieve underwriting snapshot for a policy."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM underwriting_snapshots WHERE tenant_id=%s AND policy_id=%s",
            (tenant_id, policy_id),
        )
        row = cur.fetchone()
        if row:
            return dict(row)
        return None
    finally:
        cur.close()
        release(conn)


def get_policy_declarations(snapshot_id: str) -> list[dict]:
    """Retrieve all declarations for a snapshot."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM policy_declarations WHERE snapshot_id=%s ORDER BY captured_at",
            (snapshot_id,),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        release(conn)


def get_rule_results(snapshot_id: str) -> list[dict]:
    """Retrieve all rule results for a snapshot."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM rule_results WHERE snapshot_id=%s ORDER BY evaluated_at",
            (snapshot_id,),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        release(conn)


def get_claim_documents(tenant_id: str, claim_id: str) -> list[dict]:
    """Retrieve all documents for a claim."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM claim_documents WHERE tenant_id=%s AND claim_id=%s ORDER BY received_at DESC",
            (tenant_id, claim_id),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        release(conn)


def get_claim_evidence(tenant_id: str, claim_id: str) -> list[dict]:
    """Retrieve all evidence for a claim."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM claim_evidence WHERE tenant_id=%s AND claim_id=%s ORDER BY document_date DESC NULLS LAST",
            (tenant_id, claim_id),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        release(conn)


def get_evidence_comparisons(tenant_id: str, claim_id: str) -> list[dict]:
    """Retrieve all comparisons for a claim."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM evidence_comparisons WHERE tenant_id=%s AND claim_id=%s ORDER BY created_at",
            (tenant_id, claim_id),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        release(conn)


def get_claim_review_cases(tenant_id: str, claim_id: str) -> list[dict]:
    """Retrieve all review cases for a claim."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM claim_review_cases WHERE tenant_id=%s AND claim_id=%s ORDER BY created_at DESC",
            (tenant_id, claim_id),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        release(conn)


def get_audit_events(tenant_id: str, claim_id: str, limit: int = 100) -> list[dict]:
    """Retrieve audit events for a claim."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            "SELECT * FROM claim_audit_events WHERE tenant_id=%s AND claim_id=%s ORDER BY occurred_at DESC LIMIT %s",
            (tenant_id, claim_id, limit),
        )
        return [dict(r) for r in cur.fetchall()]
    finally:
        cur.close()
        release(conn)


def get_policy_id_for_claim(tenant_id: str, claim_id: str) -> str | None:
    """
    Resolve claim_id to policy_id by looking up claim_documents.
    Returns the policy_id associated with the claim, or None if not found.
    """
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT DISTINCT policy_id FROM claim_documents
            WHERE tenant_id=%s AND claim_id=%s
            LIMIT 1
            """,
            (tenant_id, claim_id),
        )
        row = cur.fetchone()
        return str(row["policy_id"]) if row else None
    finally:
        cur.close()
        release(conn)


def get_claim_by_policy_number(tenant_id: str, policy_number: str) -> dict | None:
    """
    Look up claim_id(s) by policy number.
    Returns the claim info from claim_documents linked to the policy.
    """
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        # First get the policy_id from the policy table
        cur.execute(
            """
            SELECT id FROM policy WHERE tenant_id=%s AND policy_number=%s
            """,
            (tenant_id, policy_number),
        )
        policy_row = cur.fetchone()
        if not policy_row:
            return None
        policy_id = str(policy_row["id"])

        # Now find claim documents linked to this policy
        cur.execute(
            """
            SELECT DISTINCT claim_id FROM claim_documents
            WHERE tenant_id=%s AND policy_id=%s
            LIMIT 1
            """,
            (tenant_id, policy_id),
        )
        claim_row = cur.fetchone()
        if not claim_row:
            # Policy exists but no claim documents linked yet
            return {"policy_id": policy_id, "claim_id": None}

        claim_id = str(claim_row["claim_id"])

        # Get additional claim details if available
        cur.execute(
            """
            SELECT claim_id, document_type, original_filename, received_at
            FROM claim_documents
            WHERE tenant_id=%s AND claim_id=%s
            ORDER BY received_at DESC
            LIMIT 10
            """,
            (tenant_id, claim_id),
        )
        documents = [dict(r) for r in cur.fetchall()]

        return {
            "policy_id": policy_id,
            "claim_id": claim_id,
            "documents": documents,
        }
    finally:
        cur.close()
        release(conn)


def update_review_case_status(
    case_id: str,
    status: str,
    actor_id: str,
    rationale: str | None = None,
    materiality_factors: dict | None = None,
    materiality_conclusion: str | None = None,
    materiality_rationale: str | None = None,
    recommendation: str | None = None,
    recommendation_rationale: str | None = None,
    approval_decision: str | None = None,
    approval_rationale: str | None = None,
    final_outcome: str | None = None,
    outcome_rationale: str | None = None,
) -> bool:
    """Update review case with review progress."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        updates = ["status = %s", "updated_at = now()"]
        params = [status]

        if materiality_factors is not None:
            updates.append("materiality_factors = %s")
            params.append(json.dumps(materiality_factors))
        if materiality_conclusion is not None:
            updates.append("materiality_conclusion = %s")
            params.append(materiality_conclusion)
        if materiality_rationale is not None:
            updates.append("materiality_rationale = %s")
            params.append(materiality_rationale)
        if recommendation is not None:
            updates.append("recommendation = %s")
            params.append(recommendation)
        if recommendation_rationale is not None:
            updates.append("recommendation_rationale = %s")
            params.append(recommendation_rationale)
        if approval_decision is not None:
            updates.append("approval_decision = %s")
            params.append(approval_decision)
            updates.append("approved_by = %s")
            params.append(actor_id)
            updates.append("approved_at = now()")
            updates.append("approval_rationale = %s")
            params.append(approval_rationale or "")
        if final_outcome is not None:
            updates.append("final_outcome = %s")
            params.append(final_outcome)
            updates.append("outcome_by = %s")
            params.append(actor_id)
            updates.append("outcome_at = now()")
            updates.append("outcome_rationale = %s")
            params.append(outcome_rationale or "")
            updates.append("status = 'CLOSED'")
            updates.append("closed_at = now()")

        params.append(case_id)
        cur.execute(
            f"UPDATE claim_review_cases SET {', '.join(updates)} WHERE id = %s",
            params,
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        cur.close()
        release(conn)


def update_comparison_review(
    comparison_id: str,
    reviewer_status: str,
    reviewer_rationale: str | None,
    reviewed_by: str,
    evidence_reliability: str | None = None,
    question_relevance: bool | None = None,
    underwriting_impact: str | None = None,
    impact_details: dict | None = None,
) -> bool:
    """Update comparison with reviewer conclusion."""
    conn, release = get_conn(), release_conn
    cur = conn.cursor()
    try:
        updates = [
            "reviewer_status = %s",
            "reviewer_rationale = %s",
            "reviewed_by = %s",
            "reviewed_at = now()",
        ]
        params = [reviewer_status, reviewer_rationale, reviewed_by]

        if evidence_reliability is not None:
            updates.append("evidence_reliability = %s")
            params.append(evidence_reliability)
        if question_relevance is not None:
            updates.append("question_relevance = %s")
            params.append(question_relevance)
        if underwriting_impact is not None:
            updates.append("underwriting_impact = %s")
            params.append(underwriting_impact)
        if impact_details is not None:
            updates.append("impact_details = %s")
            params.append(json.dumps(impact_details))

        params.append(comparison_id)
        cur.execute(
            f"UPDATE evidence_comparisons SET {', '.join(updates)} WHERE id = %s",
            params,
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        cur.close()
        release(conn)