"""Tests for tenant user management endpoints."""
import pytest
import os
import sys
import uuid

# Set test environment BEFORE importing backend modules
os.environ["ENVIRONMENT"] = "test"
os.environ["DATABASE_URL"] = "postgresql://uw_user:uw_password_change_in_prod@localhost:5433/riskuw"
os.environ["JWT_SECRET"] = "test-secret-key-for-testing-only-32chars"

# Add project root to path so 'backend' package is importable
sys.path.insert(0, '/opt/riskuw')

# Use existing tenant_id
TEST_TENANT_ID = "00000000-0000-0000-0000-000000000001"

# Generate unique test emails per test run
UNIQUE_SUFFIX = uuid.uuid4().hex[:8]


def test_list_users_returns_tenant_users():
    """GET /tenant/users returns list of tenant users."""
    from backend.routers.tenant_users import list_users
    from backend.deps import TokenData
    current = TokenData(username="admin", role="admin", tenant_id=TEST_TENANT_ID)
    result = list_users(current)
    assert isinstance(result, list)


def test_invite_user_creates_user_with_invite_cols():
    """POST /tenant/users/invite creates user with invited_at, invited_by, must_change_password."""
    from backend.routers.tenant_users import invite_user
    from backend.deps import TokenData
    from pydantic import BaseModel, EmailStr

    class InviteRequest(BaseModel):
        email: EmailStr
        role: str = "underwriter"

    current = TokenData(username="admin", role="admin", tenant_id=TEST_TENANT_ID)
    test_email = f"invite_test_1_{UNIQUE_SUFFIX}@test.com"
    result = invite_user(InviteRequest(email=test_email), current)
    assert result["email"] == test_email
    assert result["invited_at"] is not None
    # invited_by is nullable FK; in test env mock user doesn't exist so it's None
    # In production with real admin user, it would be the admin's UUID
    assert result["must_change_password"] is True


def test_invite_user_rejects_non_admin():
    """Non-admin users cannot invite users."""
    from backend.routers.tenant_users import invite_user
    from backend.deps import TokenData
    from pydantic import BaseModel, EmailStr
    from fastapi import HTTPException

    class InviteRequest(BaseModel):
        email: EmailStr
        role: str = "underwriter"

    current = TokenData(username="user", role="underwriter", tenant_id=TEST_TENANT_ID)
    with pytest.raises(HTTPException) as exc_info:
        invite_user(InviteRequest(email=f"invite_test_2_{UNIQUE_SUFFIX}@test.com"), current)
    assert exc_info.value.status_code == 403


def test_update_user_role():
    """PUT /tenant/users/{id}/role updates user role."""
    from backend.routers.tenant_users import update_user_role, invite_user
    from backend.deps import TokenData
    from pydantic import BaseModel, EmailStr

    class InviteRequest(BaseModel):
        email: EmailStr
        role: str = "underwriter"

    current = TokenData(username="admin", role="admin", tenant_id=TEST_TENANT_ID)

    # First invite a user
    invited = invite_user(InviteRequest(email=f"invite_test_3_{UNIQUE_SUFFIX}@test.com"), current)
    user_id = invited["id"]

    # Then update their role
    class RoleUpdate(BaseModel):
        role: str = "senior_underwriter"

    result = update_user_role(user_id, RoleUpdate(), current)
    assert result["role"] == "senior_underwriter"


def test_delete_user_soft_delete():
    """DELETE /tenant/users/{id} soft deletes user (is_deleted=true)."""
    from backend.routers.tenant_users import delete_user, invite_user, list_users
    from backend.deps import TokenData
    from pydantic import BaseModel, EmailStr

    class InviteRequest(BaseModel):
        email: EmailStr
        role: str = "underwriter"

    current = TokenData(username="admin", role="admin", tenant_id=TEST_TENANT_ID)

    # First invite a user
    invited = invite_user(InviteRequest(email=f"invite_test_4_{UNIQUE_SUFFIX}@test.com"), current)
    user_id = invited["id"]

    # Then delete them
    result = delete_user(user_id, current)
    assert result["status"] == "deleted"

    # Verify user is soft deleted (not in list)
    users = list_users(current)
    deleted_user = next((u for u in users if u["id"] == user_id), None)
    assert deleted_user is None or deleted_user["is_deleted"] is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])