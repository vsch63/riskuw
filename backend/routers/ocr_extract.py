"""
routers/ocr_extract.py
─────────────────────────────────────────────────────────────────────────────
POST /underwriting/extract-document
  - Accepts PDF or image upload
  - Extracts text using pdfplumber (PDF) or pymupdf (image)
  - Sends to Claude API to map to UW fields
  - Returns structured JSON matching EvaluateRequest fields
"""
from __future__ import annotations
import io
import hashlib
import os
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel, Field
from routers.file_security import validate_upload, sanitise_extracted_fields
from deps import CurrentUser
from fastapi.responses import JSONResponse

logger = logging.getLogger("uw_platform")
router = APIRouter()


class EvidenceReviewRequest(BaseModel):
    status: Literal["ACCEPTED", "REJECTED", "REVIEW_REQUIRED"]
    notes: str | None = Field(default=None, max_length=2000)


class EvidenceLinkRequest(BaseModel):
    case_id: str


def _persist_evidence_capture(*, current: CurrentUser, applicant_ref: str | None,
                              filename: str, mime_type: str | None,
                              file_bytes: bytes, raw_text: str,
                              extracted: dict, provenance: dict) -> str | None:
    """Persist extraction provenance without making it a verified decision input."""
    try:
        from database import get_conn, release_conn
        conn = get_conn()
        try:
            cur = conn.cursor()
            capture_id = str(uuid.uuid4())
            cur.execute("""
                INSERT INTO uw_evidence_capture (
                    id, tenant_id, applicant_ref, filename, mime_type,
                    file_sha256, source_text_sha256, char_count,
                    extraction_engine, extraction_model, status,
                    extracted_fields, field_provenance, created_by
                ) VALUES (
                    %s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s,
                    'CLAUDE', %s, 'REVIEW_REQUIRED', %s::jsonb, %s::jsonb, %s
                )
            """, (
                capture_id, current.tenant_id, applicant_ref, filename, mime_type,
                hashlib.sha256(file_bytes).hexdigest(),
                hashlib.sha256(raw_text.encode("utf-8")).hexdigest(), len(raw_text),
                "claude-sonnet-4-20250514", json.dumps(extracted, default=str),
                json.dumps(provenance, default=str), current.username,
            ))
            conn.commit()
            cur.close()
            return capture_id
        finally:
            release_conn(conn)
    except Exception as exc:
        # Extraction should remain usable during an upgrade before V053 has
        # been applied, but the response visibly reports that persistence was
        # unavailable instead of implying a durable evidence record.
        logger.error("Evidence provenance persistence failed", exc_info=exc)
        return None


def _field_provenance(extracted: dict) -> dict:
    return {
        key: {
            "source": "DOCUMENT",
            "engine": "CLAUDE",
            "model": "claude-sonnet-4-20250514",
            "confidence": None,
            "review_required": True,
        }
        for key in extracted
    }


# ── Field mapping prompt ──────────────────────────────────────────────────────
EXTRACTION_PROMPT = """You are an insurance underwriting assistant. Extract structured data from the following insurance proposal form or medical document text.

Return ONLY a valid JSON object with these fields (omit any field you cannot find):

{
  "applicant_ref": "string — applicant/proposal reference number",
  "product_code": "string — insurance product code if mentioned",
  "age": "integer — age in years",
  "gender": "string — MALE or FEMALE",
  "state": "string — 2-letter state code or full state name",
  "face_amount": "number — sum assured / coverage amount in rupees",
  "coverage_term_yrs": "integer — policy term in years",
  "tobacco_status": "string — NEVER, NON_TOBACCO, SMOKER, or TOBACCO",
  "height_inches": "number — height in inches (convert from cm if needed: cm/2.54)",
  "weight_lbs": "number — weight in pounds (convert from kg if needed: kg*2.205)",
  "systolic_bp": "integer — systolic blood pressure",
  "diastolic_bp": "integer — diastolic blood pressure",
  "diabetes_type": "string — NONE, TYPE1, or TYPE2",
  "heart_condition": "string — NONE, HYPERTENSION, CAD, or other",
  "annual_income": "number — annual income in rupees",
  "existing_coverage": "number — existing life cover in rupees",
  "hiv_positive": "boolean",
  "cirrhosis": "boolean",
  "stroke_history": "boolean",
  "kidney_disease": "boolean",
  "depression_history": "boolean",
  "copd": "boolean",
  "hazardous_activity": "boolean",
  "alcohol_drinks_week": "integer — drinks per week",
  "a1c": "number — HbA1c percentage",
  "occupation_class": "integer — 1, 2, 3, or 4",
  "occupation_title": "string",
  "full_name": "string — applicant full name",
  "date_of_birth": "string — YYYY-MM-DD format",
  "email": "string",
  "phone": "string"
}

Rules:
- Return ONLY the JSON object, no explanation, no markdown
- For boolean fields: true if condition present/positive, false if absent/negative/none
- Convert all currency to INR numbers (no commas, no symbols)
- If a value is ambiguous or not found, omit that field entirely
- For tobacco: any smoking/tobacco use → SMOKER, quit > 1yr → NON_TOBACCO, never → NEVER

Document text:
"""


