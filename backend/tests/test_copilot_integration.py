"""
Integration tests for RiskUW AI Copilot.

End-to-end tests covering the full copilot flow:
- Case summary generation
- Decision explanation
- Guideline Q&A
- Feedback submission
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock
from uuid import uuid4
from datetime import date, datetime


class TestCopilotIntegration:
    """Integration tests for Copilot service."""

    @pytest.fixture
    def mock_user(self):
        """Create a mock user for testing."""
        from backend.deps import TokenData
        return TokenData(
            username="testuser",
            role="underwriter",
            tenant_id=str(uuid4()),
            token_kind="access",
            session_version=1,
        )

    @pytest.fixture
    def mock_case_context(self):
        """Create a sample case context for testing."""
        return {
            "schema_version": "v1",
            "applicant": {
                "ref": "APP-001",
                "name": "John Doe",
                "age": 35,
                "gender": "MALE",
                "state": "MH",
            },
            "proposal": {
                "application_id": str(uuid4()),
                "application_number": "APP-2024-001",
                "product_type": "INDIVIDUAL_TERM",
                "product_code": "IND-TERM-20",
                "face_amount": "1000000",
                "coverage_term_yrs": 20,
            },
            "benefits": [],
            "exposure": {
                "sar_total": "5000000",
                "fcl_status": "EXCEEDED",
                "nml_status": "WITHIN_LIMIT",
                "notes": ["SAR exceeds FCL limit"],
            },
            "rules_fired": [
                {
                    "rule_id": "FCL_LIMIT",
                    "rule_name": "Free Cover Limit",
                    "hard_stop": True,
                    "debit_points": 0,
                    "inputs": {"sar": 5000000, "fcl": 3000000},
                    "result": {"exceeded": True},
                    "rationale": "Sum at Risk exceeds Free Cover Limit",
                }
            ],
            "requirements": {
                "open": [
                    {"type": "MEDICAL_REPORT", "description": "Medical examination report required", "status": "REQUESTED"}
                ],
                "received": [
                    {"type": "FINANCIAL_DOCS", "description": "Income proof received", "status": "RECEIVED"}
                ],
            },
            "decision": {
                "outcome": "REFERRED",
                "risk_class": "STANDARD",
                "net_debit_points": 5,
                "approved_premium": "1200.00",
                "primary_reason": "FCL exceeded",
                "is_override": False,
            },
            "referral_reasons": [
                {"text": "Sum at Risk exceeds Free Cover Limit", "source_ref": "rule:FCL_LIMIT"},
                {"text": "Outstanding requirement: MEDICAL_REPORT - Medical examination report required", "source_ref": "requirement:MEDICAL_REPORT"},
            ],
            "authority_limits": {
                "uw_authority": "1000000",
                "senior_uw_authority": "5000000",
                "ri_authority": "unlimited",
            },
        }

    @pytest.fixture
    def mock_db_conn(self):
        """Mock database connection for testing."""
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value = mock_cur
        mock_cur.fetchone.return_value = None
        mock_cur.fetchall.return_value = []
        mock_cur.rowcount = 1
        return mock_conn, mock_cur

    @pytest.mark.asyncio
    async def test_full_summary_flow(self, mock_case_context, mock_db_conn):
        """Test complete summary generation flow."""
        from backend.services.copilot_service import CopilotService
        from backend.services.copilot_config import CopilotConfig
        from backend.services.feature_flags import FeatureFlagService, FlagContext

        mock_conn, mock_cur = mock_db_conn

        # Mock feature flag service to return enabled
        mock_flag_service = MagicMock(spec=FeatureFlagService)
        mock_flag_service.is_enabled = AsyncMock(return_value=True)

        config = CopilotConfig(mock_flag_service)
        service = CopilotService(config)

        # Mock database connection
        with patch('backend.services.copilot_service.get_conn', return_value=mock_conn):
            with patch('backend.services.copilot_service.release_conn'):
                # Mock build_case_context to return our test context
                with patch('backend.services.copilot_service.build_case_context', return_value=mock_case_context):
                    # Mock ModelGateway to avoid network calls (patch at module where defined)
                    with patch('backend.services.model_gateway.ModelGateway') as mock_gateway:
                        mock_instance = mock_gateway.return_value
                        mock_instance.complete = AsyncMock(return_value={
                            "schema_version": "v1",
                            "headline": "IND-TERM-20 case referred — 1 referral reason(s)",
                            "referral_reasons": [
                                {"text": "Sum at Risk exceeds Free Cover Limit", "source_ref": "rule:FCL_LIMIT"},
                            ],
                            "exposure": {
                                "sar_total": "5000000",
                                "fcl_status": "EXCEEDED",
                                "nml_status": "WITHIN_LIMIT",
                                "notes": ["SAR exceeds FCL limit"],
                            },
                            "requirements": mock_case_context["requirements"],
                            "attention_items": [
                                {"text": "Rule FCL_LIMIT triggered hard stop", "source_ref": "rule:FCL_LIMIT", "severity": "HIGH"},
                            ],
                            "limitations": ["Generated via deterministic fallback — LLM unavailable"],
                        })

                        tenant_id = uuid4()
                        run_id = await service.generate_summary(
                            case_id=uuid4(),
                            tenant_id=tenant_id,
                            user="testuser",
                        )

                        assert run_id is not None
                        # Verify the run was recorded (mock would be called)
                        assert mock_cur.execute.called

    @pytest.mark.asyncio
    async def test_full_explain_flow(self, mock_case_context, mock_db_conn):
        """Test complete explain decision flow."""
        from backend.services.copilot_service import CopilotService
        from backend.services.copilot_config import CopilotConfig
        from backend.services.feature_flags import FeatureFlagService

        mock_conn, mock_cur = mock_db_conn

        mock_flag_service = MagicMock(spec=FeatureFlagService)
        mock_flag_service.is_enabled = AsyncMock(return_value=True)

        config = CopilotConfig(mock_flag_service)
        service = CopilotService(config)

        with patch('backend.services.copilot_service.get_conn', return_value=mock_conn):
            with patch('backend.services.copilot_service.release_conn'):
                with patch('backend.services.copilot_service.build_case_context', return_value=mock_case_context):
                    with patch('backend.services.model_gateway.ModelGateway') as mock_gateway:
                        mock_instance = mock_gateway.return_value
                        mock_instance.complete = AsyncMock(return_value={
                            "why_referred": [
                                {"text": "Sum at Risk exceeds Free Cover Limit", "source_ref": "rule:FCL_LIMIT"},
                            ],
                            "triggered_rules": [
                                {
                                    "rule_id": "FCL_LIMIT",
                                    "rule_name": "Free Cover Limit",
                                    "hard_stop": True,
                                    "inputs": {"sar": 5000000, "fcl": 3000000},
                                    "result": {"exceeded": True},
                                    "rationale": "Sum at Risk exceeds Free Cover Limit",
                                }
                            ],
                            "exposure_analysis": {
                                "sar_vs_fcl": "SAR: 5000000, FCL: EXCEEDED",
                                "nml_status": "WITHIN_LIMIT",
                                "notes": ["SAR exceeds FCL limit"],
                            },
                            "outstanding_requirements": [
                                {"type": "MEDICAL_REPORT", "description": "Medical examination report required", "source_ref": "requirement:MEDICAL_REPORT"},
                            ],
                            "applicable_guidelines": [],
                            "underwriter_attention": [
                                {"text": "Generated via deterministic fallback — LLM unavailable", "source_ref": "system:fallback", "priority": "LOW"},
                            ],
                        })

                        tenant_id = uuid4()
                        run_id = await service.explain_decision(
                            case_id=uuid4(),
                            tenant_id=tenant_id,
                            user="testuser",
                        )

                        assert run_id is not None
                        assert mock_cur.execute.called

    @pytest.mark.asyncio
    async def test_full_guideline_qa_flow(self, mock_case_context, mock_db_conn):
        """Test complete guideline Q&A flow."""
        from backend.services.copilot_service import CopilotService
        from backend.services.copilot_config import CopilotConfig
        from backend.services.feature_flags import FeatureFlagService

        mock_conn, mock_cur = mock_db_conn

        mock_flag_service = MagicMock(spec=FeatureFlagService)
        mock_flag_service.is_enabled = AsyncMock(return_value=True)

        config = CopilotConfig(mock_flag_service)
        service = CopilotService(config)

        # Also need to mock RAG service database connection
        rag_mock_conn = MagicMock()
        rag_mock_cur = MagicMock()
        rag_mock_conn.cursor.return_value = rag_mock_cur
        rag_mock_cur.fetchone.return_value = None
        rag_mock_cur.fetchall.return_value = []
        rag_mock_cur.rowcount = 0

        with patch('backend.services.copilot_service.get_conn', return_value=mock_conn):
            with patch('backend.services.copilot_service.release_conn'):
                with patch('backend.services.copilot_service.build_case_context', return_value=mock_case_context):
                    # Patch RAG service database connection
                    with patch('backend.services.rag_service.get_conn', return_value=rag_mock_conn):
                        with patch('backend.services.rag_service.release_conn'):
                            # Patch RAGService at module where defined
                            with patch('backend.services.rag_service.RAGService') as mock_rag:
                                mock_rag_instance = mock_rag.return_value
                                mock_rag_instance.search = AsyncMock(return_value=[])

                                with patch('backend.services.model_gateway.ModelGateway') as mock_gateway:
                                    mock_instance = mock_gateway.return_value
                                    mock_instance.complete = AsyncMock(return_value={
                                        "answer": "Information not found in available guidelines.",
                                        "passages": [],
                                        "found": False,
                                    })

                                    tenant_id = uuid4()
                                    result = await service.ask_guidelines(
                                        question="What are medical requirements for high SAR?",
                                        case_id=uuid4(),
                                        product_code="IND-TERM-20",
                                        reinsurer_code=None,
                                        tenant_id=tenant_id,
                                        user="testuser",
                                    )

                                    assert "answer" in result
                                    assert "passages" in result
                                    assert "found" in result
                                    assert result["found"] is False

    @pytest.mark.asyncio
    async def test_feedback_submission_flow(self, mock_case_context, mock_db_conn):
        """Test feedback submission and recording."""
        from backend.services.copilot_service import CopilotService
        from backend.services.copilot_config import CopilotConfig
        from backend.services.feature_flags import FeatureFlagService
        from uuid import UUID

        mock_conn, mock_cur = mock_db_conn

        mock_flag_service = MagicMock(spec=FeatureFlagService)
        mock_flag_service.is_enabled = AsyncMock(return_value=True)

        config = CopilotConfig(mock_flag_service)
        service = CopilotService(config)

        # Track the run_id that gets generated
        generated_run_id = None

        # Mock fetchone to return a run when checking for existence in submit_feedback
        def mock_fetchone(*args, **kwargs):
            # Check if this is the feedback verification query
            if mock_cur.execute.call_args:
                query = mock_cur.execute.call_args[0][0]
                if "SELECT id FROM copilot_run WHERE id" in query:
                    # Return a mock row indicating run exists
                    class MockRow:
                        def __init__(self):
                            self.id = str(generated_run_id) if generated_run_id else str(uuid4())
                    return MockRow()
            return None

        mock_cur.fetchone.side_effect = mock_fetchone

        with patch('backend.services.copilot_service.get_conn', return_value=mock_conn):
            with patch('backend.services.copilot_service.release_conn'):
                with patch('backend.services.copilot_service.build_case_context', return_value=mock_case_context):
                    with patch('backend.services.model_gateway.ModelGateway') as mock_gateway:
                        mock_instance = mock_gateway.return_value
                        mock_instance.complete = AsyncMock(return_value={
                            "schema_version": "v1",
                            "headline": "Test summary",
                            "referral_reasons": [],
                            "exposure": {"sar_total": "1000000", "fcl_status": "WITHIN_LIMIT", "nml_status": "WITHIN_LIMIT", "notes": []},
                            "requirements": {"open": [], "received": []},
                            "attention_items": [],
                            "limitations": [],
                        })

                        tenant_id = uuid4()
                        run_id = await service.generate_summary(
                            case_id=uuid4(),
                            tenant_id=tenant_id,
                            user="testuser",
                        )
                        generated_run_id = run_id

                        # Submit feedback
                        feedback_id = await service.submit_feedback(
                            run_id=run_id,
                            action="accepted",
                            edited_text=None,
                            reason="Summary looks good",
                            tenant_id=tenant_id,
                            user="testuser",
                        )

                        assert feedback_id is not None
                        assert mock_cur.execute.called


class TestCopilotValidationIntegration:
    """Integration tests for output validation."""

    def test_summary_validation_integration(self):
        """Test that summary output passes validation."""
        from backend.services.output_validator import validate_summary
        from backend.services.copilot_prompts import render_fallback_summary

        context = {
            "proposal": {"product_code": "IND-TERM-20"},
            "decision": {"outcome": "REFERRED", "approved_premium": "1000.00"},
            "exposure": {"sar_total": "500000", "fcl_status": "EXCEEDED", "nml_status": "WITHIN_LIMIT", "notes": []},
            "referral_reasons": [{"text": "SAR exceeds FCL", "source_ref": "rule:FCL_LIMIT"}],
            "rules_fired": [{"rule_id": "FCL_LIMIT", "rule_name": "Free Cover Limit", "hard_stop": True, "rationale": "SAR exceeds limit"}],
            "requirements": {"open": [], "received": []},
        }

        summary = render_fallback_summary(context)
        result = validate_summary(summary, context)

        assert result.valid is True
        assert result.errors == []

    def test_explain_validation_integration(self):
        """Test that explain output passes validation."""
        from backend.services.output_validator import validate_explain
        from backend.services.copilot_prompts import render_fallback_explain

        context = {
            "referral_reasons": [{"text": "SAR exceeds FCL", "source_ref": "rule:FCL_LIMIT"}],
            "rules_fired": [{"rule_id": "FCL_LIMIT", "rule_name": "Free Cover Limit", "hard_stop": True, "rationale": "SAR exceeds limit", "inputs": {}, "result": {}}],
            "requirements": {"open": [], "received": []},
            "exposure": {"sar_total": "500000", "fcl_status": "EXCEEDED", "nml_status": "WITHIN_LIMIT", "notes": []},
        }

        explain = render_fallback_explain(context)
        result = validate_explain(explain, context)

        assert result.valid is True
        assert result.errors == []

    def test_guideline_qa_validation_integration(self):
        """Test that guideline Q&A output passes validation."""
        from backend.services.output_validator import validate_guideline_qa
        from backend.services.copilot_prompts import render_fallback_guideline_qa

        context = {
            "proposal": {"product_code": "IND-TERM-20"},
        }
        passages = [
            {"doc_id": "123", "version": "1.0", "section_heading": "Medical", "content": "Medical reports required", "similarity_score": 0.9},
        ]

        qa = render_fallback_guideline_qa("What are medical requirements?", passages)
        result = validate_guideline_qa(qa, context, passages)

        assert result.valid is True
        assert result.errors == []


class TestRAGServiceIntegration:
    """Integration tests for RAG service with database."""

    @pytest.fixture
    def mock_rag_db_conn(self):
        """Mock database connection for RAG service testing."""
        mock_conn = MagicMock()
        mock_cur = MagicMock()
        mock_conn.cursor.return_value = mock_cur
        mock_cur.fetchone.return_value = None  # pgvector not available
        mock_cur.fetchall.return_value = []
        mock_cur.rowcount = 0
        return mock_conn, mock_cur

    @pytest.mark.asyncio
    async def test_rag_search_filters_by_approval_status(self, mock_rag_db_conn):
        """Test that RAG only returns approved documents."""
        from backend.services.rag_service import RAGService
        from uuid import uuid4
        from datetime import date

        mock_conn, mock_cur = mock_rag_db_conn
        service = RAGService()
        tenant_id = uuid4()

        # Mock database connection
        with patch('backend.services.rag_service.get_conn', return_value=mock_conn):
            with patch('backend.services.rag_service.release_conn'):
                # Search - should only return approved docs
                results = await service.search(
                    query="test",
                    tenant_id=tenant_id,
                    product_code="IND-TERM-20",
                    reinsurer_code=None,
                    effective_date=date.today(),
                    top_k=10,
                )

                # Verify query was executed with status = 'approved' filter
                assert mock_cur.execute.called
                # Check the query contains the approval filter
                call_args = mock_cur.execute.call_args_list
                for call in call_args:
                    query_str = call[0][0]
                    if "status = 'approved'" in query_str:
                        break
                else:
                    pytest.fail("Query should contain 'status = approved' filter")

    @pytest.mark.asyncio
    async def test_rag_search_filters_by_effective_date(self, mock_rag_db_conn):
        """Test that RAG filters by effective date."""
        from backend.services.rag_service import RAGService
        from uuid import uuid4
        from datetime import date

        mock_conn, mock_cur = mock_rag_db_conn
        service = RAGService()
        tenant_id = uuid4()

        with patch('backend.services.rag_service.get_conn', return_value=mock_conn):
            with patch('backend.services.rag_service.release_conn'):
                # Search with today's date
                results = await service.search(
                    query="test",
                    tenant_id=tenant_id,
                    product_code="IND-TERM-20",
                    reinsurer_code=None,
                    effective_date=date.today(),
                    top_k=10,
                )

                # Verify query was executed with effective date filters
                assert mock_cur.execute.called
                call_args = mock_cur.execute.call_args_list
                for call in call_args:
                    query_str = call[0][0]
                    if "effective_from <=" in query_str and "effective_to" in query_str:
                        break
                else:
                    pytest.fail("Query should contain effective date filters")


class TestFeatureFlagIntegration:
    """Integration tests for feature flag enforcement."""

    def test_copilot_disabled_by_default(self):
        """Test that copilot is disabled by default."""
        from backend.services.copilot_config import CopilotConfig
        from backend.services.feature_flags import FeatureFlagService, FlagContext
        from uuid import uuid4

        mock_flag_service = MagicMock(spec=FeatureFlagService)
        mock_flag_service.is_enabled = AsyncMock(return_value=False)

        config = CopilotConfig(mock_flag_service)

        import asyncio
        result = asyncio.run(config.is_enabled(uuid4()))
        assert result is False

    def test_copilot_enabled_per_tenant(self):
        """Test that copilot can be enabled per tenant."""
        from backend.services.copilot_config import CopilotConfig
        from backend.services.feature_flags import FeatureFlagService
        from uuid import uuid4

        mock_flag_service = MagicMock(spec=FeatureFlagService)
        mock_flag_service.is_enabled = AsyncMock(return_value=True)

        config = CopilotConfig(mock_flag_service)

        import asyncio
        result = asyncio.run(config.is_enabled(uuid4()))
        assert result is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])