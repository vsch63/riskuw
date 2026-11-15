"""
Test copilot case context builder.
"""
import pytest
from uuid import uuid4
from unittest.mock import patch, AsyncMock, MagicMock
from decimal import Decimal
from datetime import datetime


class TestCopilotContext:
    """Tests for CaseContext builder."""

    @pytest.fixture
    def mock_db_response(self):
        """Mock database response for a complete case."""
        case_id = str(uuid4())
        app_id = str(uuid4())
        decision_id = str(uuid4())
        tenant_id = str(uuid4())

        return {
            "case_id": case_id,
            "case_number": "CASE-240115001",
            "application_id": app_id,
            "product_type": "INDIVIDUAL",
            "case_status": "PENDING_REVIEW",
            "decision_pathway": "REFERRED",
            "product_code": "TERM_LIFE",
            "applicant_age": 35,
            "case_face_amount": Decimal("5000000"),
            "application_id": app_id,
            "application_number": "APP-240115001",
            "app_product_type": "INDIVIDUAL",
            "app_product_code": "TERM_LIFE",
            "channel": "ONLINE",
            "applicant_ref": "APP-REF-001",
            "age": 35,
            "gender": "M",
            "state": "MH",
            "citizenship": "IN",
            "face_amount": Decimal("5000000"),
            "coverage_term_yrs": 20,
            "is_replacement": False,
            "app_status": "IN_REVIEW",
            "decision_id": decision_id,
            "outcome": "REFERRED",
            "risk_class": "STANDARD",
            "total_debit_points": 15,
            "total_credit_points": 5,
            "net_debit_points": 10,
            "approved_face_amount": Decimal("5000000"),
            "approved_premium": Decimal("45000"),
            "decline_reason_code": None,
            "adverse_action_text": "FCL exceeded on main benefit",
            "findings_json": {
                "rules_fired": [
                    {
                        "rule": "FCL_CHECK",
                        "name": "Free Cover Limit Check",
                        "hard_stop": True,
                        "debit_points": 10,
                        "inputs": {"sum_assured": "5000000", "fcl_limit": "3000000"},
                        "result": {"exceeded_by": "2000000"},
                        "rationale": "Sum assured exceeds Free Cover Limit by 2,000,000"
                    },
                    {
                        "rule": "AGE_BAND_LOADING",
                        "name": "Age Band Loading",
                        "hard_stop": False,
                        "debit_points": 5,
                        "inputs": {"age": 35},
                        "result": {"loading_pct": 15},
                        "rationale": "Age 35 falls in 15% loading band"
                    }
                ],
                "error_codes": [],
                "raw_result": {"total_sar": "5000000"}
            },
            "is_override": False,
            "primary_reason": "FCL exceeded on main benefit",
            "full_name": "John Doe",
            "email": "john.doe@example.com",
            "mobile": "+91-9876543210",
            "occupation": "Software Engineer",
            "annual_income": Decimal("1500000"),
            "medical_profile": {"height_cm": 175, "weight_kg": 70}
        }

    @pytest.fixture
    def mock_requirements(self):
        """Mock requirements data."""
        return [
            {
                "requirement_type": "MEDICAL_REPORT",
                "description": "Full medical examination report",
                "status": "REQUESTED",
                "requested_at": datetime(2024, 1, 15, 10, 0, 0),
                "received_at": None,
                "notes": "Required due to FCL exceedance"
            },
            {
                "requirement_type": "FINANCIAL_DOCS",
                "description": "Income tax returns for last 3 years",
                "status": "RECEIVED",
                "requested_at": datetime(2024, 1, 15, 10, 0, 0),
                "received_at": datetime(2024, 1, 20, 14, 0, 0),
                "notes": "Verified"
            }
        ]

    @pytest.mark.asyncio
    async def test_case_context_builds_complete_payload(self, mock_db_response, mock_requirements):
        """Verify all required sections present in case context."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur

            # First call: base case data
            # Second call: requirements
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            # Mock release_conn
            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        # Verify all required sections present
        assert "applicant" in context
        assert "proposal" in context
        assert "benefits" in context
        assert "exposure" in context
        assert "rules_fired" in context
        assert "requirements" in context
        assert "decision" in context
        assert "referral_reasons" in context
        assert "authority_limits" in context
        assert context["schema_version"] == "v1"

    @pytest.mark.asyncio
    async def test_case_context_applicant_section(self, mock_db_response, mock_requirements):
        """Verify applicant section has required fields."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        applicant = context["applicant"]
        assert "ref" in applicant
        assert "name" in applicant
        assert "age" in applicant
        assert "gender" in applicant
        assert "state" in applicant
        assert "email" in applicant

    @pytest.mark.asyncio
    async def test_case_context_proposal_section(self, mock_db_response, mock_requirements):
        """Verify proposal section has required fields."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        proposal = context["proposal"]
        assert "application_id" in proposal
        assert "application_number" in proposal
        assert "product_type" in proposal
        assert "product_code" in proposal
        assert "face_amount" in proposal
        assert "coverage_term_yrs" in proposal
        assert "channel" in proposal

    @pytest.mark.asyncio
    async def test_case_context_exposure_section(self, mock_db_response, mock_requirements):
        """Verify exposure section has required fields."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        exposure = context["exposure"]
        assert "sar_total" in exposure
        assert "fcl_status" in exposure
        assert "nml_status" in exposure
        assert "notes" in exposure
        assert isinstance(exposure["notes"], list)

    @pytest.mark.asyncio
    async def test_case_context_rules_fired_section(self, mock_db_response, mock_requirements):
        """Verify rules_fired section has required fields."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        rules = context["rules_fired"]
        assert isinstance(rules, list)
        assert len(rules) == 2  # Two rules in mock data
        for rule in rules:
            assert "rule_id" in rule
            assert "rule_name" in rule
            assert "hard_stop" in rule
            assert "debit_points" in rule
            assert "inputs" in rule
            assert "result" in rule
            assert "rationale" in rule

    @pytest.mark.asyncio
    async def test_case_context_requirements_section(self, mock_db_response, mock_requirements):
        """Verify requirements section has open and received lists."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        requirements = context["requirements"]
        assert "open" in requirements
        assert "received" in requirements
        assert isinstance(requirements["open"], list)
        assert isinstance(requirements["received"], list)
        assert len(requirements["open"]) == 1
        assert len(requirements["received"]) == 1

    @pytest.mark.asyncio
    async def test_case_context_decision_section(self, mock_db_response, mock_requirements):
        """Verify decision section has required fields."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        decision = context["decision"]
        assert "outcome" in decision
        assert "risk_class" in decision
        assert "net_debit_points" in decision
        assert "approved_premium" in decision
        assert "primary_reason" in decision

    @pytest.mark.asyncio
    async def test_case_context_referral_reasons_section(self, mock_db_response, mock_requirements):
        """Verify referral_reasons section structure."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        referral_reasons = context["referral_reasons"]
        assert isinstance(referral_reasons, list)
        assert len(referral_reasons) >= 2  # At least hard_stop rule + open requirement
        for reason in referral_reasons:
            assert "text" in reason
            assert "source_ref" in reason

    @pytest.mark.asyncio
    async def test_case_context_authority_limits_section(self, mock_db_response, mock_requirements):
        """Verify authority_limits section structure."""
        from backend.services.copilot_context import build_case_context

        with patch("backend.services.copilot_context.get_conn") as mock_get_conn:
            mock_conn = MagicMock()
            mock_cur = MagicMock()
            mock_get_conn.return_value = mock_conn
            mock_conn.cursor.return_value = mock_cur
            mock_cur.fetchone.side_effect = [mock_db_response, None]
            mock_cur.fetchall.return_value = mock_requirements

            with patch("backend.services.copilot_context.release_conn"):
                case_id = mock_db_response["case_id"]
                tenant_id = str(uuid4())
                context = await build_case_context(case_id=case_id, tenant_id=tenant_id)

        authority = context["authority_limits"]
        assert "uw_authority" in authority
        assert "senior_uw_authority" in authority
        assert "ri_authority" in authority