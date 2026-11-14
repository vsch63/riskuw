"""Contract tests for the canonical formula parameter registry."""

from services.formula_registry import (
    FORMULA_TYPES,
    PARAMETER_CODES,
    get_parameter_spec,
    metadata,
)


EXPECTED_PARAMETER_CODES = {
    "USER_VALUE", "USER_LABEL", "SUM_ASSURED", "FACE_AMOUNT", "RATE_SCALE",
    "REFERENCE_TABLE", "DEBIT_POINTS", "POLICY_TERM", "ANNUAL_INCOME",
    "ANNUAL_SALARY", "SCHEME_MEMBER_COUNT", "EMPLOYER_CODE", "POLICY_RESERVE",
    "FUND_VALUE", "AGE", "CONTEXT_FIELD", "PREVIOUS_RESULT",
}


def test_all_persisted_parameter_codes_are_in_one_registry():
    assert PARAMETER_CODES == EXPECTED_PARAMETER_CODES
    assert len(metadata()["parameters"]) == len(EXPECTED_PARAMETER_CODES)


def test_context_field_is_the_only_parameter_requiring_context_key():
    assert get_parameter_spec("CONTEXT_FIELD").requires == "context_key"
    assert get_parameter_spec("SUM_ASSURED").requires is None


def test_formula_type_registry_includes_all_database_formula_types():
    assert FORMULA_TYPES == {
        "BASE_PREMIUM", "SUBSTANDARD_LOADING", "FLAT_EXTRA", "GST", "PREMIUM",
        "BENEFIT", "FCL", "SAR", "MEDICAL", "FINANCIAL", "REINSURANCE", "DECISION",
    }
