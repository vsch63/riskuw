"""
RiskUW Product Extraction AI Onboarding Service

Extracts structured product configuration from uploaded PDF/Word documents
using Ollama LLM with few-shot prompting and structured JSON output.
"""
from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

import pdfplumber
from docx import Document
from pydantic import BaseModel, Field, ValidationError, field_validator

from backend.database import get_conn, release_conn
from backend.services.model_gateway import ModelGateway, ModelError
from backend.services.error_handler import raise_validation_error
from backend.services.metrics import (
    record_extraction_attempt,
    record_extraction_duration,
    set_field_confidence,
    set_drafts_by_status,
)

logger = logging.getLogger("uw_platform")


# ─── Product Configuration Schema (matches ProductCreate) ─────────────────────

class ProductConfigSchema(BaseModel):
    """Pydantic schema matching ProductCreate model for extraction validation."""

    product_code: str = Field(..., min_length=1, max_length=20, description="Unique product code")
    product_name: str | None = Field(default=None, min_length=1, max_length=120, description="Product display name")
    product_type: str = Field(default="INDIVIDUAL_TERM", description="Product type")
    category: str = Field(default="Individual Life", description="Product category")
    uw_method: str = Field(default="FULL_UW", description="Underwriting method")
    min_age: int | None = Field(default=18, ge=0, le=100, description="Minimum entry age")
    max_age: int | None = Field(default=65, ge=0, le=100, description="Maximum entry age")
    min_face_amount: float | None = Field(default=50000, ge=0, description="Minimum face amount")
    max_face_amount: float | None = Field(default=2000000, ge=0, description="Maximum face amount")
    available_terms: list[int] | None = Field(default=None, description="Available policy terms in years")
    benefit_terms: list[int] | None = Field(default=None, description="Benefit term options in years")
    premium_terms: list[int] | None = Field(default=None, description="Premium term options in years")
    exam_required: str = Field(default="NONE", description="Exam requirement: NONE, APS, MEDICAL")
    non_medical_limit: float | None = Field(default=500000, ge=0, description="Non-medical limit")
    reinsurance_threshold: float | None = Field(default=5000000, ge=0, description="Reinsurance threshold")
    max_issue_age: int | None = Field(default=65, ge=0, le=100, description="Maximum issue age")
    stp_threshold: int | None = Field(default=50, ge=0, le=500, description="STP threshold")
    refer_threshold: int | None = Field(default=150, ge=0, le=500, description="Refer threshold")
    decline_threshold: int | None = Field(default=300, ge=0, le=500, description="Decline threshold")
    is_guaranteed_issue: bool = Field(default=False, description="Guaranteed issue flag")
    is_group_product: bool = Field(default=False, description="Group product flag")
    description: str | None = Field(default=None, description="Product description")
    uw_notes: str | None = Field(default=None, description="Underwriting notes")
    effective_date: str | None = Field(default=None, description="Effective date (YYYY-MM-DD)")
    expire_date: str | None = Field(default=None, description="Expiry date (YYYY-MM-DD)")
    is_active: bool = Field(default=True, description="Active status")

    @field_validator("product_code")
    @classmethod
    def validate_product_code(cls, v: str) -> str:
        return v.upper().strip()

    @field_validator("exam_required")
    @classmethod
    def validate_exam_required(cls, v: str) -> str:
        valid = {"NONE", "APS", "MEDICAL"}
        if v.upper() not in valid:
            raise ValueError(f"exam_required must be one of {valid}")
        return v.upper()

    @field_validator("product_type")
    @classmethod
    def validate_product_type(cls, v: str) -> str:
        # Map display names to enum values
        display_to_enum = {
            "individual": "INDIVIDUAL_TERM",
            "individual_term": "INDIVIDUAL_TERM",
            "term": "INDIVIDUAL_TERM",
            "whole_life": "WHOLE_LIFE",
            "whole life": "WHOLE_LIFE",
            "universal_life": "UNIVERSAL_LIFE",
            "universal life": "UNIVERSAL_LIFE",
            "endowment": "ENDOWMENT",
            "group_term": "GROUP_TERM",
            "group term": "GROUP_TERM",
            "rider": "RIDER",
        }
        normalized = v.strip().lower().replace(" ", "_")
        if normalized in display_to_enum:
            return display_to_enum[normalized]
        # Also accept direct enum values
        valid = {"INDIVIDUAL_TERM", "WHOLE_LIFE", "UNIVERSAL_LIFE", "ENDOWMENT", "GROUP_TERM", "RIDER"}
        if v.upper() not in valid:
            raise ValueError(f"product_type must be one of {valid}")
        return v.upper()

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        # Map display names to enum values
        display_to_enum = {
            "individual": "Individual Life",
            "individual life": "Individual Life",
            "life": "Individual Life",
            "group": "Group Life",
            "group life": "Group Life",
            "health": "Health",
            "annuity": "Annuity",
            "investment": "Investment Linked",
            "investment linked": "Investment Linked",
            "cyber": "Individual Life",  # Map cyber insurance to Individual Life
            "cyber insurance": "Individual Life",
            "other": "Individual Life",  # Default fallback
        }
        normalized = v.strip().lower().replace(" ", "_")
        if normalized in display_to_enum:
            return display_to_enum[normalized]
        valid = {"Individual Life", "Group Life", "Health", "Annuity", "Investment Linked"}
        if v not in valid:
            # Default to Individual Life for unknown categories
            return "Individual Life"
        return v

    @field_validator("uw_method")
    @classmethod
    def validate_uw_method(cls, v: str) -> str:
        # Map display names to enum values
        display_to_enum = {
            "full_uw": "FULL_UW",
            "full uw": "FULL_UW",
            "full": "FULL_UW",
            "simplified": "SIMPLIFIED",
            "guaranteed_issue": "GUARANTEED_ISSUE",
            "guaranteed issue": "GUARANTEED_ISSUE",
            "accelerated": "ACCELERATED",
        }
        normalized = v.strip().lower().replace(" ", "_")
        if normalized in display_to_enum:
            return display_to_enum[normalized]
        valid = {"FULL_UW", "SIMPLIFIED", "GUARANTEED_ISSUE", "ACCELERATED"}
        if v.upper() not in valid:
            raise ValueError(f"uw_method must be one of {valid}")
        return v.upper()


