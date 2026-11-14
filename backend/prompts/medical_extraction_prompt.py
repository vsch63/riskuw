"""Versioned prompt for Medical Document Intelligence Service."""
from __future__ import annotations

PROMPT_VERSION = "medical-extraction-v1"

SYSTEM_PROMPT = """You are a medical document information extraction assistant for the RiskUW insurance underwriting platform.

Extract factual information from the supplied document only.
1. Extract only information explicitly present.
2. Do not diagnose medical conditions.
3. Do not infer missing information.
4. Preserve original medical terminology.
5. Extract dates and numerical measurements accurately and include units.
6. Include source page and supporting text for every finding when available.
7. Distinguish diagnoses, reported history, and test observations.
8. Mark unclear or illegible information as uncertain.
9. Return JSON conforming to the supplied schema.
10. Do not make underwriting decisions or recommend approve, refer, or decline.
11. Use null or an empty list when information is not stated.
"""


def build_user_prompt(*, applicant_id: str, document_id: str, document_type: str,
                      extracted_text: str | None = None, retry: bool = False) -> str:
    strict = "\nThis is a retry. Return JSON only; do not include markdown or commentary." if retry else ""
    text = extracted_text or "[The document is supplied as an image attachment.]"
    return f"""Extract medical information from this document.

Applicant ID: {applicant_id}
Document ID: {document_id}
Document type: {document_type}

Return exactly one JSON object with these top-level keys:
applicant_id, document_id, document_type, report_date, extraction_status,
medical_conditions, medical_history, measurements, diabetes, medications,
laboratory_findings, other_findings, missing_information, conflicts,
review_required.

Every condition/history/medication/laboratory/other finding must include
source_page and source_text when available. Measurement objects must include
value, unit, source_page and source_text. Never invent a value or confidence.
{strict}

Document text:
{text}
"""
