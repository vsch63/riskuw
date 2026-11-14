"""Canonical typed context fields available to business formulas.

Formula steps store the parameter kind (``CONTEXT_FIELD``) separately from
the context key.  Keeping the registry here gives the authoring APIs and all
formula evaluators one source of truth for names, units, nullability and
derivation rules.

The resolver deliberately preserves ``None`` for unavailable values.  A
missing medical or financial input must not silently become zero and produce a
valid-looking quote.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Any


FORMULA_TYPES = frozenset({
    "BASE_PREMIUM", "SUBSTANDARD_LOADING", "FLAT_EXTRA", "GST", "PREMIUM",
    "BENEFIT", "FCL", "SAR", "MEDICAL", "FINANCIAL", "REINSURANCE", "DECISION",
})


@dataclass(frozen=True)
class ContextFieldSpec:
    key: str
    alias: str
    label: str
    data_type: str
    unit: str | None
    source_fields: tuple[str, ...]
    nullable: bool = True
    rounding: int | None = None
    allowed_formula_types: frozenset[str] = FORMULA_TYPES


CONTEXT_FIELDS: dict[str, ContextFieldSpec] = {
    "applicant.bmi": ContextFieldSpec(
        key="applicant.bmi", alias="bmi", label="BMI", data_type="DECIMAL",
        unit="kg/m²", source_fields=("bmi", "build.height_cm", "build.weight_kg",
                                      "height_cm", "weight_kg", "build.height_inches",
                                      "build.weight_lbs", "height_inches", "weight_lbs"),
        rounding=1,
    ),
    "financial.existing_coverage": ContextFieldSpec(
        key="financial.existing_coverage", alias="existing_coverage",
        label="Existing coverage", data_type="CURRENCY", unit="currency",
        source_fields=("existing_coverage", "financial.existing_life_coverage"),
        rounding=2,
    ),
    "financial.total_coverage": ContextFieldSpec(
        key="financial.total_coverage", alias="total_coverage",
        label="Total coverage", data_type="CURRENCY", unit="currency",
        source_fields=("face_amount", "sum_assured", "existing_coverage",
                       "financial.existing_life_coverage"), rounding=2,
    ),
    "financial.coverage_multiple": ContextFieldSpec(
        key="financial.coverage_multiple", alias="coverage_multiple",
        label="Coverage multiple", data_type="DECIMAL", unit="× annual income",
        source_fields=("annual_income", "financial.annual_income",
                       "face_amount", "sum_assured", "existing_coverage",
                       "financial.existing_life_coverage"), rounding=6,
    ),
    "applicant.systolic_bp": ContextFieldSpec(
        key="applicant.systolic_bp", alias="systolic_bp", label="Systolic BP",
        data_type="INTEGER", unit="mmHg", source_fields=("systolic_bp",
                                                           "blood_pressure.systolic"),
        rounding=0,
    ),
    "applicant.diastolic_bp": ContextFieldSpec(
        key="applicant.diastolic_bp", alias="diastolic_bp", label="Diastolic BP",
        data_type="INTEGER", unit="mmHg", source_fields=("diastolic_bp",
                                                           "blood_pressure.diastolic"),
        rounding=0,
    ),
    "applicant.a1c": ContextFieldSpec(
        key="applicant.a1c", alias="a1c", label="HbA1c", data_type="DECIMAL",
        unit="%", source_fields=("a1c", "lab_values.a1c"), rounding=2,
    ),
}

CONTEXT_ALIASES: dict[str, str] = {
    alias: spec.key for spec in CONTEXT_FIELDS.values() for alias in (
        spec.alias, spec.key, spec.key.replace(".", "_"),
    )
}


def context_field_specs() -> list[dict[str, Any]]:
    """Return JSON-safe metadata for authoring clients."""
    return [
        {
            "key": spec.key,
            "alias": spec.alias,
            "label": spec.label,
            "data_type": spec.data_type,
            "unit": spec.unit,
            "source_fields": list(spec.source_fields),
            "nullable": spec.nullable,
            "rounding": spec.rounding,
            "allowed_formula_types": sorted(spec.allowed_formula_types),
        }
        for spec in CONTEXT_FIELDS.values()
    ]


def get_context_field(key: str) -> ContextFieldSpec:
    """Resolve a canonical key or authoring alias, rejecting unknown fields."""
    canonical = CONTEXT_ALIASES.get(str(key).strip().lower())
    if not canonical:
        raise ValueError(f"Unknown formula context field '{key}'")
    return CONTEXT_FIELDS[canonical]


def _nested_get(payload: dict | None, path: str):
    value: Any = payload
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def _first_present(payload: dict, paths: tuple[str, ...]):
    for path in paths:
        value = _nested_get(payload, path)
        if value is not None and value != "":
            return value
    return None


def _number(value):
    if value is None or value == "":
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if isfinite(result) else None


def _rounded(value, places: int | None):
    if value is None or places is None:
        return value
    return round(value, places)


def build_formula_context(
    applicant: dict | None,
    uw_result: dict | None = None,
    previous_result: float | None = None,
    extra_context: dict | None = None,
) -> dict[str, Any]:
    """Build canonical and short-key values for formula conditions/operands.

    Direct/top-level values take precedence over nested request objects.  BMI
    accepts metric inputs first and supports the legacy inches/pounds shape as
    an equivalent fallback.  ``total_coverage`` is face amount plus existing
    coverage.  ``coverage_multiple`` is unavailable when annual income is
    missing or zero.
    """
    payload = applicant or {}
    uw = uw_result or {}
    values: dict[str, Any] = {}

    explicit_bmi = _number(_first_present(payload, ("bmi",)))
    height_cm = _number(_first_present(payload, ("height_cm", "build.height_cm")))
    weight_kg = _number(_first_present(payload, ("weight_kg", "build.weight_kg")))
    if explicit_bmi is not None:
        bmi = explicit_bmi
    elif height_cm is not None and weight_kg is not None and height_cm > 0 and weight_kg > 0:
        bmi = weight_kg / ((height_cm / 100) ** 2)
    else:
        height_inches = _number(_first_present(payload, ("height_inches", "build.height_inches")))
        weight_lbs = _number(_first_present(payload, ("weight_lbs", "build.weight_lbs")))
        bmi = (
            (weight_lbs / (height_inches ** 2)) * 703
            if height_inches is not None and weight_lbs is not None
            and height_inches > 0 and weight_lbs > 0
            else None
        )

    existing = _number(_first_present(payload, ("existing_coverage", "financial.existing_life_coverage")))
    face = _number(_first_present(payload, ("face_amount", "sum_assured")))
    income = _number(_first_present(payload, ("annual_income", "financial.annual_income")))
    total = (face + (existing or 0)) if face is not None else None
    multiple = (total / income) if total is not None and income not in (None, 0) else None

    raw_values = {
        "applicant.bmi": _rounded(bmi, 1),
        "financial.existing_coverage": _rounded(existing, 2),
        "financial.total_coverage": _rounded(total, 2),
        "financial.coverage_multiple": _rounded(multiple, 6),
        "applicant.systolic_bp": _rounded(_number(_first_present(
            payload, ("systolic_bp", "blood_pressure.systolic"))), 0),
        "applicant.diastolic_bp": _rounded(_number(_first_present(
            payload, ("diastolic_bp", "blood_pressure.diastolic"))), 0),
        "applicant.a1c": _rounded(_number(_first_present(payload, ("a1c", "lab_values.a1c"))), 2),
    }

    for key, value in raw_values.items():
        spec = CONTEXT_FIELDS[key]
        values[key] = value
        values[spec.alias] = value
        values[key.replace(".", "_")] = value

    # These are useful for condition trees and preserve existing engine names.
    values["previous_result"] = previous_result
    if "net_debit_points" in uw:
        values["net_debit_points"] = uw.get("net_debit_points")
    if "risk_class" in uw:
        values["risk_class"] = uw.get("risk_class")
    if extra_context:
        values.update(extra_context)
    return values


def resolve_context_field(
    key: str,
    applicant: dict | None,
    uw_result: dict | None = None,
    previous_result: float | None = None,
    extra_context: dict | None = None,
):
    """Resolve one validated context key for arithmetic formula execution."""
    spec = get_context_field(key)
    return build_formula_context(applicant, uw_result, previous_result, extra_context).get(spec.key)


def resolve_lookup_field(
    field: str,
    applicant: dict | None,
    uw_result: dict | None = None,
    previous_result: float | None = None,
    extra_context: dict | None = None,
):
    """Resolve a reference-table key using the same direct/derived contract."""
    payload = applicant or {}
    context = build_formula_context(payload, uw_result, previous_result, extra_context)
    canonical = CONTEXT_ALIASES.get(str(field).strip().lower())
    if canonical:
        return context.get(canonical)
    direct = _first_present(payload, (str(field),))
    if direct is not None:
        return direct
    return context.get(str(field))
