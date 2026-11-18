"""Medical Document Intelligence Service (MDIS) API.

Extraction, verification, profile application, and underwriting assessment are
separate operations. Unverified model output cannot update applicant data or
be treated as a decision.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from deps import CurrentUser
from routers.file_security import detect_mime_from_bytes, validate_upload
from schemas.medical_extraction import MedicalExtraction, extraction_to_dict
from services.claude_extraction_service import PROMPT_VERSION, extract_medical_document
from services.document_preprocessing import preprocess_document
from services.medical_document_service import (
    assessment_payload,
    delete_document,
    document_sha256,
    explain_with_ollama,
    load_document,
    mapped_profile,
    store_document,
)
from services.medical_validation_service import apply_corrections
from backend.config import cfg

logger = logging.getLogger("uw_platform")
router = APIRouter(prefix="/v1", tags=["Medical Document Intelligence"])

MEDICAL_DOCUMENT_ROLES = {
    "agent", "broker", "underwriter", "senior_underwriter", "admin", "super_admin", "api_client",
}
REVIEW_ROLES = {"underwriter", "senior_underwriter", "admin", "super_admin"}
DOCUMENT_TYPES = {"medical_report", "laboratory_report", "prescription", "other"}


def _require_role(current: Any, roles: set[str]) -> None:
    if current.role not in roles:
        raise HTTPException(status_code=403, detail="Medical document access is not permitted for this role")


def _db():
    from database import get_conn, release_conn
    return get_conn, release_conn


def _document(cur, document_id: str, tenant_id: str) -> dict[str, Any]:
    cur.execute(
        """SELECT id::text, tenant_id::text, applicant_id, document_type,
                  document_date, filename, mime_type, file_sha256,
                  storage_reference, processing_status, page_count,
                  error_message, created_by, created_at, updated_at
           FROM medical_documents
          WHERE id=%s::uuid AND tenant_id=%s::uuid""",
        (document_id, tenant_id),
    )
    row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Medical document not found")
    return dict(row)


def _audit(conn, current: Any, event_type: str, document_id: str,
           after_state: dict[str, Any], outcome: str = "SUCCESS",
           entity_type: str = "medical_document") -> None:
    from services.audit import log_event
    log_event(
        conn,
        event_category="MEDICAL_DOCUMENT",
        event_type=event_type,
        actor_username=current.username,
        actor_role=current.role,
        tenant_id=current.tenant_id,
        entity_type=entity_type,
        entity_id=document_id,
        entity_ref=document_id,
        after_state=after_state,
        outcome=outcome,
        source="API",
    )


class Correction(BaseModel):
    path: str = Field(min_length=1, max_length=200)
    action: Literal["edit", "reject"] = "edit"
    value: Any = None


class VerifyRequest(BaseModel):
    verified: bool
    corrections: list[Correction] = Field(default_factory=list)
    corrected_json: dict[str, Any] | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ApplyProfileRequest(BaseModel):
    document_id: str


class MedicalAssessmentRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    product_code: str
    age: int = Field(ge=0, le=130)
    gender: str
    state: str = "MH"
    face_amount: float = 0
    coverage_term_yrs: int = 20
    engine: Literal["xgboost", "claude", "ollama"] = "xgboost"
    include_ollama: bool = True


@router.post("/medical-documents/upload")
async def upload_medical_document(
    current: CurrentUser,
    applicant_id: str = Form(..., min_length=1, max_length=100),
    document_type: str = Form("medical_report", max_length=60),
    document_date: str | None = Form(default=None),
    file: UploadFile = File(...),
):
    """Upload one medical document and retain it encrypted for review."""
    _require_role(current, MEDICAL_DOCUMENT_ROLES)
    if document_type not in DOCUMENT_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported medical document type")
    if document_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", document_date):
        raise HTTPException(status_code=422, detail="document_date must use YYYY-MM-DD")
    file_bytes = await validate_upload(file)
    if len(file_bytes) > cfg.medical_document_max_bytes:
        raise HTTPException(status_code=413, detail="Medical document exceeds the configured size limit")
    mime_type = detect_mime_from_bytes(file_bytes)
    if not mime_type:
        raise HTTPException(status_code=415, detail="Unsupported medical document")
    digest = document_sha256(file_bytes)
    document_id = str(uuid.uuid4())
    get_conn, release_conn = _db()
    conn = get_conn()
    storage_reference = None
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id::text FROM medical_documents WHERE tenant_id=%s::uuid AND file_sha256=%s LIMIT 1",
            (current.tenant_id, digest),
        )
        duplicate = cur.fetchone()
        if duplicate:
            raise HTTPException(
                status_code=409,
                detail={"message": "A document with the same content already exists", "document_id": dict(duplicate)["id"]},
            )
        storage_reference = store_document(
            tenant_id=current.tenant_id, document_id=document_id, file_bytes=file_bytes,
        )
        cur.execute(
            """INSERT INTO medical_documents
                (id, tenant_id, applicant_id, document_type, document_date,
                 filename, mime_type, file_sha256, storage_reference,
                 processing_status, created_by)
               VALUES (%s::uuid, %s::uuid, %s, %s, %s::date, %s, %s, %s, %s, 'UPLOADED', %s)""",
            (document_id, current.tenant_id, applicant_id, document_type, document_date,
             file.filename or "medical-document", mime_type, digest, storage_reference, current.username),
        )
        conn.commit()
        _audit(conn, current, "MEDICAL_DOCUMENT_UPLOADED", document_id,
               {"status": "UPLOADED", "applicant_id": applicant_id, "document_type": document_type})
        cur.close()
        return {"document_id": document_id, "status": "uploaded", "mime_type": mime_type}
    except HTTPException:
        conn.rollback()
        if storage_reference:
            delete_document(storage_reference)
        raise
    except Exception as exc:
        conn.rollback()
        if storage_reference:
            delete_document(storage_reference)
        logger.error("Medical document upload failed", exc_info=True)
        raise HTTPException(status_code=500, detail="Medical document upload failed") from exc
    finally:
        release_conn(conn)


@router.post("/medical-documents/{document_id}/extract")
def extract_medical_document_endpoint(document_id: str, current: CurrentUser):
    """Extract factual medical information and store it pending verification."""
    _require_role(current, MEDICAL_DOCUMENT_ROLES)
    get_conn, release_conn = _db()
    conn = get_conn()
    try:
        cur = conn.cursor()
        document = _document(cur, document_id, current.tenant_id)
        if document["processing_status"] == "VERIFIED":
            raise HTTPException(status_code=409, detail="Verified documents cannot be re-extracted")
        cur.execute(
            "UPDATE medical_documents SET processing_status='PROCESSING', error_message=NULL, updated_at=now() WHERE id=%s::uuid AND tenant_id=%s::uuid",
            (document_id, current.tenant_id),
        )
        conn.commit()
        try:
            document_bytes = load_document(document["storage_reference"])
            preprocessed = preprocess_document(document_bytes, document["mime_type"])
            extraction, model = extract_medical_document(
                applicant_id=document["applicant_id"], document_id=document_id,
                document_type=document["document_type"], document=preprocessed,
            )
        except Exception as exc:
            safe_error = str(exc)[:500]
            cur.execute(
                "UPDATE medical_documents SET processing_status='FAILED', error_message=%s, updated_at=now() WHERE id=%s::uuid AND tenant_id=%s::uuid",
                (safe_error, document_id, current.tenant_id),
            )
            conn.commit()
            _audit(conn, current, "MEDICAL_DOCUMENT_EXTRACTION_FAILED", document_id,
                   {"status": "FAILED"}, outcome="FAILURE")
            raise HTTPException(status_code=502, detail="Medical document extraction failed; original document retained") from exc

        payload = extraction_to_dict(extraction)
        extraction_id = str(uuid.uuid4())
        cur.execute(
            """INSERT INTO medical_extractions
                (id, tenant_id, document_id, extracted_json, extraction_model,
                 prompt_version, verification_status)
               VALUES (%s::uuid, %s::uuid, %s::uuid, %s::jsonb, %s, %s, 'PENDING')""",
            (extraction_id, current.tenant_id, document_id, json.dumps(payload), model, PROMPT_VERSION),
        )
        cur.execute(
            "UPDATE medical_documents SET processing_status='PENDING_VERIFICATION', page_count=%s, updated_at=now() WHERE id=%s::uuid AND tenant_id=%s::uuid",
            (preprocessed.page_count, document_id, current.tenant_id),
        )
        conn.commit()
        _audit(conn, current, "MEDICAL_DOCUMENT_EXTRACTED", document_id,
               {"status": "PENDING_VERIFICATION", "extraction_id": extraction_id,
                "model": model, "prompt_version": PROMPT_VERSION})
        cur.close()
        return {"document_id": document_id, "extraction_id": extraction_id,
                "status": "pending_verification", "extraction": payload}
    except HTTPException:
        raise
    finally:
        release_conn(conn)


@router.get("/medical-documents/{document_id}/extraction")
def get_medical_extraction(document_id: str, current: CurrentUser):
    _require_role(current, MEDICAL_DOCUMENT_ROLES)
    get_conn, release_conn = _db()
    conn = get_conn()
    try:
        cur = conn.cursor()
        document = _document(cur, document_id, current.tenant_id)
        cur.execute(
            """SELECT id::text, extracted_json, corrected_json, extraction_model,
                      prompt_version, verification_status, reviewed_by,
                      reviewed_at, review_notes, created_at
                 FROM medical_extractions
                WHERE document_id=%s::uuid AND tenant_id=%s::uuid
                ORDER BY created_at DESC LIMIT 1""",
            (document_id, current.tenant_id),
        )
        extraction = cur.fetchone()
        if not extraction:
            raise HTTPException(status_code=404, detail="Medical extraction not found")
        return {"document": document, "extraction": dict(extraction)}
    finally:
        release_conn(conn)


@router.get("/medical-documents/{document_id}/original")
def get_original_medical_document(document_id: str, current: CurrentUser):
    _require_role(current, MEDICAL_DOCUMENT_ROLES)
    get_conn, release_conn = _db()
    conn = get_conn()
    try:
        cur = conn.cursor()
        document = _document(cur, document_id, current.tenant_id)
        content = load_document(document["storage_reference"])
        safe_filename = re.sub(r"[^A-Za-z0-9_.-]", "_", document["filename"])
        return Response(
            content=content,
            media_type=document["mime_type"],
            headers={"Content-Disposition": f'inline; filename="{safe_filename}"'},
        )
    finally:
        release_conn(conn)


@router.post("/medical-documents/{document_id}/verify")
def verify_medical_document(document_id: str, body: VerifyRequest, current: CurrentUser):
    """Record a human verification decision and preserve original extraction."""
    _require_role(current, REVIEW_ROLES)
    get_conn, release_conn = _db()
    conn = get_conn()
    try:
        cur = conn.cursor()
        document = _document(cur, document_id, current.tenant_id)
        cur.execute(
            """SELECT id::text, extracted_json FROM medical_extractions
                WHERE document_id=%s::uuid AND tenant_id=%s::uuid
                ORDER BY created_at DESC LIMIT 1""",
            (document_id, current.tenant_id),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Medical extraction not found")
        extraction = dict(row)
        corrected = None
        status = "REJECTED"
        if body.verified:
            try:
                corrected = body.corrected_json or apply_corrections(extraction["extracted_json"], [c.model_dump() for c in body.corrections])
                corrected = extraction_to_dict(MedicalExtraction.model_validate(corrected))
            except (ValueError, TypeError) as exc:
                raise HTTPException(status_code=422, detail=f"Invalid medical correction: {exc}") from exc
            status = "VERIFIED"
        cur.execute(
            """UPDATE medical_extractions
                SET corrected_json=%s::jsonb, verification_status=%s,
                    reviewed_by=%s, reviewed_at=now(), review_notes=%s
              WHERE id=%s::uuid AND tenant_id=%s::uuid
            RETURNING id::text, verification_status, reviewed_by, reviewed_at""",
            (json.dumps(corrected) if corrected is not None else None, status,
             current.username, body.notes, extraction["id"], current.tenant_id),
        )
        result = dict(cur.fetchone())
        cur.execute(
            "UPDATE medical_documents SET processing_status=%s, updated_at=now() WHERE id=%s::uuid AND tenant_id=%s::uuid",
            ("VERIFIED" if body.verified else "REJECTED", document_id, current.tenant_id),
        )
        conn.commit()
        _audit(conn, current, "MEDICAL_DOCUMENT_VERIFIED" if body.verified else "MEDICAL_DOCUMENT_REJECTED",
               document_id, {"status": status, "extraction_id": extraction["id"]})
        cur.close()
        return result
    except HTTPException:
        conn.rollback()
        raise
    finally:
        release_conn(conn)


@router.post("/applicants/{applicant_id}/medical-profile")
def apply_medical_profile(applicant_id: str, body: ApplyProfileRequest, current: CurrentUser):
    """Apply only a verified extraction to an existing tenant-scoped applicant."""
    _require_role(current, REVIEW_ROLES)
    get_conn, release_conn = _db()
    conn = get_conn()
    try:
        cur = conn.cursor()
        document = _document(cur, body.document_id, current.tenant_id)
        if document["applicant_id"] != applicant_id:
            raise HTTPException(status_code=409, detail="Document applicant does not match profile applicant")
        cur.execute(
            """SELECT id::text, corrected_json, verification_status
                 FROM medical_extractions
                WHERE document_id=%s::uuid AND tenant_id=%s::uuid
                  AND verification_status='VERIFIED'
                ORDER BY created_at DESC LIMIT 1""",
            (body.document_id, current.tenant_id),
        )
        extraction_row = cur.fetchone()
        if not extraction_row:
            raise HTTPException(status_code=409, detail="A human-verified extraction is required before profile update")
        cur.execute(
            "SELECT applicant_ref FROM applicant_master WHERE applicant_ref=%s AND tenant_id=%s::uuid LIMIT 1",
            (applicant_id, current.tenant_id),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Applicant was not found in this tenant")
        profile = mapped_profile(extraction_row["corrected_json"])
        cur.execute(
            """UPDATE applicant_master
                SET medical_profile=%s::jsonb, medical_profile_status='VERIFIED',
                    medical_profile_document_id=%s::uuid,
                    medical_profile_verified_by=%s, medical_profile_verified_at=now(),
                    updated_at=now()
              WHERE applicant_ref=%s AND tenant_id=%s::uuid
            RETURNING applicant_ref, medical_profile_status,
                      medical_profile_verified_by, medical_profile_verified_at""",
            (json.dumps(profile), body.document_id, current.username, applicant_id, current.tenant_id),
        )
        result = dict(cur.fetchone())
        conn.commit()
        _audit(conn, current, "MEDICAL_PROFILE_APPLIED", body.document_id,
               {"applicant_id": applicant_id, "status": "VERIFIED"})
        cur.close()
        return {**result, "mapped_fields": profile.get("underwriting_fields", {}),
                "mapping_warnings": profile.get("mapping_warnings", [])}
    except HTTPException:
        conn.rollback()
        raise
    finally:
        release_conn(conn)


@router.post("/applicants/{applicant_id}/medical-assessment")
def assess_verified_medical_profile(applicant_id: str, body: MedicalAssessmentRequest,
                                    current: CurrentUser):
    """Run ML, configured rules, and optional Ollama explanation separately."""
    _require_role(current, REVIEW_ROLES)
    get_conn, release_conn = _db()
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """SELECT medical_profile, medical_profile_status
                 FROM applicant_master
                WHERE applicant_ref=%s AND tenant_id=%s::uuid LIMIT 1""",
            (applicant_id, current.tenant_id),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Applicant was not found in this tenant")
        data = dict(row)
        if data.get("medical_profile_status") != "VERIFIED":
            raise HTTPException(status_code=409, detail="A verified medical profile is required")
        context = body.model_dump(exclude={"engine", "include_ollama"})
        payload = assessment_payload(applicant_id=applicant_id, profile=data["medical_profile"], context=context)
        from services.ai_score import get_ai_score, log_ai_decision
        ml_result = get_ai_score(payload, engine=body.engine, conn=conn)
        from services.uw_engine import run_evaluation
        rules_result = run_evaluation(payload, current.username, current.tenant_id)
        if not ml_result.get("error"):
            log_ai_decision(
                conn, ai_result=ml_result, input_payload=payload, source="MEDICAL_DOCUMENT",
                applicant_ref=applicant_id, product_code=body.product_code,
                requested_by=current.username,
            )
        rules_outcome = str(rules_result.get("outcome") or "").upper()
        recommendation = str(ml_result.get("recommendation") or "").upper()
        mandatory_referral = rules_outcome in {"REFERRED", "DECLINED"} or any(
            bool(item.get("requires_aps") or item.get("hard_stop"))
            for item in (rules_result.get("rules_fired") or []) if isinstance(item, dict)
        )
        conflict = mandatory_referral or (
            recommendation == "APPROVE" and rules_outcome not in {"APPROVED", "APPROVED_STP", "APPROVED_RATED"}
        )
        explanation = explain_with_ollama(
            verified_profile=data["medical_profile"],
            ml_result=ml_result,
            rules_result=rules_result,
        ) if body.include_ollama else {"status": "not_requested"}
        _audit(
            conn, current, "MEDICAL_ASSESSMENT_COMPLETED", applicant_id,
            {
                "rules_outcome": rules_outcome,
                "ml_recommendation": recommendation,
                "mandatory_rule_referral": mandatory_referral,
                "conflict": conflict,
            },
            entity_type="applicant_master",
        )
        conn.commit()
        cur.close()
        return {
            "applicant_id": applicant_id,
            "medical_profile_status": "verified",
            "ml_prediction": ml_result,
            "rules_result": rules_result,
            "ollama_explanation": explanation,
            "conflict": conflict,
            "mandatory_rule_referral": mandatory_referral,
            "workflow_status": "PENDING_UNDERWRITER_REVIEW",
            "decision_authority": "HUMAN_UNDERWRITER",
        }
    except HTTPException:
        conn.rollback()
        raise
    finally:
        release_conn(conn)
