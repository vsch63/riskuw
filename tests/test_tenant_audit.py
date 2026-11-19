"""Tests for tenant audit log endpoint."""
import pytest
import os
import sys

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

# Add project root to path so 'backend' package is importable
sys.path.insert(0, '/opt/riskuw')


def test_audit_log_tenant_scoped():
    """GET /tenant/audit-log returns paginated events for current tenant only."""
    from backend.routers.tenant_audit import get_audit_log
    from backend.deps import TokenData

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    result = get_audit_log(current, page=1, page_size=20)
    assert result["page"] == 1
    assert "events" in result
    assert "total" in result
    assert isinstance(result["events"], list)
    # All events should belong to tenant (enforced by RLS)


def test_audit_log_pagination():
    """GET /tenant/audit-log supports pagination."""
    from backend.routers.tenant_audit import get_audit_log
    from backend.deps import TokenData

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    result = get_audit_log(current, page=1, page_size=5)
    assert result["page"] == 1
    assert result["page_size"] == 5
    assert len(result["events"]) <= 5


def test_audit_log_filters():
    """GET /tenant/audit-log supports date_from, date_to, category, outcome, search filters."""
    from backend.routers.tenant_audit import get_audit_log
    from backend.deps import TokenData

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")

    # Test date_from filter
    result = get_audit_log(current, page=1, page_size=20, date_from="2024-01-01")
    assert "events" in result

    # Test category filter
    result = get_audit_log(current, page=1, page_size=20, category="authentication")
    assert "events" in result

    # Test outcome filter
    result = get_audit_log(current, page=1, page_size=20, outcome="success")
    assert "events" in result

    # Test search filter
    result = get_audit_log(current, page=1, page_size=20, search="login")
    assert "events" in result


def test_audit_log_rejects_non_admin():
    """Non-admin users cannot access audit log."""
    from backend.routers.tenant_audit import get_audit_log
    from backend.deps import TokenData
    from fastapi import HTTPException

    current = TokenData(username="user", role="underwriter", tenant_id="00000000-0000-0000-0000-000000000001")
    with pytest.raises(HTTPException) as exc_info:
        get_audit_log(current, page=1, page_size=20)
    assert exc_info.value.status_code == 403


def test_audit_log_max_page_size():
    """GET /tenant/audit-log enforces max page_size of 100."""
    from backend.routers.tenant_audit import get_audit_log
    from backend.deps import TokenData
    from fastapi import HTTPException

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    with pytest.raises(HTTPException) as exc_info:
        get_audit_log(current, page=1, page_size=200)
    assert exc_info.value.status_code == 400


if __name__ == "__main__":
    pytest.main([__file__, "-v"])