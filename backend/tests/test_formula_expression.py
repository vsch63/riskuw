"""Tests for direct formula text conversion into typed sentence steps."""

import pytest

from services.formula_expression import (
    FormulaExpressionError,
    parse_formula_expression,
)


def test_decimal_times_sum_assured_becomes_one_sentence_step():
    parsed = parse_formula_expression(".01 x sum assured", "BENEFIT")

    assert parsed["sentence"] == "0 + (0.01 × SUM_ASSURED)"
    assert parsed["steps"] == [{
        "seq_no": 10,
        "description": "+ 0.01 × SUM_ASSURED",
        "operator": "+",
        "factor": 0.01,
        "parameter_type": "SUM_ASSURED",
        "user_value": None,
        "user_label": None,
        "scale_id": None,
        "reference_table_id": None,
        "condition": None,
    }]


def test_formula_accepts_natural_basis_names_and_preserves_multiple_terms():
    parsed = parse_formula_expression(
        "annual salary * 5 + sum assured / 100 + 250",
        "BASE_PREMIUM",
    )

    assert [step["parameter_type"] for step in parsed["steps"]] == [
        "ANNUAL_SALARY", "SUM_ASSURED", "USER_VALUE"
    ]
    assert [step["factor"] for step in parsed["steps"]] == [5.0, 0.01, 1.0]
    assert [step["operator"] for step in parsed["steps"]] == ["+", "+", "+"]
    assert parsed["steps"][-1]["user_value"] == 250.0


def test_unicode_math_operators_are_normalized():
    parsed = parse_formula_expression("annual salary × .01 + 100 ÷ 2")

    assert [step["parameter_type"] for step in parsed["steps"]] == [
        "ANNUAL_SALARY", "USER_VALUE"
    ]
    assert parsed["steps"][0]["factor"] == 0.01
    assert parsed["steps"][1]["user_value"] == 50.0


def test_basis_denominator_is_lowered_after_the_numerator():
    parsed = parse_formula_expression(".01 / sum assured", "BENEFIT")

    assert [(step["operator"], step["parameter_type"], step["factor"])
            for step in parsed["steps"]] == [
        ("+", "USER_VALUE", 1.0),
        ("/", "SUM_ASSURED", 1.0),
    ]
    assert parsed["steps"][0]["user_value"] == 0.01
    assert parsed["sentence"] == "0 + 0.01 / 1 × SUM_ASSURED"


def test_changing_input_product_is_expanded_into_running_total_steps():
    parsed = parse_formula_expression(
        "1 x sum_assured x rate scale - 5000",
        "BASE_PREMIUM",
        scale_id="rate-scale-1",
    )

    assert [
        (step["operator"], step["parameter_type"], step["factor"], step["user_value"])
        for step in parsed["steps"]
    ] == [
        ("+", "SUM_ASSURED", 1.0, None),
        ("*", "RATE_SCALE", 1.0, None),
        ("-", "USER_VALUE", 1.0, 5000.0),
    ]
    assert parsed["steps"][1]["scale_id"] == "rate-scale-1"
    assert parsed["sentence"] == "0 + 1 × SUM_ASSURED * 1 × RATE_SCALE - 5000"


def test_rate_per_thousand_scale_adds_sum_assured_conversion():
    parsed = parse_formula_expression(
        "sum assured x rate scale",
        "BASE_PREMIUM",
        scale_id="rate-scale-1",
        rate_scale_output_type="RATE_PER_THOUSAND",
    )

    assert [
        (step["operator"], step["parameter_type"], step["factor"])
        for step in parsed["steps"]
    ] == [
        ("+", "SUM_ASSURED", 0.001),
        ("*", "RATE_SCALE", 1.0),
    ]


def test_multiplier_scale_does_not_add_sum_assured_conversion():
    parsed = parse_formula_expression(
        "sum assured x rate scale",
        "BASE_PREMIUM",
        scale_id="multiplier-scale-1",
        rate_scale_output_type="MULTIPLIER",
    )

    assert parsed["steps"][0]["factor"] == 1.0


def test_explicit_rate_per_thousand_conversion_is_not_applied_twice():
    parsed = parse_formula_expression(
        ".001 x sum assured x rate scale",
        "BASE_PREMIUM",
        scale_id="rate-scale-1",
        rate_scale_output_type="RATE_PER_THOUSAND",
    )

    assert parsed["steps"][0]["factor"] == 0.001