# ─── Extraction Result Models ────────────────────────────────────────────────

@dataclass
class ExtractionEvidence:
    """Evidence linking extracted field to source text location."""
    field: str
    value: Any
    source_text: str
    page: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    confidence: float = 1.0


@dataclass
class ProductExtractionResult:
    """Result of product extraction from document."""
    product_config: ProductConfigSchema
    evidence: list[ExtractionEvidence]
    raw_llm_output: dict
    warnings: list[str]
    model_version: str


# ─── Document Text Extraction ────────────────────────────────────────────────

def extract_text_from_pdf(file_path: str) -> tuple[str, list[dict]]:
    """
    Extract text from PDF with page metadata.

    Returns:
        (full_text, page_info_list) where page_info_list contains
        dicts with page_num, text, char_start, char_end
    """
    full_text = ""
    page_info = []
    char_offset = 0

    with pdfplumber.open(file_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            page_info.append({
                "page": i + 1,
                "text": text,
                "char_start": char_offset,
                "char_end": char_offset + len(text),
            })
            full_text += text + "\n\n"
            char_offset += len(text) + 2

    return full_text.strip(), page_info


def extract_text_from_docx(file_path: str) -> tuple[str, list[dict]]:
    """
    Extract text from Word document with paragraph metadata.

    Returns:
        (full_text, para_info_list) where para_info_list contains
        dicts with para_index, text, char_start, char_end
    """
    doc = Document(file_path)
    full_text = ""
    para_info = []
    char_offset = 0

    for i, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        if text:
            para_info.append({
                "paragraph": i,
                "text": text,
                "char_start": char_offset,
                "char_end": char_offset + len(text),
            })
            full_text += text + "\n\n"
            char_offset += len(text) + 2

    # Also extract tables
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells)
            if row_text:
                para_info.append({
                    "paragraph": -1,  # table marker
                    "text": row_text,
                    "char_start": char_offset,
                    "char_end": char_offset + len(row_text),
                })
                full_text += row_text + "\n"
                char_offset += len(row_text) + 1

    return full_text.strip(), para_info


