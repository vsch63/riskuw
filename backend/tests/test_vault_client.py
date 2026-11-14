"""
backend/tests/test_vault_client.py
──────────────────────────────────
Tests for Tier1 HashiCorp Vault secret resolution.

Verifies:
1. Falls back to env vars when Vault is not configured (disabled)
2. Reads from Vault KV v2 when enabled
3. Falls back to env when Vault secret not found
4. AppRole authentication path
5. resolve_secret() prioritizes Vault over env
"""
from __future__ import annotations

import os
from unittest import mock

import pytest

from vaultmgr import vault_client
from vaultmgr.vault_client import VaultClient, get_vault_status, resolve_secret


# ── Helpers ──────────────────────────────────────────────────────────────────

class _FakeKV:
    """Fake hvac KV v2 reader."""
    def __init__(self, data):
        self._data = data  # path -> {key: val}

    def read_secret_version(self, path, mount_point="secret"):
        if path not in self._data:
            raise vault_client.hvac.exceptions.InvalidPath("not found")
        return {"data": {"data": self._data[path]}}


class _FakeAuth:
    def __init__(self):
        self.approle = mock.MagicMock()

    def approle_login(self, role_id, secret_id):
        return {"auth": {"client_token": "test-token"}}


class _FakeClient:
    """Fake hvac.Client."""
    def __init__(self, kv_data=None):
        self.secrets = mock.MagicMock()
        self.secrets.kv.v2 = _FakeKV(kv_data or {})
        self.auth = _FakeAuth()
        self.token = None
        self._authed = True

    def is_authenticated(self):
        return self._authed


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_fallback_when_vault_disabled(monkeypatch):
    """resolve_secret falls back to env var when Vault is disabled."""
    monkeypatch.delenv("VAULT_ADDR", raising=False)
    monkeypatch.setenv("MY_TEST_ENV", "env_value")

    # Re-create VaultClient with no VAULT_ADDR → disabled
    client = VaultClient()
    assert client.enabled is False

    val = resolve_secret("dev/whatever", "value", "MY_TEST_ENV", "default")
    assert val == "env_value"


def test_reads_from_vault_when_enabled(monkeypatch):
    """resolve_secret reads from Vault when enabled."""
    monkeypatch.delenv("VAULT_ADDR", raising=False)
    monkeypatch.delenv("MY_TEST_ENV", raising=False)

    fake = _FakeClient({"riskuw/dev/secret1": {"value": "vault_secret"}})
    client = VaultClient.__new__(VaultClient)
    client.client = fake
    client.enabled = True
    client._kv_mount = "secret"
    client._path_prefix = "riskuw"
    monkeypatch.setattr(vault_client, "vault", client)

    val = resolve_secret("dev/secret1", "value", "MY_TEST_ENV", "default")
    assert val == "vault_secret"


def test_vault_secret_not_found_falls_to_env(monkeypatch):
    """Falls back to env when Vault path/key missing."""
    monkeypatch.setenv("MY_TEST_ENV", "env_fallback")
    fake = _FakeClient({})  # empty → InvalidPath on read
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
    fake = _FakeClient({"riskuw/dev/secret2": {"value": "vault_high_priority"}})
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

    fake = _FakeClient({"riskuw/dev/x": {"value": "y"}})
    # Make the approle login return a real token dict
    fake.auth.approle.login.return_value = {"auth": {"client_token": "test-token"}}
    # Patch hvac.Client to return our fake
    with mock.patch.object(vault_client.hvac, "Client", return_value=fake):
        client = VaultClient()
        assert client.enabled is True
        assert client.client.token == "test-token"
        fake.auth.approle.login.assert_called_once_with(role_id="role-123", secret_id="secret-456")


def test_get_vault_status(monkeypatch):
    """get_vault_status reflects client state."""
    fake = _FakeClient({})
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

    fake = _FakeClient()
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
