"""
backend/tests/test_vault_client.py
──────────────────────────────────
Tests for Tier1 HashiCorp Vault secret resolution with AppRole token rotation.

Verifies:
1. Reads from Vault KV v2 when enabled
2. Falls back to env when Vault secret not found (read-time fallback)
3. AppRole authentication path with token rotation
4. resolve_secret() prioritizes Vault over env
"""
from __future__ import annotations

import os
import sys
import threading
import time
from unittest import mock

import pytest

# ── Patch hvac BEFORE importing vault_client ─────────────────────────────────
# The vault_client module creates a singleton VaultClient at import time.
# We need to mock hvac.Client so it doesn't try to connect to a real Vault.

class _FakeAuth:
    def __init__(self):
        self.approle = mock.MagicMock()

    def approle_login(self, role_id, secret_id):
        return {
            "auth": {
                "client_token": "test-token",
                "lease_duration": 3600,  # 1 hour
            }
        }


class _FakeClient:
    """Fake hvac.Client."""
    def __init__(self, url=None, kv_data=None):
        self.url = url
        self.secrets = mock.MagicMock()
        self.auth = _FakeAuth()
        self.token = None
        self._authed = True

    def is_authenticated(self):
        return self._authed


# Create a fake hvac module
class _FakeHvac:
    Client = _FakeClient
    exceptions = type('exceptions', (), {
        'InvalidPath': type('InvalidPath', (Exception,), {}),
        'VaultError': type('VaultError', (Exception,), {}),
    })()

# Patch sys.modules before importing vault_client
sys.modules['hvac'] = _FakeHvac

# Set required env vars BEFORE import (in a fixture to avoid polluting other tests)
def _setup_vault_env():
    os.environ.setdefault("VAULT_ADDR", "http://vault:8200")
    os.environ.setdefault("VAULT_TOKEN", "dev-root-token")

_setup_vault_env()

# Now import vault_client (will use our fake hvac)
from vaultmgr import vault_client
from vaultmgr.vault_client import VaultClient, get_vault_status, resolve_secret


# Define _FakeKV AFTER importing vault_client so it uses the fake hvac.exceptions
class _FakeKV:
    """Fake hvac KV v2 reader."""
    def __init__(self, data):
        self._data = data  # path -> {key: val}

    def read_secret_version(self, path, mount_point="secret"):
        if path not in self._data:
            # Use the fake hvac exceptions from vault_client
            raise vault_client.hvac.exceptions.InvalidPath("not found")
        return {"data": {"data": self._data[path]}}


def _make_fake_client(kv_data=None):
    """Create a _FakeClient with _FakeKV."""
    fake = _FakeClient(kv_data=kv_data)
    fake.secrets.kv.v2 = _FakeKV(kv_data or {})
    return fake


def _make_mock_vault_client(kv_data=None, use_approle=False):
    """Create a properly initialized mock VaultClient instance."""
    fake = _make_fake_client(kv_data)
    client = VaultClient.__new__(VaultClient)
    client.client = fake
    client.enabled = True
    client._kv_mount = "secret"
    client._path_prefix = "riskuw"
    client._lock = threading.RLock()

    if use_approle:
        client._role_id = "test-role"
        client._secret_id = "test-secret"
        client._token_expiry = time.time() + 3600  # 1 hour from now
    else:
        client._role_id = None
        client._secret_id = None
        client._token_expiry = 0

    return client


# ── Tests ────────────────────────────────────────────────────────────────────

def test_reads_from_vault_when_enabled(monkeypatch):
    """resolve_secret reads from Vault when enabled."""
    client = _make_mock_vault_client({"riskuw/dev/secret1": {"value": "vault_secret"}})
    monkeypatch.setattr(vault_client, "vault", client)

    val = resolve_secret("dev/secret1", "value", "MY_TEST_ENV", "default")
    assert val == "vault_secret"


def test_vault_secret_not_found_falls_to_env(monkeypatch):
    """Falls back to env when Vault path/key missing (read-time fallback)."""
    monkeypatch.setenv("MY_TEST_ENV", "env_fallback")
    client = _make_mock_vault_client({})  # empty → InvalidPath on read
    monkeypatch.setattr(vault_client, "vault", client)

    val = resolve_secret("dev/missing", "value", "MY_TEST_ENV", "default")
    assert val == "env_fallback"