def extract_text_from_file(file_path: str) -> tuple[str, list[dict]]:
    """
    Extract text from PDF or Word document based on extension.

    Returns:
        (full_text, location_info_list)
    """
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    elif ext in (".docx", ".doc"):
        return extract_text_from_docx(file_path)
    else:
        raise ValueError(f"Unsupported file type: {ext}. Use PDF or Word (.docx)")


# ─── Few-Shot Prompt Construction ────────────────────────────────────────────

def build_few_shot_examples(tenant_id: str) -> str:
    """
    Build few-shot examples from existing products in the tenant.

    Returns formatted examples for the prompt.
    """
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
        cur.execute("""
            SELECT product_code, product_name, product_type, category, uw_method,
                   min_age, max_age, min_face_amount, max_face_amount,
                   available_terms, benefit_terms, premium_terms,
                   exam_required, non_medical_limit, reinsurance_threshold,
                   max_issue_age, stp_threshold, refer_threshold, decline_threshold,
                   is_guaranteed_issue, is_group_product, description, uw_notes
            FROM products
            WHERE tenant_id = %s::uuid AND is_active = true
            ORDER BY product_code
            LIMIT 5
        """, (tenant_id,))
        rows = cur.fetchall()
        cur.close()

        if not rows:
            return _get_default_examples()

        examples = []
        for row in rows:
            d = dict(row)
            # Convert comma-joined terms to lists
            for field in ("available_terms", "benefit_terms", "premium_terms"):
                val = d.get(field)
                if val and isinstance(val, str):
                    d[field] = [int(x.strip()) for x in val.split(",") if x.strip().isdigit()]
                elif not val:
                    d[field] = []

            # Build JSON example
            example = {
                "product_code": d["product_code"],
                "product_name": d["product_name"],
                "product_type": d["product_type"],
                "category": d["category"],
                "uw_method": d["uw_method"],
                "min_age": d["min_age"],
                "max_age": d["max_age"],
                "min_face_amount": float(d["min_face_amount"]),
                "max_face_amount": float(d["max_face_amount"]),
                "available_terms": d["available_terms"],
                "benefit_terms": d["benefit_terms"],
                "premium_terms": d["premium_terms"],
                "exam_required": d["exam_required"],
                "non_medical_limit": float(d["non_medical_limit"]) if d["non_medical_limit"] else 500000,
                "reinsurance_threshold": float(d["reinsurance_threshold"]) if d["reinsurance_threshold"] else 5000000,
                "max_issue_age": d["max_issue_age"],
                "stp_threshold": d["stp_threshold"],
                "refer_threshold": d["refer_threshold"],
                "decline_threshold": d["decline_threshold"],
                "is_guaranteed_issue": d["is_guaranteed_issue"],
                "is_group_product": d["is_group_product"],
                "description": d["description"],
                "uw_notes": d["uw_notes"],
            }
            examples.append(json.dumps(example, indent=2))

        return "\n\n".join(examples)

    finally:
        release_conn(conn)


def _get_default_examples() -> str:
    """Provide default few-shot examples when no tenant products exist."""
    return """{
  "product_code": "TERM10",
  "product_name": "10 Year Level Term",
  "product_type": "INDIVIDUAL_TERM",
  "category": "Individual Life",
  "uw_method": "FULL_UW",
  "min_age": 18,
  "max_age": 65,
  "min_face_amount": 100000,
  "max_face_amount": 2000000,
  "available_terms": [10, 15, 20, 25, 30],
  "benefit_terms": [10, 15, 20, 25, 30],
  "premium_terms": [10, 15, 20, 25, 30],
  "exam_required": "MEDICAL",
  "non_medical_limit": 500000,
  "reinsurance_threshold": 5000000,
  "max_issue_age": 65,
  "stp_threshold": 50,
  "refer_threshold": 150,
  "decline_threshold": 300,
  "is_guaranteed_issue": false,
  "is_group_product": false,
  "description": "Level term life insurance with guaranteed premiums for the term period.",
  "uw_notes": "Standard underwriting applies. Preferred rates available for healthy applicants."
}"""


