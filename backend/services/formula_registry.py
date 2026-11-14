"""Canonical formula type and parameter registry.

The persisted codes in ``uw_formula_step.parameter_type`` are intentionally
stable.  This module is the backend source of truth used by APIs, validation,
metadata consumers, and tests; aliases are authoring conveniences only and do
not rewrite historical rows.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from services.formula_context import context_field_specs


FORMULA_TYPE_SPECS = (
    ("BASE_PREMIUM", "Base Premium"),
    ("SUBSTANDARD_LOADING", "Substandard Loading"),
    ("FLAT_EXTRA", "Flat Extra"),
    ("GST", "GST Calculation"),
    ("PREMIUM", "Premium"),
    ("BENEFIT", "Benefit Amount"),
    ("FCL", "Free Cover Limit"),
    ("SAR", "Sum at Risk"),
    ("MEDICAL", "Medical"),
    ("FINANCIAL", "Financial"),
    ("REINSURANCE", "Reinsurance"),
    ("DECISION", "Decision"),
)
FORMULA_TYPES = frozenset(code for code, _ in FORMULA_TYPE_SPECS)


@dataclass(frozen=True)
class ParameterSpec:
    code: str
    label: str
    group: str
    value_type: str
    help: str
    provider_key: str
    requires: str | None = None
    numeric: bool = True


_SPECS = (
    ParameterSpec("USER_VALUE", "Fixed number", "Configured inputs", "NUMBER", "A number stored in the formula", "constant", "user_value"),
    ParameterSpec("USER_LABEL", "Proposal input", "Configured inputs", "NUMBER", "A numeric value entered for each proposal", "user_label", "user_label"),
    ParameterSpec("SUM_ASSURED", "Sum assured", "Application values", "NUMBER", "Applicant face amount / coverage amount", "coverage_amount"),
    ParameterSpec("FACE_AMOUNT", "Face amount", "Application values", "NUMBER", "Alias for applicant face amount / sum assured", "coverage_amount"),
    ParameterSpec("RATE_SCALE", "Rate scale value", "Application values", "NUMBER", "Rate returned by the selected age/term scale", "rate_scale", "scale_id"),
    ParameterSpec("REFERENCE_TABLE", "Reference table value", "Application values", "NUMBER", "Output from a configured BAND or EXACT reference table", "reference_table", "reference_table_id"),
    ParameterSpec("DEBIT_POINTS", "Net debit points", "Application values", "NUMBER", "Underwriting debit-point result", "net_debit_points"),
    ParameterSpec("POLICY_TERM", "Policy term", "Application values", "NUMBER", "Coverage term in years", "policy_term"),
    ParameterSpec("ANNUAL_INCOME", "Annual income", "Application values", "NUMBER", "Applicant annual income", "annual_income"),
    ParameterSpec("ANNUAL_SALARY", "Annual salary", "Application values", "NUMBER", "Insured member annual salary", "annual_salary"),
    ParameterSpec("SCHEME_MEMBER_COUNT", "Scheme member count", "Application values", "NUMBER", "Number of members in the group scheme", "scheme_member_count"),
    ParameterSpec("EMPLOYER_CODE", "Employer code", "Application values", "TEXT", "Text lookup key for an EXACT reference table", "employer_code", "reference_table_id", numeric=False),
    ParameterSpec("POLICY_RESERVE", "Policy reserve", "Application values", "NUMBER", "Policy reserve used by mortality-portion SAR calculations", "policy_reserve"),
    ParameterSpec("FUND_VALUE", "Fund value", "Application values", "NUMBER", "Fund value used by net-amount-at-risk calculations", "fund_value"),
    ParameterSpec("AGE", "Age", "Application values", "NUMBER", "Applicant age", "age"),
    ParameterSpec("CONTEXT_FIELD", "Typed context field", "Application values", "CONTEXT", "Validated underwriting or financial context", "context_field", "context_key"),
    ParameterSpec("PREVIOUS_RESULT", "Previous result", "Calculation values", "NUMBER", "Result immediately before this step", "previous_result"),
)
PARAMETER_SPECS = {spec.code: spec for spec in _SPECS}
PARAMETER_CODES = frozenset(PARAMETER_SPECS)


def get_parameter_spec(code: str) -> ParameterSpec:
    try:
        return PARAMETER_SPECS[str(code).strip().upper()]
    except KeyError as exc:
        raise ValueError(f"Unknown formula parameter_type '{code}'") from exc


def validate_formula_type(formula_type: str) -> str:
    normalized = str(formula_type).strip().upper()
    if normalized not in FORMULA_TYPES:
        raise ValueError(f"Unknown formula_type '{formula_type}'")
    return normalized


def metadata() -> dict[str, Any]:
    """JSON-safe metadata consumed by formula editors and integrations."""
    return {
        "formula_types": [
            {"value": code, "label": label}
            for code, label in FORMULA_TYPE_SPECS
        ],
        "parameters": [
            {
                "value": spec.code,
                "label": spec.label,
                "group": spec.group,
                "value_type": spec.value_type,
                "help": spec.help,
                "provider_key": spec.provider_key,
                "requires": spec.requires,
                "numeric": spec.numeric,
            }
            for spec in _SPECS
        ],
        "context_fields": context_field_specs(),
        "lookup_fields": [
            "age", "annual_income", "annual_salary", "scheme_member_count",
            "employer_code", "policy_term", "sum_assured", "face_amount",
            "policy_reserve", "fund_value", "bmi", "existing_coverage",
            "total_coverage", "coverage_multiple", "systolic_bp",
            "diastolic_bp", "a1c",
        ],
    }
