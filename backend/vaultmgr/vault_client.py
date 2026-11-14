"""
backend/vaultmgr/vault_client.py
───────────────────────────────
Optional HashiCorp Vault client for secret resolution.

If Vault is configured (VAULT_ADDR + auth), secrets are read from KV v2.
Otherwise, falls back to environment variables / .env values.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

import hvac

logger = logging.getLogger("uw_platform")


class VaultClient:
    """Thin wrapper around hvac.Client with KV v2 read support."""

    def __init__(self) -> None:
        self.client: Optional[hvac.Client] = None
        self.enabled: bool = False
        self._kv_mount: str = "secret"
        self._path_prefix: str = "riskuw"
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

        if not vault_addr:
            logger.debug("Vault not configured (VAULT_ADDR missing) — running in fallback mode")
            return

        self.client = hvac.Client(url=vault_addr)

        # Authenticate
        if vault_token:
            self.client.token = vault_token
            logger.debug("Using Vault token authentication")
        elif role_id and secret_id:
            try:
                resp = self.client.auth.approle.login(role_id=role_id, secret_id=secret_id)
                self.client.token = resp["auth"]["client_token"]
                logger.debug("Using Vault AppRole authentication")
            except hvac.exceptions.VaultError as exc:
                logger.warning("Vault AppRole auth failed", exc_info=exc)
                return
        else:
            logger.warning("Vault configured but no auth method (token or AppRole) — running in fallback mode")
            return

        # Verify authentication (catch connection errors gracefully)
        try:
            if self.client.is_authenticated():
                self.enabled = True
                logger.info("Vault client initialized", extra={"mount": kv_mount, "prefix": path_prefix})
            else:
                logger.warning("Vault client created but not authenticated — running in fallback mode")
        except Exception as exc:
            logger.warning("Vault authentication check failed — running in fallback mode", exc_info=exc)
            self.enabled = False

    def read_secret(self, path: str, key: str) -> Optional[str]:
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
            logger.warning("Vault read error — falling back to env", exc_info=exc, extra={"path": full_path})
            return None
        except requests.exceptions.ConnectionError as exc:
            logger.warning("Vault connection failed — falling back to env", exc_info=exc, extra={"path": full_path})
            return None
        except Exception as exc:
            logger.warning("Unexpected Vault error — falling back to env", exc_info=exc, extra={"path": full_path})
            return None


# Module-level singleton
vault = VaultClient()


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
    }