def build_extraction_prompt(document_text: str, tenant_id: str) -> str:
    """
    Build the few-shot prompt for product extraction.

    Uses existing tenant products as examples for structured extraction.
    """
    examples = build_few_shot_examples(tenant_id)

    # Truncate document text if too long - keep smaller for Ollama's limited context window (2048 tokens)
    # At ~4 chars/token, 8000 chars = ~2000 tokens, leaving room for examples + instructions
    max_doc_chars = 8000
    if len(document_text) > max_doc_chars:
        document_text = document_text[:max_doc_chars] + "\n\n[DOCUMENT TRUNCATED...]"

    prompt = f"""You are an expert insurance product configuration analyst. Extract structured product configuration from the provided document text.

The output MUST be valid JSON matching the ProductConfigSchema exactly. Do not include any explanation, commentary, or markdown formatting - only the JSON object.

─── FEW-SHOT EXAMPLES (from existing products) ───
{examples}

─── DOCUMENT TO EXTRACT FROM ───
{document_text}

─── EXTRACTION INSTRUCTIONS ───
1. Extract ALL fields from the ProductConfigSchema
2. For term fields (available_terms, benefit_terms, premium_terms): extract as arrays of integers (years)
3. For exam_required: use exactly "NONE", "APS", or "MEDICAL"
4. For product_type: use exactly "INDIVIDUAL_TERM", "WHOLE_LIFE", "UNIVERSAL_LIFE", "ENDOWMENT", "GROUP_TERM", or "RIDER"
5. For category: use exactly "Individual Life", "Group Life", "Health", "Annuity", or "Investment Linked"
6. For uw_method: use exactly "FULL_UW", "SIMPLIFIED", "GUARANTEED_ISSUE", or "ACCELERATED"
7. If a field is not found in the document, use reasonable defaults based on the examples
8. Product code should be extracted from the document (look for product codes, plan codes, or abbreviations)
9. All monetary amounts should be numeric (not strings with currency symbols)
10. Output ONLY the JSON object, nothing else"""

    return prompt


# ─── Confidence Scoring ─────────────────────────────────────────────────────

def compute_field_confidence(field: str, value: Any, document_text: str, location_info: list[dict]) -> float:
    """
    Compute confidence score for an extracted field based on evidence in document.

    Returns a score between 0.0 and 1.0.
    """
    if value is None:
        return 0.3  # Low confidence for defaulted fields

    # Convert value to search string
    search_str = str(value).lower()
    doc_lower = document_text.lower()

    # Direct text match
    if search_str in doc_lower:
        return 0.95

    # For numeric fields, check if number appears in document
    if isinstance(value, (int, float)):
        num_str = str(int(value) if isinstance(value, float) and value == int(value) else value)
        if num_str in doc_lower:
            return 0.9

    # For list fields, check if any item appears
    if isinstance(value, list) and value:
        matches = sum(1 for item in value if str(item).lower() in doc_lower)
        if matches > 0:
            return 0.7 + (matches / len(value)) * 0.2

    # Fuzzy match for text fields
    if isinstance(value, str) and len(value) > 3:
        # Check for partial matches
        words = value.lower().split()
        matched_words = sum(1 for w in words if len(w) > 3 and w in doc_lower)
        if matched_words > 0:
            return 0.5 + (matched_words / len(words)) * 0.3

    return 0.5  # Medium confidence for inferred fields


def generate_evidence(product_config: ProductConfigSchema, document_text: str, location_info: list[dict]) -> list[ExtractionEvidence]:
    """Generate evidence links for each extracted field."""
    evidence = []
    config_dict = product_config.model_dump()

    for field, value in config_dict.items():
        confidence = compute_field_confidence(field, value, document_text, location_info)

        # Find best matching text snippet
        source_text = ""
        page = None

        if isinstance(value, str) and value:
            search_str = value.lower()
            idx = document_text.lower().find(search_str)
            if idx >= 0:
                # Extract surrounding context
                start = max(0, idx - 50)
                end = min(len(document_text), idx + len(value) + 50)
                source_text = document_text[start:end]
                # Find page
                for loc in location_info:
                    if loc["char_start"] <= idx < loc["char_end"]:
                        page = loc.get("page") or loc.get("paragraph")
                        break

        elif isinstance(value, (int, float)):
            num_str = str(int(value) if isinstance(value, float) and value == int(value) else value)
            idx = document_text.lower().find(num_str)
            if idx >= 0:
                start = max(0, idx - 50)
                end = min(len(document_text), idx + len(num_str) + 50)
                source_text = document_text[start:end]
                for loc in location_info:
                    if loc["char_start"] <= idx < loc["char_end"]:
                        page = loc.get("page") or loc.get("paragraph")
                        break

        elif isinstance(value, list) and value:
            # Use first item that appears in text
            for item in value:
                item_str = str(item)
                idx = document_text.lower().find(item_str.lower())
                if idx >= 0:
                    start = max(0, idx - 50)
                    end = min(len(document_text), idx + len(item_str) + 50)
                    source_text = document_text[start:end]
                    for loc in location_info:
                        if loc["char_start"] <= idx < loc["char_end"]:
                            page = loc.get("page") or loc.get("paragraph")
                            break
                    break

        evidence.append(ExtractionEvidence(
            field=field,
            value=value,
            source_text=source_text[:500].strip() if source_text else "Inferred from document context / defaults",
            page=page,
            confidence=confidence,
        ))

    return evidence


