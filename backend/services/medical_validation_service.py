"""Validation and mapping of verified extraction into RiskUW fields."""
from __future__ import annotations

import copy
import re
from typing import Any


def _number(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _measurement(data: dict[str, Any] | None) -> float | None:
    if not data:
        return None
    value = _number(data.get("value"))
    if value is None:
        return None
    unit = str(data.get("unit") or "").lower().replace(" ", "")
    if unit in {"cm", "centimeter", "centimeters"}:
        return round(value / 2.54, 2)
    if unit in {"kg", "kilogram", "kilograms"}:
        return round(value * 2.2046226218, 2)
    return value


def _condition_names(extraction: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for item in (extraction.get("medical_conditions") or []):
        if isinstance(item, dict) and item.get("condition"):
            names.append(str(item["condition"]))
    return names


def map_verified_extraction(extraction: dict[str, Any]) -> dict[str, Any]:
    """Map explicit findings only; unknown findings remain in the profile."""
    profile = copy.deepcopy(extraction)
    fields: dict[str, Any] = {}
    warnings: list[str] = []
    names = _condition_names(extraction)
    lower_names = [name.lower() for name in names]
    measurements = extraction.get("measurements") or {}

    for source, target in (("systolic_bp", "systolic_bp"), ("diastolic_bp", "diastolic_bp"),
                           ("bmi", "bmi")):
        value = _measurement(measurements.get(source))
        if value is not None:
            fields[target] = int(value) if target.endswith("bp") else value

    height = _measurement(measurements.get("height"))
    weight = _measurement(measurements.get("weight"))
    if height is not None:
        fields["height_inches"] = height
    if weight is not None:
        fields["weight_lbs"] = weight

    diabetes = extraction.get("diabetes") or {}
    diabetes_type = diabetes.get("diabetes_type") if isinstance(diabetes, dict) else None
    if diabetes_type:
        normalized = str(diabetes_type).upper().replace(" ", "")
        if "TYPE1" in normalized or "TYPE2" in normalized:
            fields["diabetes_type"] = "TYPE1" if "TYPE1" in normalized else "TYPE2"
        else:
            warnings.append("Diabetes was reported but its type was not explicit")
    elif any("diabet" in name for name in lower_names):
        warnings.append("Diabetes was reported without an explicit type")

    hba1c = _measurement((diabetes.get("hba1c") if isinstance(diabetes, dict) else None))
    if hba1c is None:
        for finding in extraction.get("laboratory_findings") or []:
            if isinstance(finding, dict) and re.search(r"a1c|hba1c|glycated", str(finding.get("test", "")), re.I):
                hba1c = _number(finding.get("value"))
                break
    if hba1c is not None:
        fields["a1c"] = hba1c

    mappings = {
        "hiv": "hiv_positive", "cirrhosis": "cirrhosis", "stroke": "stroke_history",
        "kidney": "kidney_disease", "renal": "kidney_disease", "depression": "depression_history",
        "epilepsy": "epilepsy", "copd": "copd",
    }
    for needle, target in mappings.items():
        if any(needle in name for name in lower_names):
            fields[target] = True
    if any("hypertension" in name or "high blood pressure" in name for name in lower_names):
        fields["heart_condition"] = "HYPERTENSION"

    profile["underwriting_fields"] = fields
    profile["mapping_warnings"] = warnings
    return profile


def apply_corrections(extraction: dict[str, Any], corrections: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply reviewer edits without changing the original extraction."""
    corrected = copy.deepcopy(extraction)
    for correction in corrections:
        path = str(correction.get("path") or "").strip()
        action = str(correction.get("action") or "edit").lower()
        if not path or not path.replace("_", "").replace(".", "").replace("[", "").replace("]", "").isalnum():
            raise ValueError("Correction path is invalid")
        tokens = re.findall(r"[^.\[\]]+|\d+", path)
        target: Any = corrected
        for token in tokens[:-1]:
            target = target[int(token)] if isinstance(target, list) else target[token]
        final = tokens[-1]
        if action == "reject":
            if isinstance(target, list):
                target.pop(int(final))
            else:
                target.pop(final, None)
        else:
            value = correction.get("value")
            if isinstance(target, list):
                target[int(final)] = value
            else:
                target[final] = value
    corrected["review_required"] = False
    return corrected
