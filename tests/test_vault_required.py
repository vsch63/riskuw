"""
tests/test_vault_required.py
─────────────────────────────
Tests that Vault is required at startup (no silent .env fallback).
"""
import pytest


def test_vault_client_raises_on_missing_addr(monkeypatch):
    """VaultClient must raise RuntimeError if VAULT_ADDR is not configured."""
    monkeypatch.delenv("VAULT_ADDR", raising=False)
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    monkeypatch.delenv("VAULT_ROLE_ID", raising=False)
    monkeypatch.delenv("VAULT_SECRET_ID", raising=False)
    with pytest.raises(RuntimeError, match="Vault not configured: VAULT_ADDR and auth required"):
        from vaultmgr.vault_client import VaultClient
        VaultClient()


def test_vault_client_raises_on_missing_auth(monkeypatch):
    """VaultClient must raise RuntimeError if VAULT_ADDR set but no auth."""
    monkeypatch.setenv("VAULT_ADDR", "http://vault:8200")
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    monkeypatch.delenv("VAULT_ROLE_ID", raising=False)
    monkeypatch.delenv("VAULT_SECRET_ID", raising=False)
    with pytest.raises(RuntimeError, match="Vault not configured: VAULT_ADDR and auth required"):
        from vaultmgr.vault_client import VaultClient
        VaultClient()


def test_vault_initializes_with_valid_config(monkeypatch):
    """Settings() should work when Vault is properly configured."""
    monkeypatch.setenv("VAULT_ADDR", "http://vault:8200")
    monkeypatch.setenv("VAULT_TOKEN", "dev-root-token")
    # Mock hvac client to avoid actual connection
    import hvac
    original_client = hvac.Client

    class MockClient:
        def __init__(self, url=None):
            self.url = url
            self.token = None

        def is_authenticated(self):
            return True

        @property
        def secrets(self):
            class MockSecrets:
                @property
                def kv(self):
                    class MockKV:
                        @property
                        def v2(self):
                            class MockV2:
                                def read_secret_version(self, path, mount_point):
                                    return {"data": {"data": {}}}
                            return MockV2()
                    return MockKV()
            return MockSecrets()

        @property
        def auth(self):
            class MockAuth:
                @property
                def approle(self):
                    class MockAppRole:
                        def login(self, role_id, secret_id):
                            return {"auth": {"client_token": "mock-token"}}
                    return MockAppRole()
            return MockAuth()

    hvac.Client = MockClient
    try:
        from vaultmgr.vault_client import VaultClient
        client = VaultClient()
        assert client.enabled is True
    finally:
        hvac.Client = original_client


def test_config_vault_enabled_property():
    """Settings.vault_enabled property reflects vault config."""
    from config import Settings
    # Without vault config
    s = Settings(_env_file=None)
    s.vault_addr = ""
    s.vault_token = ""
    assert s.vault_enabled is False

    # With vault config
    s2 = Settings(_env_file=None)
    s2.vault_addr = "http://vault:8200"
    s2.vault_token = "token"
    assert s2.vault_enabled is True