def _normalize_llm_output(output: dict) -> dict:
    """
    Normalize LLM output to handle common field name variations.

    The LLM sometimes uses different field names than our schema expects.
    This function maps common variations to the correct schema field names.
    """
    # Common field name mappings (snake_case, camelCase, PascalCase variations)
    field_mappings = {
        "product_id": "product_code",
        "productId": "product_code",
        "productID": "product_code",
        "productCode": "product_code",
        "product_code": "product_code",
        "product_name": "product_name",
        "productName": "product_name",
        "product_type": "product_type",
        "productType": "product_type",
        "productCategory": "category",
        "category": "category",
        "uw_method": "uw_method",
        "uwMethod": "uw_method",
        "uw_method": "uw_method",
        "min_age": "min_age",
        "minAge": "min_age",
        "max_age": "max_age",
        "maxAge": "max_age",
        "min_face_amount": "min_face_amount",
        "minFaceAmount": "min_face_amount",
        "max_face_amount": "max_face_amount",
        "maxFaceAmount": "max_face_amount",
        "available_terms": "available_terms",
        "availableTerms": "available_terms",
        "benefit_terms": "benefit_terms",
        "benefitTerms": "benefit_terms",
        "premium_terms": "premium_terms",
        "premiumTerms": "premium_terms",
        "exam_required": "exam_required",
        "examRequired": "exam_required",
        "non_medical_limit": "non_medical_limit",
        "nonMedicalLimit": "non_medical_limit",
        "reinsurance_threshold": "reinsurance_threshold",
        "reinsuranceThreshold": "reinsurance_threshold",
        "max_issue_age": "max_issue_age",
        "maxIssueAge": "max_issue_age",
        "stp_threshold": "stp_threshold",
        "stpThreshold": "stp_threshold",
        "refer_threshold": "refer_threshold",
        "referThreshold": "refer_threshold",
        "decline_threshold": "decline_threshold",
        "declineThreshold": "decline_threshold",
        "is_guaranteed_issue": "is_guaranteed_issue",
        "isGuaranteedIssue": "is_guaranteed_issue",
        "is_group_product": "is_group_product",
        "isGroupProduct": "is_group_product",
        "description": "description",
        "uw_notes": "uw_notes",
        "uwNotes": "uw_notes",
        "effective_date": "effective_date",
        "effectiveDate": "effective_date",
        "expire_date": "expire_date",
        "expireDate": "expire_date",
        "is_active": "is_active",
        "isActive": "is_active",
    }

    normalized = {}
    for key, value in output.items():
        # Map to correct field name
        normalized_key = field_mappings.get(key, key)
        # Handle None/empty values - convert to None for optional fields
        if value == "" or value == "null" or value == "None":
            value = None
        normalized[normalized_key] = value

    # Ensure product_code is present (required field)
    if "product_code" not in normalized or not normalized.get("product_code"):
        # Check all possible variations
        for possible_key in ["product_id", "productId", "productID", "productCode"]:
            if possible_key in output and output[possible_key]:
                val = output[possible_key]
                if val and val != "" and val != "null" and val != "None":
                    normalized["product_code"] = val
                    break
        else:
            # Generate a default product code if missing
            normalized["product_code"] = "EXTRACTED-" + str(uuid4())[:8].upper()

    return normalized


# ─── Main Extraction Service ─────────────────────────────────────────────────