def test_vault_priority_over_env(monkeypatch):
    """Vault value wins over env var."""
    monkeypatch.setenv("MY_TEST_ENV", "env_low_priority")
    client = _make_mock_vault_client({"riskuw/dev/secret2": {"value": "vault_high_priority"}})
    monkeypatch.setattr(vault_client, "vault", client)

    val = resolve_secret("dev/secret2", "value", "MY_TEST_ENV", "default")
    assert val == "vault_high_priority"


def test_approle_auth_enabled(monkeypatch):
    """VaultClient authenticates via AppRole when no token is set."""
    # Create a fresh mock that returns the expected structure
    # Need to match the interface: client.auth.approle.login()
    class MockAppRole:
        def login(self, role_id, secret_id):
            return {
                "auth": {
                    "client_token": "test-token",
                    "lease_duration": 3600,
                }
            }

    class MockAuth:
        def __init__(self):
            self.approle = MockAppRole()

    class MockClient:
        def __init__(self, url=None):
            self.url = url
            self.token = None
            self._authed = True
            self.secrets = mock.MagicMock()
            self.secrets.kv.v2.read_secret_version = mock.MagicMock(
                return_value={"data": {"data": {}}}
            )
            self.auth = MockAuth()

        def is_authenticated(self):
            return self._authed

    # Patch sys.modules before importing vault_client_module
    import vaultmgr.vault_client as vault_client_module
    original_client = vault_client_module.hvac.Client
    vault_client_module.hvac.Client = MockClient

    # Set env vars for this test
    monkeypatch.setenv("VAULT_ADDR", "http://vault:8200")
    monkeypatch.setenv("VAULT_ROLE_ID", "role-123")
    monkeypatch.setenv("VAULT_SECRET_ID", "secret-456")
    monkeypatch.delenv("VAULT_TOKEN", raising=False)

    # Re-import to get fresh module state
    import importlib
    importlib.reload(vault_client_module)

    try:
        client = vault_client_module.VaultClient()
        assert client.enabled is True
        assert client.client.token == "test-token"
        assert client._role_id == "role-123"
        assert client._secret_id == "secret-456"
    finally:
        vault_client_module.hvac.Client = original_client
        importlib.reload(vault_client_module)


def test_get_vault_status(monkeypatch):
    """get_vault_status reflects client state."""
    client = _make_mock_vault_client({})
    monkeypatch.setattr(vault_client, "vault", client)

    status = get_vault_status()
    assert status["enabled"] is True
    assert status["mount"] == "secret"
    assert status["prefix"] == "riskuw"
    assert status["authenticated"] is True


def test_full_path_construction(monkeypatch):
    """Vault path includes prefix from config."""
    captured = {}

    class _CaptureKV(_FakeKV):
        def read_secret_version(self, path, mount_point="secret"):
            captured["path"] = path
            captured["mount"] = mount_point
            return {"data": {"data": {"value": "x"}}}

    fake = _make_fake_client()
    fake.secrets.kv.v2 = _CaptureKV({"riskuw/prod/db_password": {"value": "x"}})
    client = _make_mock_vault_client()
    client.client = fake
    monkeypatch.setattr(vault_client, "vault", client)

    resolve_secret("prod/db_password", "value", "DB_PASSWORD", "")
    assert captured["path"] == "riskuw/prod/db_password"
    assert captured["mount"] == "secret"


def test_vault_raises_on_missing_addr(monkeypatch):
    """VaultClient raises RuntimeError when VAULT_ADDR is not set."""
    monkeypatch.delenv("VAULT_ADDR", raising=False)
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    monkeypatch.delenv("VAULT_ROLE_ID", raising=False)
    monkeypatch.delenv("VAULT_SECRET_ID", raising=False)

    with pytest.raises(RuntimeError, match="Vault not configured: VAULT_ADDR and auth required"):
        VaultClient()


def test_vault_raises_on_missing_auth(monkeypatch):
    """VaultClient raises RuntimeError when VAULT_ADDR set but no auth."""
    monkeypatch.setenv("VAULT_ADDR", "http://vault:8200")
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    monkeypatch.delenv("VAULT_ROLE_ID", raising=False)
    monkeypatch.delenv("VAULT_SECRET_ID", raising=False)

    with pytest.raises(RuntimeError, match="Vault not configured: VAULT_ADDR and auth required"):
        VaultClient()