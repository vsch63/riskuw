"""Tests for tenant branding endpoints."""
import pytest
import os
import sys

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

# Add project root to path so 'backend' package is importable
sys.path.insert(0, '/opt/riskuw')


def test_get_branding_returns_empty_when_not_set():
    """GET /tenant/branding returns empty object when no branding configured."""
    from backend.routers.tenant_branding import get_branding
    from backend.deps import TokenData
    # Use a unique tenant_id to avoid pollution from other tests
    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000099")
    result = get_branding(current)
    assert result == {}


def test_put_branding_creates_and_returns():
    """PUT /tenant/branding creates branding and returns it."""
    from backend.routers.tenant_branding import update_branding, BrandingUpdate
    from backend.deps import TokenData

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    result = update_branding(BrandingUpdate(primary_color="#00d4aa", company_name="Test Corp"), current)
    assert result["primary_color"] == "#00d4aa"
    assert result["company_name"] == "Test Corp"


def test_put_branding_rejects_non_admin():
    """Non-admin users cannot update branding."""
    from backend.routers.tenant_branding import update_branding, BrandingUpdate
    from backend.deps import TokenData
    from fastapi import HTTPException

    current = TokenData(username="user", role="underwriter", tenant_id="00000000-0000-0000-0000-000000000001")
    with pytest.raises(HTTPException) as exc_info:
        update_branding(BrandingUpdate(primary_color="#00d4aa"), current)
    assert exc_info.value.status_code == 403


def test_put_branding_validates_hex_color():
    """PUT /tenant/branding validates hex color format."""
    from backend.routers.tenant_branding import update_branding, BrandingUpdate
    from backend.deps import TokenData
    from pydantic import ValidationError

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")

    # Invalid color format - should raise ValidationError from Pydantic
    with pytest.raises(ValidationError):
        BrandingUpdate(primary_color="not-a-color")

    # Valid color format
    result = update_branding(BrandingUpdate(primary_color="#ff0000"), current)
    assert result["primary_color"] == "#ff0000"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])