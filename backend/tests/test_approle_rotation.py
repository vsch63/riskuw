"""
tests/test_approle_rotation.py
──────────────────────────────
Tests for AppRole token rotation functionality.
"""
import os
import sys
import threading
import time
from unittest import mock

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


# Set required env vars BEFORE import
os.environ.setdefault("VAULT_ADDR", "http://vault:8200")
os.environ.setdefault("VAULT_TOKEN", "dev-root-token")

# Now import vault_client (will use our fake hvac)
from vaultmgr.approle_rotation import (
    AppRoleTokenRotator,
    start_token_rotation,
    stop_token_rotation,
)
from vaultmgr.vault_client import VaultClient


def _make_mock_vault_client(use_approle=False):
    """Create a properly initialized mock VaultClient instance."""
    fake = _FakeClient()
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


class TestVaultClientTokenRotation:
    """Tests for VaultClient token rotation methods."""

    def test_token_expiry_tracking(self):
        """Test that token expiry is tracked from lease_duration."""
        # Use the mock client pattern from test_vault_client.py
        client = _make_mock_vault_client(use_approle=True)
        # Override the approle login to return 7200 lease_duration
        client.client.auth.approle.login.return_value = {
            "auth": {
                "client_token": "mock-token-with-lease",
                "lease_duration": 7200,  # 2 hours
            }
        }
        # Re-initialize the client with this mock
        client._role_id = "test-role"
        client._secret_id = "test-secret"
        client._token_expiry = 0
        # Simulate the _authenticate_approle call
        client.client.token = None
        client._authenticate_approle()

        assert client.enabled is True
        assert client._token_expiry > 0
        # Token should expire ~7200 seconds from now minus 60s buffer
        expected_expiry = time.time() + 7200 - 60
        assert abs(client._token_expiry - expected_expiry) < 5  # Within 5 seconds

    def test_refresh_token_if_needed_not_approle(self):
        """Test that _refresh_token_if_needed does nothing for token auth."""
        client = _make_mock_vault_client(use_approle=False)

        # Should not raise
        client._refresh_token_if_needed()
        assert client.enabled is True

    def test_refresh_token_if_needed_approle_not_expired(self):
        """Test that _refresh_token_if_needed does nothing when token not expired."""
        client = _make_mock_vault_client(use_approle=True)

        # Should not raise
        client._refresh_token_if_needed()
        assert client.enabled is True

    def test_refresh_token_if_needed_approle_expired(self):
        """Test that _refresh_token_if_needed refreshes when token expired."""
        client = _make_mock_vault_client(use_approle=True)
        client._token_expiry = time.time() - 100  # Expired 100 seconds ago
        client.client.auth.approle.login.return_value = {
            "auth": {
                "client_token": "new-token",
                "lease_duration": 3600,
            }
        }

        # Should refresh the token
        client._refresh_token_if_needed()
        assert client.client.token == "new-token"
        client.client.auth.approle.login.assert_called_once_with(role_id="test-role", secret_id="test-secret")
        assert client._token_expiry > time.time()


class TestAppRoleTokenRotator:
    """Tests for AppRoleTokenRotator background thread."""

    def test_rotator_start_stop(self):
        """Test that rotator can be started and stopped."""
        # Mock vault to use AppRole
        import vaultmgr.vault_client as vault_client_module
        original_vault = vault_client_module.vault

        mock_vault = mock.MagicMock()
        mock_vault._role_id = "test-role"
        mock_vault._secret_id = "test-secret"
        mock_vault.enabled = True

        vault_client_module.vault = mock_vault

        try:
            rotator = AppRoleTokenRotator(check_interval=1)
            rotator.start()
            assert rotator._running is True

            # Give it a moment to run
            time.sleep(0.1)

            rotator.stop()
            assert rotator._running is False
        finally:
            vault_client_module.vault = original_vault

    def test_rotator_no_approle(self):
        """Test that rotator doesn't start if not using AppRole."""
        import vaultmgr.approle_rotation as rotation_module
        import vaultmgr.vault_client as vault_client_module
        original_vault = vault_client_module.vault
        original_rotation_vault = rotation_module.vault

        # Create a simple object instead of MagicMock to avoid truthy issues
        class MockVault:
            _role_id = None
            _secret_id = None
            enabled = True

        mock_vault = MockVault()

        # Need to patch the module-level vault reference in approle_rotation
        # before creating the rotator, since the class uses the imported `vault`
        with mock.patch.object(rotation_module, 'vault', mock_vault), \
             mock.patch.object(vault_client_module, 'vault', mock_vault):
            rotator = AppRoleTokenRotator(check_interval=1)
            rotator.start()
            # Should not actually start since no AppRole
            assert rotator._running is False
            rotator.stop()

        # Restore
        vault_client_module.vault = original_vault
        rotation_module.vault = original_rotation_vault

    def test_global_start_stop(self):
        """Test global start/stop functions."""
        import vaultmgr.approle_rotation as rotation_module
        import vaultmgr.vault_client as vault_client_module

        original_vault = vault_client_module.vault

        mock_vault = mock.MagicMock()
        mock_vault._role_id = "test-role"
        mock_vault._secret_id = "test-secret"
        mock_vault.enabled = True

        vault_client_module.vault = mock_vault
        rotation_module._token_rotator = None

        try:
            start_token_rotation(check_interval=1)
            assert rotation_module._token_rotator is not None
            assert rotation_module._token_rotator._running is True

            stop_token_rotation()
            assert rotation_module._token_rotator is None
        finally:
            vault_client_module.vault = original_vault
            rotation_module._token_rotator = None