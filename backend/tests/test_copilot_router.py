"""
Test copilot router endpoints.
"""
import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from uuid import uuid4
from fastapi.testclient import TestClient
from backend.deps import TokenData, get_current_user
from backend.main import app
from backend.services.copilot_config import CopilotConfig


class TestCopilotRouter:
    """Tests for Copilot API endpoints."""

    @pytest.fixture
    def mock_user(self):
        """Create a mock user for testing."""
        return TokenData(
            username="testuser",
            role="underwriter",
            tenant_id=str(uuid4()),
            token_kind="access",
            session_version=1,
        )

    @pytest.fixture
    def mock_copilot_config(self):
        """Create a mock CopilotConfig that returns False for is_enabled."""
        mock_config = MagicMock(spec=CopilotConfig)
        mock_config.is_enabled = AsyncMock(return_value=False)
        return mock_config

    @pytest.fixture
    def client_with_auth(self, mock_user, mock_copilot_config):
        """Client with mocked authentication and copilot config dependencies."""
        from backend.services.copilot_config import get_copilot_config
        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_copilot_config] = lambda: mock_copilot_config
        with TestClient(app, raise_server_exceptions=True) as c:
            yield c
        app.dependency_overrides.clear()

    def test_copilot_endpoints_require_feature_flag(self, client_with_auth, mock_user, mock_copilot_config):
        """Without copilot_enabled flag, all endpoints return 403."""
        case_id = str(uuid4())

        endpoints = [
                ("POST", f"/api/v1/copilot/cases/{case_id}/summary", {}),
                ("POST", f"/api/v1/copilot/cases/{case_id}/explain", {}),
                ("POST", "/api/v1/copilot/guidelines/ask", {"question": "test"}),
            ]

        for method, endpoint, json_data in endpoints:
            if method == "POST":
                resp = client_with_auth.post(endpoint, json=json_data)
            assert resp.status_code == 403, f"{method} {endpoint} should return 403, got {resp.status_code}: {resp.text}"
            assert "Copilot not enabled" in resp.json().get("detail", "")

    def test_summary_endpoint_requires_auth(self, client):
        """Summary endpoint requires authentication."""
        case_id = str(uuid4())
        resp = client.post(f"/api/v1/copilot/cases/{case_id}/summary", json={})
        assert resp.status_code == 401

    def test_explain_endpoint_requires_auth(self, client):
        """Explain endpoint requires authentication."""
        case_id = str(uuid4())
        resp = client.post(f"/api/v1/copilot/cases/{case_id}/explain", json={})
        assert resp.status_code == 401

    def test_guidelines_ask_endpoint_requires_auth(self, client):
        """Guidelines ask endpoint requires authentication."""
        resp = client.post("/api/v1/copilot/guidelines/ask", json={"question": "test"})
        assert resp.status_code == 401


if __name__ == "__main__":
    pytest.main([__file__, "-v"])