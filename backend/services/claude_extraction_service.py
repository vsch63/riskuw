"""Claude-backed medical information extraction.

This module never asks Claude for an underwriting outcome. It only returns a
validated information-extraction contract and always marks it for review.
"""
from __future__ import annotations

import base64
import json
import os
import re
from typing import Any

from backend.config import cfg
from prompts.medical_extraction_prompt import SYSTEM_PROMPT, PROMPT_VERSION, build_user_prompt
from schemas.medical_extraction import MedicalExtraction
from services.document_preprocessing import PreprocessedDocument


class MedicalExtractionError(RuntimeError):
    """An extraction could not be returned as a valid medical contract."""


def _api_key() -> str:
    return cfg.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY", "")


def _response_text(message: Any) -> str:
    parts = []
    for block in getattr(message, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts).strip()


def _parse_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^\s*```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```\s*$", "", cleaned)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", cleaned)
        if not match:
            raise MedicalExtractionError("Claude returned no JSON object") from None
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise MedicalExtractionError("Claude returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise MedicalExtractionError("Claude response must be a JSON object")
    return value


def _content(document: PreprocessedDocument, user_prompt: str) -> list[dict[str, Any]]:
    content: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
    for image in document.page_images:
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png" if document.mime_type == "application/pdf" else document.mime_type,
                "data": base64.b64encode(image).decode("ascii"),
            },
        })
    return content


def extract_medical_document(*, applicant_id: str, document_id: str,
                             document_type: str, document: PreprocessedDocument) -> tuple[MedicalExtraction, str]:
    """Call Claude with one retry for invalid JSON/schema output."""
    api_key = _api_key()
    if not api_key or api_key.startswith("sk-ant-your-"):
        raise MedicalExtractionError("Anthropic API key is not configured")

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
    except Exception as exc:  # pragma: no cover - dependency/provider setup
        raise MedicalExtractionError("Anthropic extraction service is unavailable") from exc

    text = document.text[:50_000] if document.text else None
    model = getattr(cfg, "medical_document_model", "claude-sonnet-4-20250514")
    last_error: Exception | None = None
    for retry in (False, True):
        try:
            message = client.messages.create(
                model=model,
                max_tokens=4000,
                system=SYSTEM_PROMPT,
                messages=[{
                    "role": "user",
                    "content": _content(
                        document,
                        build_user_prompt(
                            applicant_id=applicant_id,
                            document_id=document_id,
                            document_type=document_type,
                            extracted_text=text,
                            retry=retry,
                        ),
                    ),
                }],
            )
            payload = _parse_json(_response_text(message))
            payload["applicant_id"] = applicant_id
            payload["document_id"] = document_id
            payload["document_type"] = document_type
            payload["extraction_status"] = "completed"
            payload["review_required"] = True
            extraction = MedicalExtraction.model_validate(payload)
            return extraction, model
        except Exception as exc:
            last_error = exc
    raise MedicalExtractionError("Medical extraction failed schema validation after retry") from last_error


__all__ = ["MedicalExtractionError", "PROMPT_VERSION", "extract_medical_document"]
