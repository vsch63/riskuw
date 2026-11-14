"""
backend/tests/test_vault_client.py
──────────────────────────────────
Tests for Tier1 HashiCorp Vault secret resolution.

Verifies:
1. Reads from Vault KV v2 when enabled
2. Falls back to env when Vault secret not found (read-time fallback)
3. AppRole authentication path
4. resolve_secret() prioritizes Vault over env
"""
from __future__ import annotations

import os
import sys
from unittest import mock

import pytest

# ── Patch hvac BEFORE importing vault_client ─────────────────────────────────
# The vault_client module creates a singleton VaultClient at import time.
# We need to mock hvac.Client so it doesn't try to connect to a real Vault.

class _FakeAuth:
    def __init__(self):
        self.approle = mock.MagicMock()

    def approle_login(self, role_id, secret_id):
        return {"auth": {"client_token": "test-token"}}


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

# Set required env vars BEFORE import
os.environ.setdefault("VAULT_ADDR", "http://vault:8200")
os.environ.setdefault("VAULT_TOKEN", "dev-root-token")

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


# ── Tests ────────────────────────────────────────────────────────────────────

def test_reads_from_vault_when_enabled(monkeypatch):
    """resolve_secret reads from Vault when enabled."""
    fake = _make_fake_client({"riskuw/dev/secret1": {"value": "vault_secret"}})
    client = VaultClient.__new__(VaultClient)
    client.client = fake
    client.enabled = True
    client._kv_mount = "secret"
    client._path_prefix = "riskuw"
    monkeypatch.setattr(vault_client, "vault", client)

    val = resolve_secret("dev/secret1", "value", "MY_TEST_ENV", "default")
    assert val == "vault_secret"


def test_vault_secret_not_found_falls_to_env(monkeypatch):
    """Falls back to env when Vault path/key missing (read-time fallback)."""
    monkeypatch.setenv("MY_TEST_ENV", "env_fallback")
    fake = _make_fake_client({})  # empty → InvalidPath on read
    client = VaultClient.__new__(VaultClient)
    client.client = fake
    client.enabled = True
    client._kv_mount = "secret"
    client._path_prefix = "riskuw"
    monkeypatch.setattr(vault_client, "vault", client)

    val = resolve_secret("dev/missing", "value", "MY_TEST_ENV", "default")
    assert val == "env_fallback"


def test_vault_priority_over_env(monkeypatch):
    """Vault value wins over env var."""
    monkeypatch.setenv("MY_TEST_ENV", "env_low_priority")
    fake = _make_fake_client({"riskuw/dev/secret2": {"value": "vault_high_priority"}})
    client = VaultClient.__new__(VaultClient)
    client.client = fake
    client.enabled = True
    client._kv_mount = "secret"
    client._path_prefix = "riskuw"
    monkeypatch.setattr(vault_client, "vault", client)

    val = resolve_secret("dev/secret2", "value", "MY_TEST_ENV", "default")
    assert val == "vault_high_priority"


def test_approle_auth_enabled(monkeypatch):
    """VaultClient authenticates via AppRole when no token is set."""
    monkeypatch.setenv("VAULT_ADDR", "http://vault:8200")
    monkeypatch.setenv("VAULT_ROLE_ID", "role-123")
    monkeypatch.setenv("VAULT_SECRET_ID", "secret-456")
    monkeypatch.delenv("VAULT_TOKEN", raising=False)

    fake = _make_fake_client({"riskuw/dev/x": {"value": "y"}})
    fake.auth.approle.login.return_value = {"auth": {"client_token": "test-token"}}
    # Patch the fake hvac.Client to return our fake
    with mock.patch.object(sys.modules['hvac'], "Client", return_value=fake):
        client = VaultClient()
        assert client.enabled is True
        assert client.client.token == "test-token"
        fake.auth.approle.login.assert_called_once_with(role_id="role-123", secret_id="secret-456")


def test_get_vault_status(monkeypatch):
    """get_vault_status reflects client state."""
    fake = _make_fake_client({})
    client = VaultClient.__new__(VaultClient)
    client.client = fake
    client.enabled = True
    client._kv_mount = "secret"
    client._path_prefix = "riskuw"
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
    client = VaultClient.__new__(VaultClient)
    client.client = fake
    client.enabled = True
    client._kv_mount = "secret"
    client._path_prefix = "riskuw"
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