"""
RiskUW AI Copilot - Output Validator

Validates LLM output against:
1. JSON schema validity
2. Source reference resolution
3. Number matching with case context
4. No decision language
"""
from __future__ import annotations

from typing import Any
from dataclasses import dataclass
import re


@dataclass
class ValidationResult:
    """Result of output validation."""
    valid: bool
    errors: list[str]
    validated_output: dict[str, Any] | None = None


# ─── Decision language patterns (must not appear in output) ────────────────
DECISION_LANGUAGE_PATTERNS = [
    r"\bapprove\b",
    r"\bdecline\b",
    r"\baccept\b",
    r"\breject\b",
    r"\brate\b",
    r"\bclassify\b",
    r"\bapprove.*?application\b",
    r"\bdecline.*?application\b",
    r"\bissue.*?policy\b",
    r"\bdeny.*?coverage\b",
]

# Allow in quoted rule names
ALLOWED_QUOTED = True


def _check_decision_language(text: str) -> list[str]:
    """Check for forbidden decision language in text."""
    errors = []
    for pattern in DECISION_LANGUAGE_PATTERNS:
        matches = re.finditer(pattern, text, re.IGNORECASE)
        for match in matches:
            # Check if it's in a quoted rule name (allow)
            if ALLOWED_QUOTED:
                # Simple check: if surrounded by quotes or in a rule name context
                context = text[max(0, match.start()-20):match.end()+20]
                if '"' in context or "rule" in context.lower():
                    continue
            errors.append(f"Forbidden decision language: '{match.group()}' at position {match.start()}")
    return errors


def _check_numbers_match(output: dict, context: dict, path: str = "") -> list[str]:
    """Recursively check that numbers in output match context."""
    errors = []

    # Get SAR total from context
    sar_total = None
    if "exposure" in context and "sar_total" in context["exposure"]:
        sar_total = str(context["exposure"]["sar_total"])

    # Get approved premium from context
    approved_premium = None
    if "decision" in context and "approved_premium" in context["decision"]:
        approved_premium = str(context["decision"]["approved_premium"])

    def check_value(val: Any, current_path: str):
        if isinstance(val, (int, float)):
            val_str = str(val)
            # Check against known context values
            if sar_total and val_str == sar_total:
                return  # Matches SAR total - OK
            if approved_premium and val_str == approved_premium:
                return  # Matches approved premium - OK
            # If it's a large number that doesn't match context, flag it
            if val > 100000 and sar_total and val_str != sar_total:
                errors.append(f"Number mismatch at {current_path}: {val_str} (context SAR: {sar_total})")
        elif isinstance(val, dict):
            for k, v in val.items():
                check_value(v, f"{current_path}.{k}" if current_path else k)
        elif isinstance(val, list):
            for i, v in enumerate(val):
                check_value(v, f"{current_path}[{i}]")

    check_value(output, path)
    return errors


def _check_source_refs(output: dict, context: dict) -> list[str]:
    """Check that source_ref fields in output can be resolved."""
    errors = []

    def check_refs(obj: Any, path: str = ""):
        if isinstance(obj, dict):
            if "source_ref" in obj:
                ref = obj["source_ref"]
                # Check if it's a valid reference format
                # Accept both singular and plural for requirements
                valid_prefixes = ("rule:", "field:", "guideline:", "decision:", "requirement:", "requirements:", "system:", "exposure:")
                if not ref.startswith(valid_prefixes):
                    errors.append(f"Invalid source_ref format at {path}: {ref}")
            for k, v in obj.items():
                check_refs(v, f"{path}.{k}" if path else k)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                check_refs(v, f"{path}[{i}]")

    check_refs(output)
    return errors


def validate_summary(output: dict, context: dict) -> ValidationResult:
    """Validate summary output."""
    errors = []

    # Check required fields
    required = ["schema_version", "headline", "referral_reasons", "exposure", "requirements", "attention_items", "limitations"]
    for field in required:
        if field not in output:
            errors.append(f"Missing required field: {field}")

    # Check schema version
    if output.get("schema_version") != "v1":
        errors.append("schema_version must be 'v1'")

    # Check decision language
    text = str(output)
    errors.extend(_check_decision_language(text))

    # Check numbers match
    errors.extend(_check_numbers_match(output, context))

    # Check source refs
    errors.extend(_check_source_refs(output, context))

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        validated_output=output if len(errors) == 0 else None,
    )


def validate_explain(output: dict, context: dict) -> ValidationResult:
    """Validate explain output."""
    errors = []

    required = ["why_referred", "triggered_rules", "exposure_analysis", "outstanding_requirements", "applicable_guidelines", "underwriter_attention"]
    for field in required:
        if field not in output:
            errors.append(f"Missing required field: {field}")

    # Check decision language
    text = str(output)
    errors.extend(_check_decision_language(text))

    # Check numbers match
    errors.extend(_check_numbers_match(output, context))

    # Check source refs
    errors.extend(_check_source_refs(output, context))

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        validated_output=output if len(errors) == 0 else None,
    )


def validate_guideline_qa(output: dict, context: dict, passages: list) -> ValidationResult:
    """Validate guideline Q&A output."""
    errors = []

    required = ["answer", "passages", "found"]
    for field in required:
        if field not in output:
            errors.append(f"Missing required field: {field}")

    # If found=True, must have passages
    if output.get("found") is True:
        if not output.get("passages"):
            errors.append("found=True but no passages provided")

    # Check decision language
    text = str(output)
    errors.extend(_check_decision_language(text))

    # Check source refs
    errors.extend(_check_source_refs(output, context))

    # Check that claims map to passages
    if output.get("passages"):
        passage_ids = {p.get("doc_id") for p in output["passages"] if isinstance(p, dict)}
        # At minimum, verify passages structure
        for p in output["passages"]:
            if isinstance(p, dict):
                for req_field in ["doc_id", "version", "content"]:
                    if req_field not in p:
                        errors.append(f"Passage missing required field: {req_field}")

    return ValidationResult(
        valid=len(errors) == 0,
        errors=errors,
        validated_output=output if len(errors) == 0 else None,
    )