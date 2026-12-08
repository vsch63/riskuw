"""
backend/vaultmgr/approle_rotation.py
────────────────────────────────────
Background token rotation for Vault AppRole authentication.

This module provides a background thread that periodically refreshes
the Vault token before it expires.
"""
from __future__ import annotations

import logging
import threading

from vaultmgr.vault_client import get_vault

logger = logging.getLogger("uw_platform")


class AppRoleTokenRotator:
    """Background thread for automatic Vault AppRole token rotation."""

    def __init__(self, check_interval: int = 300) -> None:
        """
        Initialize the token rotator.

        Args:
            check_interval: Seconds between token expiry checks (default 5 minutes)
        """
        self.check_interval = check_interval
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._running = False

    def start(self) -> None:
        """Start the background rotation thread."""
        if self._running:
            logger.warning("Token rotator already running")
            return

        # Only start if using AppRole auth
        vault = get_vault()
        if not vault._role_id or not vault._secret_id:
            logger.info("Not starting token rotator - not using AppRole authentication")
            return

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="vault-token-rotator")
        self._thread.start()
        self._running = True
        logger.info("Vault AppRole token rotator started", extra={"interval_seconds": self.check_interval})

    def stop(self) -> None:
        """Stop the background rotation thread."""
        if not self._running:
            return

        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=10)
        self._running = False
        logger.info("Vault AppRole token rotator stopped")

    def _run(self) -> None:
        """Background loop to check and refresh token."""
        while not self._stop_event.is_set():
            try:
                # Check if token needs refresh - always attempt if using AppRole
                # Don't check vault.enabled here - it may be False from a previous failure
                # but we should still attempt re-authentication
                vault = get_vault()
                if vault._role_id and vault._secret_id:
                    vault._refresh_token_if_needed()
            except Exception as exc:
                logger.error("Error in token rotation loop", exc_info=exc)

            # Wait for next check or stop signal
            self._stop_event.wait(self.check_interval)


# Global rotator instance
_token_rotator: AppRoleTokenRotator | None = None


def start_token_rotation(check_interval: int = 300) -> None:
    """Start the global token rotator."""
    global _token_rotator
    if _token_rotator is None:
        _token_rotator = AppRoleTokenRotator(check_interval=check_interval)
    _token_rotator.start()


def stop_token_rotation() -> None:
    """Stop the global token rotator."""
    global _token_rotator
    if _token_rotator:
        _token_rotator.stop()
        _token_rotator = None