async def extract_product_from_document(
    file_path: str,
    tenant_id: str,
    model_config: dict | None = None,
) -> ProductExtractionResult:
    """
    Extract product configuration from uploaded document.

    Args:
        file_path: Path to uploaded PDF/Word file
        tenant_id: Tenant UUID for few-shot examples
        model_config: Optional model configuration (model_id, temperature, etc.)

    Returns:
        ProductExtractionResult with validated config, evidence, and metadata
    """
    import time
    start_time = time.time()
    success = False

    print(f"[DEBUG] extract_product_from_document called with file_path={file_path}, tenant_id={tenant_id}")
    logger.info(f"[DEBUG] extract_product_from_document called with file_path={file_path}, tenant_id={tenant_id}")

    try:
        # 1. Extract text from document
        document_text, location_info = extract_text_from_file(file_path)
        print(f"[DEBUG] Extracted {len(document_text)} chars")
        logger.info(f"Extracted {len(document_text)} chars from {file_path}")

        if len(document_text) < 100:
            raise_validation_error("PRODUCT_EXTRACT_INSUFFICIENT_TEXT",
                "Document text too short for extraction. Ensure PDF/Word contains product details.")

        # 2. Build prompt with few-shot examples
        prompt = build_extraction_prompt(document_text, tenant_id)

        # 3. Call LLM via ModelGateway
        gateway = ModelGateway()
        # Use environment variable for model (falls back to 3b-instruct for memory constraints)
        default_model = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b-instruct")
        logger.info(f"OLLAMA_MODEL env var: {default_model}")
        if model_config is None:
            model_config = {"model_id": default_model, "temperature": 0.1}

        model_to_use = model_config.get("model_id", default_model)
        logger.info(f"Using Ollama model: {model_to_use} for extraction")
        logger.info(f"Ollama host: {os.environ.get('OLLAMA_HOST', 'http://localhost:11434')}")

        # We need to call the LLM with a custom prompt - use the generate endpoint directly
        import httpx
        ollama_host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        ollama_url = f"{ollama_host}/api/generate"
        logger.info(f"Ollama URL: {ollama_url}")

        async with httpx.AsyncClient(timeout=600) as client:
            request_payload = {
                "model": model_to_use,
                "prompt": prompt,
                "temperature": model_config.get("temperature", 0.1),
                "format": "json",
                "stream": False,
            }
            logger.info(f"Request payload model: {request_payload['model']}")
            response = await client.post(
                ollama_url,
                json=request_payload,
            )
            response.raise_for_status()
            data = response.json()
            llm_output = json.loads(data.get("response", "{}"))

        # 4. Normalize LLM output - handle common field name variations
        llm_output = _normalize_llm_output(llm_output)

        # 5. Validate output against schema
        try:
            product_config = ProductConfigSchema(**llm_output)
        except ValidationError as e:
            logger.error(f"Schema validation failed: {e}")
            errors = []
            for err in e.errors():
                field = ".".join(str(x) for x in err["loc"])
                errors.append(f"{field}: {err['msg']}")
            raise_validation_error("PRODUCT_EXTRACT_SCHEMA_ERROR",
                f"Extracted config validation failed: {'; '.join(errors)}")

        # 5. Generate evidence and confidence scores
        evidence = generate_evidence(product_config, document_text, location_info)

        # Record field confidence metrics
        for ev in evidence:
            set_field_confidence(ev.field, ev.confidence)

        # 6. Collect warnings
        warnings = []
        for ev in evidence:
            if ev.confidence < 0.6:
                warnings.append(f"Low confidence ({ev.confidence:.0%}) for {ev.field}: {ev.value}")

        # Check for missing critical fields
        if not product_config.product_code or product_config.product_code in ("UNKNOWN", "TBD"):
            warnings.append("Product code not clearly identified in document")

        if not product_config.benefit_terms and not product_config.premium_terms:
            warnings.append("No benefit/premium terms found - using available_terms as fallback")

        success = True
        return ProductExtractionResult(
            product_config=product_config,
            evidence=evidence,
            raw_llm_output=llm_output,
            warnings=warnings,
            model_version=model_config.get("model_id", default_model),
        )

    except Exception as e:
        logger.error(f"Extraction failed: {e}")
        raise
    finally:
        # Record metrics
        record_extraction_attempt(success)
        record_extraction_duration(time.time() - start_time)


