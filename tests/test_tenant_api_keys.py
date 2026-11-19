"""Tests for tenant API keys endpoints."""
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

UNIQUE_SUFFIX = uuid.uuid4().hex[:8]


def test_create_api_key_returns_secret_once():
    """POST /tenant/api-keys creates key and returns plaintext secret once."""
    from backend.routers.tenant_api_keys import create_key, KeyCreate
    from backend.deps import TokenData

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")
    result = create_key(KeyCreate(name=f"Test Key {UNIQUE_SUFFIX}", scopes=["products:read", "evaluations:write"]), current)
    assert "api_key" in result  # plaintext secret returned ONCE
    assert result["api_key"].startswith("rk_live_")
    assert "key_hash" not in result  # never return hash
    assert result["name"] == f"Test Key {UNIQUE_SUFFIX}"
    assert result["scopes"] == ["products:read", "evaluations:write"]


def test_list_keys_excludes_secrets():
    """GET /tenant/api-keys returns masked keys only, no secrets."""
    from backend.routers.tenant_api_keys import list_keys, create_key, KeyCreate
    from backend.deps import TokenData

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")

    # Create a key first
    create_key(KeyCreate(name=f"Key 1 {UNIQUE_SUFFIX}", scopes=["products:read"]), current)
    create_key(KeyCreate(name=f"Key 2 {UNIQUE_SUFFIX}", scopes=["products:read"]), current)

    # List keys
    result = list_keys(current)
    assert isinstance(result, list)
    assert len(result) >= 2
    for k in result:
        assert "key_hash" not in k
        assert "api_key" not in k
        assert "masked" in k
        assert k["masked"].startswith("rk_live_")
        assert k["masked"].endswith("****")


def test_revoke_api_key():
    """DELETE /tenant/api-keys/{id} revokes the key."""
    from backend.routers.tenant_api_keys import revoke_key, create_key, list_keys, KeyCreate
    from backend.deps import TokenData

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")

    # Create a key
    created = create_key(KeyCreate(name=f"Revoke Test {UNIQUE_SUFFIX}", scopes=["products:read"]), current)
    key_id = created["id"]

    # Revoke it
    result = revoke_key(key_id, current)
    assert result["status"] == "revoked"

    # Verify it's revoked (not in active list)
    keys = list_keys(current)
    revoked_key = next((k for k in keys if k["id"] == key_id), None)
    assert revoked_key is None or revoked_key.get("revoked_at") is not None


def test_create_key_rejects_non_admin():
    """Non-admin users cannot create API keys."""
    from backend.routers.tenant_api_keys import create_key, KeyCreate
    from backend.deps import TokenData
    from fastapi import HTTPException

    current = TokenData(username="user", role="underwriter", tenant_id="00000000-0000-0000-0000-000000000001")
    with pytest.raises(HTTPException) as exc_info:
        create_key(KeyCreate(name=f"Test {UNIQUE_SUFFIX}", scopes=["products:read"]), current)
    assert exc_info.value.status_code == 403


def test_create_key_validates_scopes():
    """POST /tenant/api-keys validates scopes against allowed list."""
    from backend.routers.tenant_api_keys import create_key, KeyCreate
    from backend.deps import TokenData
    from pydantic import ValidationError

    current = TokenData(username="admin", role="admin", tenant_id="00000000-0000-0000-0000-000000000001")

    # Invalid scope should raise ValidationError
    with pytest.raises(ValidationError):
        KeyCreate(name=f"Test {UNIQUE_SUFFIX}", scopes=["invalid:scope"])

    # Valid scopes should work
    result = create_key(KeyCreate(name=f"Test {UNIQUE_SUFFIX}", scopes=["products:read", "cases:write"]), current)
    assert result["scopes"] == ["products:read", "cases:write"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])