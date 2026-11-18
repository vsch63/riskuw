"""Canonical underwriting case persistence.

All online and agent submissions should use this service for the durable
application → case → decision → queue transaction.  Notifications, policy
handoff and other external effects happen after this transaction commits.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timezone
from typing import Any

from services.logging import get_logger

logger = get_logger("canonical_case")


class CanonicalCaseError(RuntimeError):
    """A canonical case could not be committed."""


class IdempotencyConflict(CanonicalCaseError):
    """The same key was reused with a different request."""


def _row_value(row: Any, key: str, index: int = 0):
    if row is None:
        return None
    if hasattr(row, "keys"):
        return row.get(key)
    return row[index]


def _body_dict(body: Any) -> dict:
    if hasattr(body, "model_dump"):
        return body.model_dump(mode="json")
    if isinstance(body, dict):
        return body
    return {
        key: value for key, value in vars(body).items()
        if not key.startswith("_")
    }


def _request_hash(body: Any) -> str:
    encoded = json.dumps(_body_dict(body), default=str, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _full_name(body: Any) -> str | None:
    data = _body_dict(body)
    parts = [data.get("first_name"), data.get("middle_name"), data.get("last_name")]
    value = " ".join(str(part).strip() for part in parts if part not in (None, "")).strip()
    return value or data.get("applicant_name") or data.get("full_name")


def _result_payload(result: dict, *, application_id: str, case_id: str,
                    case_number: str, queue_id: int, idempotency_key: str | None,
                    replayed: bool = False) -> dict:
    payload = dict(result)
    payload.update({
        "case_id": case_id,
        "persisted_application_id": application_id,
        "case_number": case_number,
        "queue_id": queue_id,
        "idempotency_key": idempotency_key,
        "idempotent_replay": replayed,
    })
    return payload


def persist_canonical_case(body: Any, result: dict, current: Any, *,
                          idempotency_key: str | None = None,
                          source: str = "ONLINE") -> dict:
    from services.claims_transparency import (
        create_underwriting_snapshot,
        store_policy_declarations,
        store_rule_results,
        UnderwritingSnapshotInput,
        PolicyDeclarationInput,
        RuleResultInput,
    )
    """Persist one canonical case transaction and return the response payload.

    If ``idempotency_key`` is supplied, a retry with the same tenant/key and
    request body returns the original committed response. Reusing a key with a
    different request is rejected rather than silently creating a new case.
    """
    from database import get_conn, release_conn

    data = _body_dict(body)
    tenant_id = current.tenant_id
    username = current.username
    request_hash = _request_hash(body)
    conn = get_conn()

    try:
        cur = conn.cursor()
        reservation = None
        if idempotency_key:
            cur.execute("""
                INSERT INTO uw_submission_idempotency
                    (id, tenant_id, idempotency_key, request_hash, source, status)
                VALUES (%s::uuid, %s::uuid, %s, %s, %s, 'PENDING')
                ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
                RETURNING id
            """, (str(uuid.uuid4()), tenant_id, idempotency_key, request_hash, source))
            reservation = cur.fetchone()

            if reservation is None:
                cur.execute("""
                    SELECT request_hash, status, response_json
                    FROM uw_submission_idempotency
                    WHERE tenant_id=%s::uuid AND idempotency_key=%s
                    FOR UPDATE
                """, (tenant_id, idempotency_key))
                existing = cur.fetchone()
                if not existing:
                    raise CanonicalCaseError("Idempotency reservation disappeared")
                existing_hash = _row_value(existing, "request_hash")
                if existing_hash != request_hash:
                    raise IdempotencyConflict(
                        "Idempotency-Key was already used with a different request"
                    )
                response_json = _row_value(existing, "response_json")
                if response_json:
                    conn.commit()
                    return _result_payload(
                        response_json,
                        application_id=response_json.get("persisted_application_id", ""),
                        case_id=response_json.get("case_id", ""),
                        case_number=response_json.get("case_number", ""),
                        queue_id=response_json.get("queue_id"),
                        idempotency_key=idempotency_key,
                        replayed=True,
                    )
                raise CanonicalCaseError("A submission with this key is still pending")

        outcome = (result.get("outcome") or "REFERRED").upper()
        if "APPROVED_STP" in outcome or ("INSTANT" in outcome and "DECLINE" not in outcome):
            app_status, case_status, pathway = "APPROVED", "APPROVED", "STRAIGHT_THROUGH"
        elif "APPROVED" in outcome:
            app_status, case_status, pathway = "APPROVED", "APPROVED", "ACCELERATED"
        elif "DECLINED" in outcome:
            app_status, case_status, pathway = "DECLINED", "DECLINED", "INSTANT_DECLINE"
        elif "POSTPONED" in outcome:
            app_status, case_status, pathway = "POSTPONED", "PENDING_REVIEW", "REFERRED"
        else:
            app_status, case_status, pathway = "IN_REVIEW", "PENDING_REVIEW", "REFERRED"

        app_id = str(uuid.uuid4())
        case_id = str(uuid.uuid4())
        decision_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        stamp = now.strftime("%y%m%d%H%M%S%f")[:14]
        app_number = f"APP-{stamp}"
        case_number = f"CASE-{stamp}"
        body_json = json.dumps(data, default=str)

        # Extract agent/broker fields from request body
        agent_id_val = data.get("agent_id")
        agent_name_val = data.get("agent_name")
        agent_code_val = data.get("agent_code")
        broker_id_val = data.get("broker_id")
        broker_name_val = data.get("broker_name")
        broker_code_val = data.get("broker_code")
        # submitted_by_agent: prefer agent_id, fallback to agent_code, else username
        submitted_by_agent_val = agent_id_val or agent_code_val or username

        cur.execute("""
            INSERT INTO application (
                id, application_number, product_type, product_code, channel,
                applicant_ref, age, gender, state, citizenship,
                face_amount, coverage_term_yrs, benefit_term_yrs, premium_term_yrs,
                is_replacement, status,
                submitted_at, raw_payload,
                agent_id, agent_name, submitted_by_agent,
                created_by, updated_by, version, is_deleted, tenant_id
            ) VALUES (
                %s::uuid, %s, %s, %s, %s,
                %s, %s, %s, %s, %s,
                %s, %s, %s, %s, false, %s,
                now(), %s::jsonb,
                %s, %s, %s,
                %s, %s, 1, false, %s::uuid
            )
        """, (
            app_id, app_number, data.get("product_type", "INDIVIDUAL"),
            data.get("product_code"), source, data.get("applicant_ref"),
            data.get("age"), data.get("gender"), data.get("state", "MH"),
            data.get("citizenship", "IN"), data.get("face_amount"),
            data.get("coverage_term_yrs") or data.get("term_yrs"),
            data.get("benefit_term_yrs"), data.get("premium_term_yrs"),
            app_status,
            body_json, agent_id_val, agent_name_val, submitted_by_agent_val,
            username, username, tenant_id,
        ))

        cur.execute("""
            INSERT INTO uw_case (
                id, case_number, application_id, product_type, status,
                decision_pathway, sla_due_at, sla_breached,
                auto_decision_at, final_decision_at, reinsurance_required,
                created_by, updated_by, version, is_deleted, tenant_id,
                product_code, applicant_age, face_amount,
                benefit_term_yrs, premium_term_yrs
            ) VALUES (
                %s::uuid, %s, %s::uuid, %s, %s,
                %s, now() + interval '48 hours', false,
                now(), CASE WHEN %s IN ('APPROVED','DECLINED') THEN now() ELSE NULL END,
                false, %s, %s, 1, false, %s::uuid,
                %s, %s, %s, %s, %s
            )
        """, (
            case_id, case_number, app_id, data.get("product_type", "INDIVIDUAL"),
            case_status, pathway, case_status, username, username, tenant_id,
            data.get("product_code"), data.get("age"), data.get("face_amount"),
            data.get("benefit_term_yrs"), data.get("premium_term_yrs"),
        ))

        findings = {
            "rules_fired": result.get("rules_fired", []),
            "error_codes": result.get("error_codes", []),
            "raw_result": {k: v for k, v in result.items()
                           if k not in ("rules_fired", "error_codes")},
        }
        approved_premium = result.get("approved_premium")
        if approved_premium is None:
            approved_premium = result.get("premium")
        cur.execute("""
            INSERT INTO uw_decision (
                id, case_id, application_id, decision_sequence, is_final,
                outcome, risk_class, total_debit_points, total_credit_points,
                net_debit_points, approved_face_amount, approved_premium,
                decline_reason_code, adverse_action_text, findings_json,
                is_override, decided_by_type, decided_at, primary_reason,
                created_by, updated_by, version, is_deleted, tenant_id
            ) VALUES (
                %s::uuid, %s::uuid, %s::uuid, 1, true,
                %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s::jsonb, false, 'AUTOMATED', now(),
                %s, %s, %s, 1, false, %s::uuid
            )
        """, (
            decision_id, case_id, app_id, outcome, result.get("risk_class"),
            result.get("total_debit_points", result.get("net_debit_points", 0)) or 0,
            result.get("total_credit_points", 0) or 0,
            result.get("net_debit_points", 0) or 0,
            data.get("face_amount") if app_status == "APPROVED" else None,
            approved_premium,
            result.get("decline_reason_code"),
            result.get("adverse_action_text") or result.get("primary_reason"),
            json.dumps(findings, default=str), result.get("primary_reason"),
            username, username, tenant_id,
        ))

        full_name = _full_name(body)
        cur.execute("""
            INSERT INTO applicant_master (
                applicant_ref, tenant_id, full_name, email, mobile, phone,
                gender, address_line1, city, state, pincode, annual_income,
                source, uploaded_by
            ) VALUES (%s, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (tenant_id, applicant_ref) DO UPDATE SET
                full_name=COALESCE(EXCLUDED.full_name, applicant_master.full_name),
                email=COALESCE(EXCLUDED.email, applicant_master.email),
                mobile=COALESCE(EXCLUDED.mobile, applicant_master.mobile),
                phone=COALESCE(EXCLUDED.phone, applicant_master.phone),
                gender=COALESCE(EXCLUDED.gender, applicant_master.gender),
                address_line1=COALESCE(EXCLUDED.address_line1, applicant_master.address_line1),
                city=COALESCE(EXCLUDED.city, applicant_master.city),
                state=COALESCE(EXCLUDED.state, applicant_master.state),
                pincode=COALESCE(EXCLUDED.pincode, applicant_master.pincode),
                annual_income=COALESCE(EXCLUDED.annual_income, applicant_master.annual_income),
                updated_at=now()
        """, (
            data.get("applicant_ref"), tenant_id, full_name, data.get("email"),
            data.get("mobile") or data.get("phone"), data.get("mobile") or data.get("phone"),
            data.get("gender"), data.get("address_line1"), data.get("city"),
            data.get("state"), data.get("pincode"), data.get("annual_income"),
            source, username,
        ))

        reason = result.get("primary_reason") or result.get("adverse_action_text")
        cur.execute("""
            INSERT INTO policy_admin_queue (
                applicant_ref, applicant_name, applicant_email, product_code,
                face_amount, age, gender, state, outcome, risk_class,
                net_debit_points, approved_premium, premium_mode, decision_date,
                reason, source, status, tenant_id, case_id
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                      now(), %s, %s, 'UNPROCESSED', %s::uuid, %s)
            RETURNING id
        """, (
            data.get("applicant_ref"), full_name, data.get("email"),
            data.get("product_code"), data.get("face_amount"), data.get("age"),
            data.get("gender"), data.get("state"), outcome, result.get("risk_class"),
            result.get("net_debit_points", 0), result.get("approved_premium"),
            data.get("premium_mode", "ANNUAL"), reason, source, tenant_id, case_id,
        ))
        queue_row = cur.fetchone()
        queue_id = int(_row_value(queue_row, "id"))

        response = _result_payload(
            result, application_id=app_id, case_id=case_id,
            case_number=case_number, queue_id=queue_id,
            idempotency_key=idempotency_key,
        )
        if idempotency_key:
            cur.execute("""
                UPDATE uw_submission_idempotency
                SET status='COMMITTED', application_id=%s::uuid, case_id=%s::uuid,
                    queue_id=%s, response_json=%s::jsonb, committed_at=now()
                WHERE tenant_id=%s::uuid AND idempotency_key=%s
            """, (app_id, case_id, queue_id, json.dumps(response, default=str),
                  tenant_id, idempotency_key))

        # ── Create Underwriting Snapshot for Claims Transparency ───────────
        try:
            # Build input payload for hashing
            input_payload = {
                "application": data,
                "result": {k: v for k, v in result.items() if k not in ("rules_fired", "error_codes")},
            }
            snapshot_id = create_underwriting_snapshot(UnderwritingSnapshotInput(
                tenant_id=tenant_id,
                policy_id=case_id,  # use case_id as policy_id proxy
                application_id=app_id,
                uw_case_id=case_id,
                uw_decision_id=decision_id,
                product_code=data.get("product_code"),
                product_version=None,
                rule_bundle_id=None,
                rule_bundle_version=None,
                outcome=outcome,
                risk_class=result.get("risk_class"),
                premium_loading_pct=result.get("premium_loading_pct"),
                exclusions=result.get("exclusions", []),
                conditions=result.get("conditions", []),
                input_payload=input_payload,
                issue_date=date.today(),
                created_by=username,
            ))

            # Store declarations from application data
            declarations = []
            declaration_fields = [
                ("tobacco_use", "Tobacco Use", "lifestyle", data.get("tobacco_status")),
                ("alcohol_use", "Alcohol Use", "lifestyle", data.get("alcohol_status")),
                ("height_cm", "Height (cm)", "physical", data.get("height_cm")),
                ("weight_kg", "Weight (kg)", "physical", data.get("weight_kg")),
                ("bmi", "BMI", "physical", data.get("bmi")),
                ("systolic_bp", "Systolic BP", "medical", data.get("systolic_bp")),
                ("diastolic_bp", "Diastolic BP", "medical", data.get("diastolic_bp")),
                ("diabetes_type", "Diabetes Type", "medical", data.get("diabetes_type")),
                ("heart_condition", "Heart Condition", "medical", data.get("heart_condition")),
                ("hazardous_activity", "Hazardous Activity", "lifestyle", data.get("hazardous_activity")),
                ("annual_income", "Annual Income", "financial", data.get("annual_income")),
                ("existing_coverage", "Existing Coverage", "financial", data.get("existing_coverage")),
            ]
            for q_id, q_text, q_cat, q_val in declaration_fields:
                if q_val is not None:
                    declarations.append(PolicyDeclarationInput(
                        snapshot_id=snapshot_id,
                        application_id=app_id,
                        question_id=q_id,
                        question_text=q_text,
                        question_version="1.0",
                        question_category=q_cat,
                        response_value=q_val,
                        response_display=str(q_val),
                        captured_at=datetime.now(timezone.utc),
                        capture_channel=source,
                        confirmation_ref=None,
                        source_document_id=None,
                        source_page_ref=None,
                        source_excerpt=None,
                    ))
            if declarations:
                store_policy_declarations(declarations)

            # Store rule results
            rule_results = []
            for rf in result.get("rules_fired", []):
                if isinstance(rf, dict):
                    rule_results.append(RuleResultInput(
                        tenant_id=tenant_id,
                        snapshot_id=snapshot_id,
                        rule_id=rf.get("rule", "UNKNOWN"),
                        rule_version="1.0",
                        rule_bundle_id=None,
                        rule_category=rf.get("category", "loading"),
                        inputs_json=rf.get("inputs", {}),
                        result_json=rf.get("result", {}),
                        rationale=rf.get("reason"),
                        evaluated_by="uw_engine",
                    ))
            if rule_results:
                store_rule_results(rule_results)

        except Exception as snap_exc:
            logger.warning(f"Failed to create underwriting snapshot: {snap_exc}")
            # Don't fail the main transaction for snapshot issues

        conn.commit()
        cur.close()
        return response
    except IdempotencyConflict:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        logger.error("Canonical case transaction failed", exc_info=exc)
        raise CanonicalCaseError("Canonical underwriting case could not be committed") from exc
    finally:
        release_conn(conn)