# ─── Database Operations for Drafts ──────────────────────────────────────────

async def save_product_draft(
    tenant_id: str,
    extraction_result: ProductExtractionResult,
    filename: str,
    uploaded_by: str,
) -> str:
    """
    Save extraction result as a product draft for review.

    Returns draft_id.
    """
    import json
    from datetime import datetime

    draft_id = str(uuid4())
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        # Store evidence as JSONB
        evidence_json = json.dumps([
            {
                "field": e.field,
                "value": e.value,
                "source_text": e.source_text,
                "page": e.page,
                "confidence": e.confidence,
            }
            for e in extraction_result.evidence
        ])

        cur.execute("""
            INSERT INTO product_draft (
                id, tenant_id, filename, status, extracted_json, evidence_links,
                model_version, reviewer_id, created_at, updated_at
            ) VALUES (
                %s::uuid, %s::uuid, %s, 'pending_review', %s::jsonb, %s::jsonb,
                %s, %s::uuid, now(), now()
            )
        """, (
            draft_id, tenant_id, filename,
            json.dumps(extraction_result.product_config.model_dump()),
            evidence_json,
            extraction_result.model_version,
            uploaded_by,
        ))

        conn.commit()
        cur.close()
        logger.info(f"Saved product draft {draft_id} for tenant {tenant_id}")
        return draft_id

    finally:
        release_conn(conn)


async def get_product_draft(draft_id: str, tenant_id: str) -> dict | None:
    """Get a product draft by ID."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))
        cur.execute("""
            SELECT id, tenant_id, filename, status, extracted_json, evidence_links,
                   model_version, reviewer_id, approved_at, created_at, updated_at
            FROM product_draft
            WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (draft_id, tenant_id))
        row = cur.fetchone()
        cur.close()
        if row:
            return dict(row)
        return None
    finally:
        release_conn(conn)


