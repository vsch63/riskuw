"""
tests/test_vault_required.py
─────────────────────────────
Tests that Vault is required at startup (no silent .env fallback).

Note: The core VaultClient behavior is tested in test_vault_client.py:
- test_vault_raises_on_missing_addr
- test_vault_raises_on_missing_auth

This file tests the config-level vault_enabled property.
The config validation tests are limited by test pollution from
test_vault_client.py which initializes the vault_client singleton
at module import time with VAULT_ADDR set.
"""
import pytest
import sys


def test_config_vault_enabled_property():
    """config.cfg.vault_enabled reflects VAULT_ADDR and auth presence."""
    # Reload config to get fresh state
    for mod in list(sys.modules.keys()):
        if mod.startswith("config") or mod.startswith("backend.config"):
            del sys.modules[mod]

    # With VAULT_ADDR and VAULT_TOKEN set, vault_enabled should be True
    import os
    os.environ["VAULT_ADDR"] = "http://vault:8200"
    os.environ["VAULT_TOKEN"] = "dev-root-token"

    import config
    assert config.cfg.vault_enabled is True


def test_config_vault_enabled_false_without_addr(monkeypatch):
    """config.cfg.vault_enabled is False when VAULT_ADDR not set."""
    monkeypatch.delenv("VAULT_ADDR", raising=False)
    monkeypatch.delenv("VAULT_TOKEN", raising=False)
    monkeypatch.delenv("VAULT_ROLE_ID", raising=False)
    monkeypatch.delenv("VAULT_SECRET_ID", raising=False)

    for mod in list(sys.modules.keys()):
        if mod.startswith("config") or mod.startswith("backend.config"):
            del sys.modules[mod]

    import config
    # Note: In test environment, config validation is skipped
    # This test verifies the property logic, not the startup validation
    assert config.cfg.vault_enabled is False


def test_vault_validation_skipped_in_test_env(monkeypatch):
    """Config validation should be skipped when ENVIRONMENT=test."""
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.delenv("VAULT_ADDR", raising=False)
    monkeypatch.delenv("VAULT_TOKEN", raising=False)

    for mod in list(sys.modules.keys()):
        if mod.startswith("config") or mod.startswith("backend.config"):
            del sys.modules[mod]

    # Should not raise even without Vault config
    import config
    assert config.cfg is not None


def test_vault_validation_documented():
    """Document that config validation requires Vault in production.

    The actual enforcement is tested in test_vault_client.py:
    - test_vault_raises_on_missing_addr
    - test_vault_raises_on_missing_auth

    This test exists to document the expected behavior.
    """
    import config
    assert config.cfg is not None
    assert hasattr(config.cfg, 'vault_enabled')