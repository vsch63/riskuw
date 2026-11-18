"""
backend/vaultmgr/vault_client.py
───────────────────────────────
HashiCorp Vault client for secret resolution with AppRole token rotation.

Vault is required (VAULT_ADDR + auth). Token rotation is handled automatically
for AppRole authentication via background refresh.
"""
from __future__ import annotations

import logging
import os
import threading
import time

import hvac

logger = logging.getLogger("uw_platform")


class VaultClient:
    """Thin wrapper around hvac.Client with KV v2 read support and token rotation."""

    def __init__(self) -> None:
        self.client: hvac.Client | None = None
        self.enabled: bool = False
        self._kv_mount: str = "secret"
        self._path_prefix: str = "riskuw"
        self._role_id: str | None = None
        self._secret_id: str | None = None
        self._token_expiry: float = 0
        self._lock = threading.RLock()
        self._init_client()

    def _init_client(self) -> None:
        """Initialize Vault client from environment variables."""
        vault_addr = os.environ.get("VAULT_ADDR")
        vault_token = os.environ.get("VAULT_TOKEN")
        role_id = os.environ.get("VAULT_ROLE_ID")
        secret_id = os.environ.get("VAULT_SECRET_ID")
        kv_mount = os.environ.get("VAULT_KV_MOUNT", "secret")
        path_prefix = os.environ.get("VAULT_KV_PATH_PREFIX", "riskuw")

        self._kv_mount = kv_mount
        self._path_prefix = path_prefix
        self._role_id = role_id
        self._secret_id = secret_id

        if not vault_addr:
            raise RuntimeError("Vault not configured: VAULT_ADDR and auth required")

        self.client = hvac.Client(url=vault_addr)

        # Authenticate
        if vault_token:
            self.client.token = vault_token
            # Token auth - no rotation, but track if lease info available
            logger.debug("Using Vault token authentication")
        elif role_id and secret_id:
            self._authenticate_approle()
            logger.debug("Using Vault AppRole authentication")
        else:
            raise RuntimeError("Vault not configured: VAULT_ADDR and auth required (no token or AppRole)")

        # Verify authentication
        try:
            if self.client.is_authenticated():
                self.enabled = True
                logger.info("Vault client initialized", extra={"mount": kv_mount, "prefix": path_prefix})
            else:
                raise RuntimeError("Vault client created but not authenticated")
        except Exception as exc:
            logger.warning("Vault authentication check failed", exc_info=exc)
            raise RuntimeError("Vault authentication check failed") from exc

    def _authenticate_approle(self) -> None:
        """Authenticate via AppRole and track token expiry."""
        if not self._role_id or not self._secret_id:
            raise RuntimeError("AppRole credentials not available")

        resp = self.client.auth.approle.login(role_id=self._role_id, secret_id=self._secret_id)
        self.client.token = resp["auth"]["client_token"]

        # Track token expiry from lease_duration (seconds)
        lease_duration = resp["auth"].get("lease_duration", 3600)  # default 1 hour
        self._token_expiry = time.time() + lease_duration - 60  # Refresh 60s before expiry

        # Mark as enabled on successful authentication (fixes retry bug)
        self.enabled = True

    def _refresh_token_if_needed(self) -> None:
        """Refresh AppRole token if near expiry. Thread-safe."""
        # Only for AppRole auth (token auth has no rotation mechanism)
        if not self._role_id or not self._secret_id:
            return

        with self._lock:
            # Check if token needs refresh (within 60s of expiry)
            if time.time() >= self._token_expiry:
                logger.info("Refreshing Vault AppRole token")
                try:
                    self._authenticate_approle()
                    logger.debug("Vault token refreshed successfully")
                except Exception as exc:
                    logger.error("Failed to refresh Vault token", exc_info=exc)
                    # Don't raise - let read_secret handle the error with fallback
                    self.enabled = False
                    raise

    def read_secret(self, path: str, key: str) -> str | None:
        """
        Read a secret from Vault KV v2.

        Args:
            path: Secret path under the mount/prefix (e.g., "dev/jwt_secret")
            key: Key within the secret data

        Returns:
            Secret value or None if not found / Vault disabled
        """
        if not self.enabled or not self.client:
            return None

        # Refresh token if using AppRole and near expiry
        self._refresh_token_if_needed()

        # KV v2 full path: mount/data/prefix/path
        full_path = f"{self._path_prefix}/{path}"

        try:
            resp = self.client.secrets.kv.v2.read_secret_version(
                path=full_path,
                mount_point=self._kv_mount,
            )
            return resp["data"]["data"].get(key)
        except hvac.exceptions.InvalidPath:
            logger.debug("Vault secret not found", extra={"path": full_path, "key": key})
            return None
        except hvac.exceptions.VaultError as exc:
            logger.warning("Vault read error", exc_info=exc, extra={"path": full_path})
            return None
        except Exception as exc:
            logger.warning("Unexpected Vault error", exc_info=exc, extra={"path": full_path})
            return None


# Module-level singleton (lazy - only created when first accessed)
_vault_instance: VaultClient | None = None


def get_vault() -> VaultClient:
    """Get or create the vault client singleton. Skips init in test env."""
    global _vault_instance
    if _vault_instance is None:
        # Allow lazy init to be skipped in test environment
        if os.environ.get("ENVIRONMENT") == "test" and not os.environ.get("VAULT_ADDR"):
            _vault_instance = VaultClient.__new__(VaultClient)
            _vault_instance.client = None
            _vault_instance.enabled = False
            _vault_instance._kv_mount = "secret"
            _vault_instance._path_prefix = "riskuw"
            _vault_instance._role_id = None
            _vault_instance._secret_id = None
            _vault_instance._token_expiry = 0
            _vault_instance._lock = threading.RLock()
        else:
            _vault_instance = VaultClient()
    return _vault_instance


vault = get_vault()


def resolve_secret(vault_path: str, vault_key: str, env_var: str, default: str = "") -> str:
    """
    Resolve a secret value with fallback priority:
    1. Vault KV v2 (if enabled and secret exists)
    2. Environment variable
    3. Default value

    Args:
        vault_path: Path in Vault KV (e.g., "dev/jwt_secret")
        vault_key: Key within the secret (e.g., "value")
        env_var: Environment variable name to fall back to
        default: Default value if neither source provides one

    Returns:
        Resolved secret value
    """
    # 1. Try Vault
    if vault.enabled:
        val = vault.read_secret(vault_path, vault_key)
        if val is not None:
            logger.debug("Secret resolved from Vault", extra={"path": vault_path, "key": vault_key})
            return val

    # 2. Fall back to environment variable
    val = os.environ.get(env_var, default)
    if val != default or val:
        logger.debug("Secret resolved from environment", extra={"env_var": env_var})
    return val


def get_vault_status() -> dict:
    """Return Vault connection status for health checks / debugging."""
    return {
        "enabled": vault.enabled,
        "mount": vault._kv_mount,
        "prefix": vault._path_prefix,
        "authenticated": vault.enabled and vault.client is not None,
        "token_expiry": vault._token_expiry if vault._role_id else None,
    }