def _extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract text from PDF using pdfplumber."""
    try:
        import pdfplumber
        text_parts = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    text_parts.append(text)
                # Also extract tables
                tables = page.extract_tables()
                for table in tables:
                    for row in table:
                        if row:
                            row_text = " | ".join(str(cell or "") for cell in row)
                            if row_text.strip():
                                text_parts.append(row_text)
        return "\n".join(text_parts)
    except Exception as e:
        logger.error(f"PDF extraction failed: {e}")
        raise HTTPException(500, f"PDF extraction failed: {str(e)}")


def _extract_text_from_image(file_bytes: bytes) -> str:
    """Extract text from image using pymupdf."""
    try:
        import fitz  # pymupdf
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        text_parts = []
        for page in doc:
            text = page.get_text()
            if text:
                text_parts.append(text)
        doc.close()
        return "\n".join(text_parts)
    except Exception as e:
        # Try as image
        try:
            import fitz
            doc = fitz.open(stream=file_bytes)
            text_parts = []
            for page in doc:
                text = page.get_text()
                if text:
                    text_parts.append(text)
            doc.close()
            return "\n".join(text_parts)
        except Exception as e2:
            logger.error(f"Image extraction failed: {e2}")
            raise HTTPException(500, f"Image text extraction failed: {str(e2)}")


def _call_claude(text: str) -> dict:
    """Send extracted text to Claude API for field mapping."""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key or api_key == "sk-ant-your-key-here":
        raise HTTPException(500, "ANTHROPIC_API_KEY not configured")

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)

        # Truncate text if too long
        max_chars = 8000
        if len(text) > max_chars:
            text = text[:max_chars] + "\n... [truncated]"

        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2000,
            messages=[
                {
                    "role": "user",
                    "content": EXTRACTION_PROMPT + text
                }
            ]
        )

        response_text = message.content[0].text.strip()

        # Clean markdown if present
        response_text = re.sub(r'^```json\s*', '', response_text)
        response_text = re.sub(r'\s*```$', '', response_text)

        extracted = json.loads(response_text)
        return extracted

    except json.JSONDecodeError as e:
        logger.error(f"Claude returned invalid JSON: {e}")
        raise HTTPException(500, "Could not parse extracted fields — try a clearer document")
    except Exception as e:
        logger.error(f"Claude API call failed: {e}")
        raise HTTPException(500, f"AI extraction failed: {str(e)}")


def _post_process(extracted: dict) -> dict:
    """Clean and validate extracted fields."""
    # Ensure numeric types
    int_fields = ["age", "coverage_term_yrs", "systolic_bp", "diastolic_bp",
                  "alcohol_drinks_week", "occupation_class", "height_inches", "weight_lbs"]
    float_fields = ["face_amount", "annual_income", "existing_coverage", "a1c",
                    "height_inches", "weight_lbs"]
    bool_fields = ["hiv_positive", "cirrhosis", "stroke_history", "kidney_disease",
                   "depression_history", "copd", "hazardous_activity"]

    result = {}
    for k, v in extracted.items():
        if v is None or v == "":
            continue
        try:
            if k in int_fields:
                result[k] = int(float(str(v)))
            elif k in float_fields:
                result[k] = float(str(v).replace(",", ""))
            elif k in bool_fields:
                result[k] = bool(v) if isinstance(v, bool) else str(v).lower() in ("true", "yes", "1")
            else:
                result[k] = v
        except (ValueError, TypeError):
            result[k] = v

    # Normalize gender
    if "gender" in result:
        g = str(result["gender"]).upper()
        result["gender"] = "MALE" if "M" in g and "F" not in g else "FEMALE"

    # Normalize tobacco
    if "tobacco_status" in result:
        t = str(result["tobacco_status"]).upper()
        if "NEVER" in t:
            result["tobacco_status"] = "NEVER"
        elif "NON" in t or "NON_TOBACCO" in t:
            result["tobacco_status"] = "NON_TOBACCO"
        elif "SMOK" in t or "TOBACCO" in t:
            result["tobacco_status"] = "SMOKER"

    return result



# ── Batch PDF extraction endpoint ────────────────────────────────────────────
@router.post("/underwriting/extract-documents-batch")
async def extract_documents_batch(current: CurrentUser, files: list[UploadFile] = File(...)):
    """
    Extract UW fields from multiple uploaded PDFs/images.
    Returns a list of extracted field sets, one per file.
    Used by the PDF Batch Upload tab in Batch Jobs.
    """
    if not files:
        raise HTTPException(400, "No files uploaded")
    if len(files) > 50:
        raise HTTPException(400, "Maximum 50 files per batch")

    results = []
    for file in files:
        filename = (file.filename or "").lower()
        file_bytes = await file.read()

        result = {
            "filename":    file.filename,
            "status":      "pending",
            "extracted":   {},
            "error":       None,
            "char_count":  0,
            "fields_found": 0,
        }

        try:
            if not file_bytes:
                raise ValueError("Empty file")
            if len(file_bytes) > 10 * 1024 * 1024:
                raise ValueError("File too large — max 10MB")

            if filename.endswith(".pdf"):
                raw_text = _extract_text_from_pdf(file_bytes)
            elif filename.endswith((".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp")):
                raw_text = _extract_text_from_image(file_bytes)
            else:
                raise ValueError("Unsupported file type — use PDF, JPG, or PNG")

            if not raw_text or len(raw_text.strip()) < 20:
                raise ValueError("Could not extract readable text")

            extracted = sanitise_extracted_fields(_call_claude(raw_text))
            cleaned   = _post_process(extracted)
            provenance = _field_provenance(cleaned)

            result["status"]       = "success"
            result["extracted"]    = cleaned
            result["provenance"]   = provenance
            result["char_count"]   = len(raw_text)
            result["fields_found"] = len(cleaned)

        except HTTPException as e:
            result["status"] = "error"
            result["error"]  = e.detail
        except Exception as e:
            result["status"] = "error"
            result["error"]  = str(e)

        results.append(result)
        logger.info(f"Batch OCR: {file.filename} -> {result['status']} ({result.get('fields_found',0)} fields)")

    successful = sum(1 for r in results if r["status"] == "success")
    failed     = sum(1 for r in results if r["status"] == "error")

    return {
        "total":      len(results),
        "successful": successful,
        "failed":     failed,
        "results":    results,
    }

# ── Single file endpoint ─────────────────────────────────────────────────────
@router.post("/underwriting/extract-document")
async def extract_document(current: CurrentUser, file: UploadFile = File(...)):
    """
    Extract UW fields from an uploaded proposal form PDF or image.
    Returns structured JSON ready to pre-fill the evaluation form.
    """
    filename = (file.filename or "").lower()
    # Security validation — size, magic bytes, page count
    file_bytes = await validate_upload(file)

    if not file_bytes:
        raise HTTPException(400, "Empty file uploaded")

    # Limit file size to 10MB
    if len(file_bytes) > 10 * 1024 * 1024:
        raise HTTPException(400, "File too large — maximum 10MB")

    # Extract text based on file type
    if filename.endswith(".pdf"):
        raw_text = _extract_text_from_pdf(file_bytes)
    elif filename.endswith((".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp")):
        raw_text = _extract_text_from_image(file_bytes)
    else:
        raise HTTPException(400, "Unsupported file type. Upload PDF or image (JPG, PNG, TIFF)")

    if not raw_text or len(raw_text.strip()) < 20:
        raise HTTPException(422, "Could not extract readable text from document. "
                                 "Ensure the PDF is not scanned/image-only or try a clearer image.")

    logger.info(f"Extracted {len(raw_text)} chars from {filename}")

    # Send to Claude for field mapping
    extracted = sanitise_extracted_fields(_call_claude(raw_text))

    # Post-process and clean
    result = _post_process(extracted)
    provenance = _field_provenance(result)
    extraction_id = _persist_evidence_capture(
        current=current,
        applicant_ref=result.get("applicant_ref"),
        filename=file.filename or "uploaded-document",
        mime_type=file.content_type,
        file_bytes=file_bytes,
        raw_text=raw_text,
        extracted=result,
        provenance=provenance,
    )

    # Count extracted fields
    uw_fields = [k for k in result if k not in ("full_name", "date_of_birth", "email", "phone")]

    return {
        "status":           "success",
        "fields_extracted": len(result),
        "uw_fields_found":  len(uw_fields),
        "filename":         file.filename,
        "char_count":       len(raw_text),
        "extracted":        result,
        "extraction_id":    extraction_id,
        "review_status":    "REVIEW_REQUIRED",
        "provenance":       provenance,
        "review_message":   "AI-extracted values must be reviewed before they are used for underwriting.",
    }


@router.get("/underwriting/evidence/{capture_id}")
def get_evidence_capture(capture_id: str, current: CurrentUser):
    """Return one tenant-scoped extraction record and its provenance."""
    from database import get_conn, release_conn
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, applicant_ref, case_id, filename, mime_type,
                   file_sha256, source_text_sha256, char_count,
                   extraction_engine, extraction_model, status,
                   extracted_fields, field_provenance, review_notes,
                   reviewed_by, reviewed_at, created_by, created_at
            FROM uw_evidence_capture
            WHERE id=%s::uuid AND tenant_id=%s::uuid
        """, (capture_id, current.tenant_id))
        row = cur.fetchone()
        cur.close()
        if not row:
            raise HTTPException(status_code=404, detail="Evidence capture not found")
        return dict(row) if hasattr(row, "keys") else row
    finally:
        release_conn(conn)


