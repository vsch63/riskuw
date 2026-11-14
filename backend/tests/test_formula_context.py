"""Regression tests for the typed formula context registry."""

from decimal import Decimal

import pytest

from services.formula_context import build_formula_context, resolve_context_field
from services.premium_engine import PremiumEngine
from services.sar_engine import (
    ApplicantPayload,
    Formula,
    FormulaEngine,
    FormulaStep,
    ProductConfig,
    SAREngine,
)


def test_context_derivations_use_metric_inputs_and_preserve_zero():
    context = build_formula_context({
        "face_amount": 1_000_000,
        "annual_income": 500_000,
        "existing_coverage": 0,
        "height_cm": 180,
        "weight_kg": 81,
        "blood_pressure": {"systolic": 128, "diastolic": 82},
        "a1c": 6.25,
    })

    assert context["applicant.bmi"] == 25.0
    assert context["financial.existing_coverage"] == 0.0
    assert context["financial.total_coverage"] == 1_000_000.0
    assert context["financial.coverage_multiple"] == 2.0
    assert context["applicant.systolic_bp"] == 128.0
    assert context["applicant.diastolic_bp"] == 82.0
    assert context["applicant.a1c"] == 6.25


def test_coverage_multiple_is_missing_for_zero_income():
    assert resolve_context_field(
        "financial.coverage_multiple",
        {"face_amount": 1_000_000, "annual_income": 0},
    ) is None


def test_premium_engine_resolves_all_phase_one_context_fields():
    engine = PremiumEngine(None)
    applicant = {
        "face_amount": 1_000_000,
        "annual_income": 500_000,
        "existing_coverage": 250_000,
        "height_inches": 70,
        "weight_lbs": 175,
        "systolic_bp": 120,
        "diastolic_bp": 80,
        "a1c": 6.1,
    }
    expected = {
        "applicant.bmi": 25.1,
        "financial.existing_coverage": 250_000.0,
        "financial.total_coverage": 1_250_000.0,
        "financial.coverage_multiple": 2.5,
        "applicant.systolic_bp": 120.0,
        "applicant.diastolic_bp": 80.0,
        "applicant.a1c": 6.1,
    }

    for key, value in expected.items():
        resolved = engine._resolve_parameter(
            {"parameter_type": "CONTEXT_FIELD", "context_key": key},
            applicant,
            {},
            0,
        )
        assert resolved == value

    with pytest.raises(ValueError, match="not available"):
        engine._resolve_parameter(
            {"parameter_type": "CONTEXT_FIELD", "context_key": "financial.coverage_multiple"},
            {"face_amount": 1_000_000, "annual_income": 0},
            {},
            0,
        )


def test_sar_formula_engine_evaluates_context_field_as_decimal():
    formula = Formula(
        formula_name="BMI loading", formula_type="FCL",
        steps=[FormulaStep(
            seq=10, operator="ADD", factor=Decimal("100"),
            parameter_source="CONTEXT_FIELD", context_key="applicant.bmi",
        )],
    )
    applicant = ApplicantPayload(
        applicant_ref="APP-CTX", age=40,
        context={"height_cm": 180, "weight_kg": 81},
    )
    context = SAREngine()._build_formula_context(applicant, ProductConfig(product_code="P", scheme_id=None))
    assert FormulaEngine().evaluate(formula, context) == Decimal("2500")
