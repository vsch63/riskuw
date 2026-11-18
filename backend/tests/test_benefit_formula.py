"""Focused tests for product-scoped BENEFIT formulas."""

from services.premium_engine import PremiumEngine
from services import uw_engine


class _Cursor:
    def __init__(self):
        self.rows = []
        self.one = None

    def execute(self, sql, params=None):
        text = " ".join(sql.split())
        params = params or ()
        self.rows = []
        self.one = None

        if "FROM uw_formula" in text and "SELECT id, formula_name" in text:
            formula_type = params[0]
            if formula_type == "BENEFIT":
                self.one = {
                    "id": "00000000-0000-0000-0000-000000000101",
                    "formula_name": "Group Life Salary Multiple",
                    "description": "Annual salary multiplied by five",
                    "product_code": "GRP-TERM-1",
                }
            elif formula_type == "BASE_PREMIUM":
                self.one = {
                    "id": "00000000-0000-0000-0000-000000000102",
                    "formula_name": "Flat Demo Premium",
                    "description": "Test premium",
                    "product_code": "GRP-TERM-1",
                }
        elif "FROM uw_formula_step" in text:
            formula_id = str(params[0])
            if formula_id.endswith("101"):
                self.rows = [{
                    "seq_no": 10,
                    "description": "Five times annual salary",
                    "operator": "+",
                    "factor": 5,
                    "parameter_type": "ANNUAL_SALARY",
                    "user_value": None,
                    "user_label": None,
                    "scale_id": None,
                    "reference_table_id": None,
                    "condition": None,
                }]
            elif formula_id.endswith("102"):
                self.rows = [{
                    "seq_no": 10,
                    "description": "Flat premium",
                    "operator": "+",
                    "factor": 1,
                    "parameter_type": "USER_VALUE",
                    "user_value": 100,
                    "user_label": None,
                    "scale_id": None,
                    "reference_table_id": None,
                    "condition": None,
                }]
        elif "FROM premium_modal_factor" in text or "FROM premium_gst_config" in text:
            # BENEFIT formulas must not reach these tables. Premium formulas
            # may, and the engine has safe defaults when no row exists.
            self.one = None

    def fetchone(self):
        return self.one

    def fetchall(self):
        return self.rows

    def close(self):
        pass


class _Connection:
    def cursor(self):
        return _Cursor()


class _LargePremiumCursor(_Cursor):
    def execute(self, sql, params=None):
        super().execute(sql, params)
        if "FROM uw_formula_step" in " ".join(sql.split()):
            self.rows = [{
                "seq_no": 10,
                "description": "Five times annual salary",
                "operator": "+",
                "factor": 5,
                "parameter_type": "ANNUAL_SALARY",
                "user_value": None,
                "user_label": None,
                "scale_id": None,
                "reference_table_id": None,
                "condition": None,
            }]


class _LargePremiumConnection:
    def cursor(self):
        return _LargePremiumCursor()


def test_benefit_formula_returns_amount_without_premium_post_processing():
    result = PremiumEngine(_Connection(), tenant_id="tenant").calculate(
        product_code="GRP-TERM-1",
        applicant={"annual_salary": 1_000_000, "face_amount": 0},
        uw_result={},
        formula_type="BENEFIT",
    )

    assert result["formula_found"] is True
    assert result["benefit_amount"] == 5_000_000
    assert result["calculated_value"] == 5_000_000
    assert result["annual_premium"] is None
    assert "all_modes" not in result
    assert "gst_first_year" in result and result["gst_first_year"] is None


def test_oversized_premium_becomes_configuration_error_instead_of_db_overflow():
    result = PremiumEngine(_LargePremiumConnection(), tenant_id="tenant").calculate(
        product_code="GRP-TERM-1",
        applicant={"annual_salary": 100_000_000, "face_amount": 0},
        uw_result={},
        formula_type="BASE_PREMIUM",
    )

    # The fake formula is five times annual salary: 500m would overflow the
    # NUMERIC(12,4) decision column. The engine must return a safe error result
    # for the underwriting workflow to refer rather than raising at persistence.
    assert result["formula_found"] is True
    assert "supported persisted maximum" in result["error"]
    assert result["annual_premium"] is None