@router.post("/underwriting/evidence/{capture_id}/review")
def review_evidence_capture(capture_id: str, body: EvidenceReviewRequest,
                            current: CurrentUser):
    """Record a human review without mutating the original extraction."""
    if current.role not in ("underwriter", "senior_underwriter", "admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Underwriter access required")
    from database import get_conn, release_conn
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE uw_evidence_capture
            SET status=%s, review_notes=%s, reviewed_by=%s, reviewed_at=now()
            WHERE id=%s::uuid AND tenant_id=%s::uuid
            RETURNING id, status, reviewed_by, reviewed_at, review_notes
        """, (body.status, body.notes, current.username, capture_id, current.tenant_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Evidence capture not found")
        conn.commit()
        cur.close()
        return dict(row) if hasattr(row, "keys") else row
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        logger.error("Evidence review failed", exc_info=exc)
        raise HTTPException(status_code=500, detail="Evidence review failed") from exc
    finally:
        release_conn(conn)


@router.post("/underwriting/evidence/{capture_id}/link")
def link_evidence_capture(capture_id: str, body: EvidenceLinkRequest,
                          current: CurrentUser):
    """Attach a reviewed capture to the exact tenant-scoped case UUID."""
    from database import get_conn, release_conn
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT 1 FROM uw_case WHERE id=%s::uuid AND tenant_id=%s::uuid",
            (body.case_id, current.tenant_id),
        )
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="Case not found")
        cur.execute("""
            UPDATE uw_evidence_capture
            SET case_id=%s::uuid
            WHERE id=%s::uuid AND tenant_id=%s::uuid
            RETURNING id, case_id, status
        """, (body.case_id, capture_id, current.tenant_id))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Evidence capture not found")
        conn.commit()
        cur.close()
        return dict(row) if hasattr(row, "keys") else row
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        logger.error("Evidence link failed", exc_info=exc)
        raise HTTPException(status_code=500, detail="Evidence link failed") from exc
    finally:
        release_conn(conn)