def test_rate_scale_requires_a_selected_scale():
    with pytest.raises(FormulaExpressionError, match="Select a rate scale"):
        parse_formula_expression("sum_assured x rate scale - 5000", "BASE_PREMIUM")


def test_numeric_user_label_is_expanded_into_existing_steps():
    parsed = parse_formula_expression(
        "rider_sa x .01 + sum assured x .02",
        "BENEFIT",
        user_label_keys={"rider_sa"},
    )

    assert [
        (step["operator"], step["parameter_type"], step["factor"], step["user_label"])
        for step in parsed["steps"]
    ] == [
        ("+", "USER_LABEL", 1.0, "rider_sa"),
        ("*", "USER_VALUE", 1.0, None),
        ("+", "SUM_ASSURED", 0.02, None),
    ]
    assert parsed["steps"][1]["user_value"] == 0.01


def test_unknown_user_label_is_rejected_without_tenant_label_configuration():
    with pytest.raises(FormulaExpressionError, match="active numeric user label"):
        parse_formula_expression("rider_sa x .01", "BENEFIT")


@pytest.mark.parametrize("expression, context_key", [
    ("bmi", "applicant.bmi"),
    ("existing coverage", "financial.existing_coverage"),
    ("total coverage", "financial.total_coverage"),
    ("coverage multiple", "financial.coverage_multiple"),
    ("systolic bp", "applicant.systolic_bp"),
    ("diastolic bp", "applicant.diastolic_bp"),
    ("a1c", "applicant.a1c"),
])
def test_phase_one_basis_names_lower_to_typed_context_fields(expression, context_key):
    parsed = parse_formula_expression(expression, "BENEFIT")

    assert parsed["steps"][0]["parameter_type"] == "CONTEXT_FIELD"
    assert parsed["steps"][0]["context_key"] == context_key


def test_fcl_accepts_phase_one_context_fields():
    parsed = parse_formula_expression("bmi * 2", "FCL")
    assert parsed["steps"][0]["parameter_type"] == "CONTEXT_FIELD"
    assert parsed["steps"][0]["context_key"] == "applicant.bmi"


def test_complex_premium_formula_converts_to_ordered_typed_sentences():
    parsed = parse_formula_expression(
        "sum assured x rate scale - 5000 + annual salary x .01 "
        "+ bmi x 250 + total coverage x .001 + coverage multiple x 100",
        "BASE_PREMIUM",
        scale_id="demo-rate-scale",
    )

    assert [
        (step["operator"], step["parameter_type"], step.get("context_key"), step["factor"])
        for step in parsed["steps"]
    ] == [
        ("+", "SUM_ASSURED", None, 1.0),
        ("*", "RATE_SCALE", None, 1.0),
        ("-", "USER_VALUE", None, 1.0),
        ("+", "ANNUAL_SALARY", None, 0.01),
        ("+", "CONTEXT_FIELD", "applicant.bmi", 250.0),
        ("+", "CONTEXT_FIELD", "financial.total_coverage", 0.001),
        ("+", "CONTEXT_FIELD", "financial.coverage_multiple", 100.0),
    ]
    assert parsed["steps"][1]["scale_id"] == "demo-rate-scale"


def test_parentheses_and_negative_terms_are_lowered_safely():
    parsed = parse_formula_expression(
        "(sum assured + 1000) * .01 - annual salary * .02"
    )

    assert [(step["parameter_type"], step["operator"], step["factor"])
            for step in parsed["steps"]] == [
        ("SUM_ASSURED", "+", 0.01),
        ("USER_VALUE", "+", 1.0),
        ("ANNUAL_SALARY", "-", 0.02),
    ]
    assert parsed["steps"][1]["user_value"] == 10.0


def test_changing_input_product_is_lowered_instead_of_changed():
    parsed = parse_formula_expression("sum assured * annual salary", "BENEFIT")

    assert [step["parameter_type"] for step in parsed["steps"]] == [
        "SUM_ASSURED", "ANNUAL_SALARY"
    ]
    assert [step["operator"] for step in parsed["steps"]] == ["+", "*"]


def test_fcl_rejects_inputs_that_are_not_in_the_fcl_context():
    with pytest.raises(FormulaExpressionError, match="cannot be used in an FCL"):
        parse_formula_expression(".01 x sum assured", "FCL")


@pytest.mark.parametrize("expression", [
    "", "sum assured / 0", "unknown_basis + 1", "1e100",
])
def test_invalid_formula_text_has_a_clear_error(expression):
    with pytest.raises(FormulaExpressionError):
        parse_formula_expression(expression)