def test_rate_per_thousand_style_formula_calculates_realistic_premium():
    engine = PremiumEngine(None, tenant_id="tenant")
    engine._get_formula = lambda *_args: {
        "id": "synthetic-base",
        "formula_name": "Rate per thousand",
    }
    engine._get_steps = lambda *_args: [
        {
            "seq_no": 10, "description": "Face amount in thousands",
            "operator": "+", "factor": 0.001,
            "parameter_type": "SUM_ASSURED", "user_value": None,
            "user_label": None, "scale_id": None,
            "reference_table_id": None, "condition": None,
        },
        {
            "seq_no": 20, "description": "Age-band rate",
            "operator": "*", "factor": 1,
            "parameter_type": "USER_VALUE", "user_value": 1.55,
            "user_label": None, "scale_id": None,
            "reference_table_id": None, "condition": None,
        },
    ]
    engine._get_modal_factor = lambda *_args: 1.0
    engine._get_gst_config = lambda *_args: {"first_year_rate": 0, "renewal_rate": 0}

    result = engine.calculate(
        product_code="SYNTHETIC",
        applicant={"face_amount": 5_000_000, "age": 35},
        uw_result={},
    )

    assert result["error"] is None
    assert result["annual_premium"] == 7_750


def test_product_term_text_is_normalized_for_eligibility():
    assert uw_engine._available_terms("[1, 5, 20]") == [1, 5, 20]
    assert uw_engine._available_terms("1, 5, 20") == [1, 5, 20]
    assert uw_engine._available_terms("{1,5,20}") == [1, 5, 20]
    assert uw_engine._available_terms("{}") == []
    assert uw_engine._available_terms([1, "20", 1]) == [1, 20]


def test_hard_decline_preserves_submitted_and_effective_face_amounts():
    result = uw_engine._hard_decline(
        "Face amount 25000 below product minimum 100000",
        "APP-TEST",
        [],
        face_amount=25_000,
        submitted_face_amount=1_000_000,
        benefit_amount=25_000,
        benefit_detail={"formula_name": "Synthetic benefit formula"},
    )

    assert result["submitted_face_amount"] == 1_000_000
    assert result["face_amount"] == 25_000
    assert result["benefit_detail"]["formula_name"] == "Synthetic benefit formula"


def test_underwriting_uses_benefit_formula_before_face_amount_eligibility(monkeypatch):
    monkeypatch.setattr(
        uw_engine,
        "_get_thresholds",
        lambda product_code, tenant_id: {
            "stp_threshold": 75,
            "refer_threshold": 150,
            "decline_threshold": 200,
        },
    )
    monkeypatch.setattr(
        uw_engine,
        "_get_product",
        lambda product_code, tenant_id: {
            "min_age": 18,
            "max_age": 70,
            "min_face": 1_000_000,
            "max_face": 10_000_000,
            "is_gi": False,
            "is_group_product": True,
        },
    )
    monkeypatch.setattr(uw_engine, "_load_standards", lambda tenant_id, product_code: [])
    monkeypatch.setattr("backend.database.get_conn", lambda: _Connection())
    monkeypatch.setattr("backend.database.release_conn", lambda conn: None)

    result = uw_engine.run_evaluation(
        {
            "applicant_ref": "GROUP-001",
            "age": 35,
            "gender": "MALE",
            "product_code": "GRP-TERM-1",
            "face_amount": 0,
            "annual_salary": 1_000_000,
            "coverage_term_yrs": 1,
            "tobacco_status": "NEVER",
            "occupation_class": "1",
        },
        actor="test",
        tenant_id="tenant",
    )

    assert result["outcome"] == "APPROVED_STP"
    assert result["face_amount"] == 5_000_000
    assert result["benefit_amount"] == 5_000_000
    assert result["benefit_detail"]["formula_name"] == "Group Life Salary Multiple"


def test_explicit_face_amount_is_not_replaced_by_benefit_formula(monkeypatch):
    monkeypatch.setattr(
        uw_engine,
        "_get_thresholds",
        lambda product_code, tenant_id: {
            "stp_threshold": 75,
            "refer_threshold": 150,
            "decline_threshold": 200,
        },
    )
    monkeypatch.setattr(
        uw_engine,
        "_get_product",
        lambda product_code, tenant_id: {
            "min_age": 18,
            "max_age": 70,
            "min_face": 100_000,
            "max_face": 10_000_000,
            "is_gi": False,
        },
    )
    monkeypatch.setattr(uw_engine, "_load_standards", lambda tenant_id, product_code: [])
    monkeypatch.setattr("backend.database.get_conn", lambda: _Connection())
    monkeypatch.setattr("backend.database.release_conn", lambda conn: None)

    result = uw_engine.run_evaluation(
        {
            "applicant_ref": "GROUP-EXPLICIT",
            "age": 35,
            "gender": "MALE",
            "product_code": "GRP-TERM-1",
            "face_amount": 1_000_000,
            "annual_salary": 5_000,
            "coverage_term_yrs": 1,
        },
        actor="test",
        tenant_id=None,
    )

    assert result["outcome"] == "APPROVED_STP"
    assert result["submitted_face_amount"] == 1_000_000
    assert result["face_amount"] == 1_000_000
    assert result["benefit_amount"] == 1_000_000