async def list_product_drafts(tenant_id: str, status: str | None = None) -> list[dict]:
    """List product drafts for a tenant."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        if status:
            cur.execute("""
                SELECT id, filename, status, extracted_json, evidence_links,
                       model_version, reviewer_id, approved_at, created_at
                FROM product_draft
                WHERE tenant_id = %s::uuid AND status = %s
                ORDER BY created_at DESC
            """, (tenant_id, status))
        else:
            cur.execute("""
                SELECT id, filename, status, extracted_json, evidence_links,
                       model_version, reviewer_id, approved_at, created_at
                FROM product_draft
                WHERE tenant_id = %s::uuid
                ORDER BY created_at DESC
            """, (tenant_id,))

        rows = cur.fetchall()
        cur.close()
        return [dict(r) for r in rows]
    finally:
        release_conn(conn)


async def approve_product_draft(
    draft_id: str,
    tenant_id: str,
    reviewer_id: str,
    final_config: dict | None = None,
) -> dict:
    """
    Approve a product draft and create the actual product.

    If final_config provided, use it (allows reviewer edits). Otherwise use extracted_json.
    """
    import json
    from datetime import datetime

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        # Get draft
        cur.execute("""
            SELECT extracted_json FROM product_draft
            WHERE id = %s::uuid AND tenant_id = %s::uuid AND status = 'pending_review'
        """, (draft_id, tenant_id))
        row = cur.fetchone()
        if not row:
            raise_validation_error("PRODUCT_DRAFT_NOT_FOUND", "Draft not found or already processed")

        extracted = row["extracted_json"]
        config_to_use = final_config or extracted

        # Validate final config
        product_config = ProductConfigSchema(**config_to_use)

        # Apply schema defaults for None values to satisfy DB NOT NULL constraints
        config_dict = product_config.model_dump()
        defaults = {
            "min_age": 18,
            "max_age": 70,
            "min_face_amount": 0,
            "max_face_amount": 10000000,
            "stp_threshold": 50,
            "refer_threshold": 150,
            "decline_threshold": 300,
            "is_guaranteed_issue": False,
            "is_group_product": False,
            "is_active": True,
            "exam_required": "NONE",
        }
        for key, default_val in defaults.items():
            if config_dict.get(key) is None:
                config_dict[key] = default_val

        # Create the actual product
        cur.execute("""
            INSERT INTO products (
                tenant_id, product_code, product_name, product_type, category, uw_method,
                min_age, max_age, min_face_amount, max_face_amount,
                available_terms, benefit_terms, premium_terms,
                exam_required, non_medical_limit, reinsurance_threshold, max_issue_age,
                stp_threshold, refer_threshold, decline_threshold,
                is_guaranteed_issue, is_group_product, is_active,
                description, uw_notes, effective_date, expire_date,
                created_at, updated_at
            ) VALUES (
                %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s, %s, %s, %s::date, %s::date, now(), now()
            ) RETURNING product_code
        """, (
            tenant_id, config_dict["product_code"], config_dict["product_name"],
            config_dict["product_type"], config_dict["category"], config_dict["uw_method"],
            config_dict["min_age"], config_dict["max_age"],
            config_dict["min_face_amount"], config_dict["max_face_amount"],
            ",".join(str(x) for x in config_dict["available_terms"]) if config_dict["available_terms"] else None,
            ",".join(str(x) for x in config_dict["benefit_terms"]) if config_dict["benefit_terms"] else None,
            ",".join(str(x) for x in config_dict["premium_terms"]) if config_dict["premium_terms"] else None,
            config_dict["exam_required"], config_dict["non_medical_limit"],
            config_dict["reinsurance_threshold"], config_dict["max_issue_age"],
            config_dict["stp_threshold"], config_dict["refer_threshold"], config_dict["decline_threshold"],
            config_dict["is_guaranteed_issue"], config_dict["is_group_product"], config_dict["is_active"],
            config_dict["description"], config_dict["uw_notes"],
            config_dict["effective_date"], config_dict["expire_date"],
        ))

        product_row = cur.fetchone()
        product_code = product_row["product_code"]

        # Update draft status
        cur.execute("""
            UPDATE product_draft
            SET status = 'approved', reviewer_id = %s::uuid, approved_at = now(), updated_at = now()
            WHERE id = %s::uuid
        """, (reviewer_id, draft_id))

        conn.commit()
        cur.close()

        logger.info(f"Approved draft {draft_id} -> created product {product_code}")
        return {"status": "approved", "product_code": product_code, "draft_id": draft_id}

    except Exception as e:
        conn.rollback()
        raise
    finally:
        release_conn(conn)


async def reject_product_draft(draft_id: str, tenant_id: str, reviewer_id: str, reason: str) -> dict:
    """Reject a product draft."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        cur.execute("""
            UPDATE product_draft
            SET status = 'rejected', reviewer_id = %s::uuid, updated_at = now()
            WHERE id = %s::uuid AND tenant_id = %s::uuid AND status = 'pending_review'
            RETURNING id
        """, (reviewer_id, draft_id, tenant_id))

        row = cur.fetchone()
        conn.commit()
        cur.close()

        if not row:
            raise_validation_error("PRODUCT_DRAFT_NOT_FOUND", "Draft not found or already processed")

        logger.info(f"Rejected draft {draft_id}: {reason}")
        return {"status": "rejected", "draft_id": draft_id, "reason": reason}

    finally:
        release_conn(conn)


async def delete_product_draft(draft_id: str, tenant_id: str, reviewer_id: str) -> dict:
    """Delete a product draft (only if not approved)."""
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL app.current_tenant_id = %s", (tenant_id,))

        # Check status first
        cur.execute("""
            SELECT status FROM product_draft
            WHERE id = %s::uuid AND tenant_id = %s::uuid
        """, (draft_id, tenant_id))
        row = cur.fetchone()
        if not row:
            raise_validation_error("PRODUCT_DRAFT_NOT_FOUND", "Draft not found")

        status = row[0] if isinstance(row, tuple) else row.get("status")
        if status == "approved":
            raise_validation_error("PRODUCT_DRAFT_APPROVED", "Cannot delete an approved draft")

        cur.execute("""
            DELETE FROM product_draft
            WHERE id = %s::uuid AND tenant_id = %s::uuid AND status != 'approved'
            RETURNING id
        """, (draft_id, tenant_id))

        row = cur.fetchone()
        conn.commit()
        cur.close()

        if not row:
            raise_validation_error("PRODUCT_DRAFT_NOT_FOUND", "Draft not found or already approved")

        logger.info(f"Deleted draft {draft_id}")
        return {"status": "deleted", "draft_id": draft_id}

    finally:
        release_conn(conn)