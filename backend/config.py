"""
backend/config.py
──────────────────
Single source of truth for all environment-driven configuration.
Imported as:  from backend.config import cfg
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Database ──────────────────────────────────────────────────
    database_url: str = "postgresql://uw_user:password@localhost:5432/riskuw"
    db_pool_min: int = 2
    # Reduced to 15 to accommodate 4 backend services (fastapi x2 workers, worker,
    # outbox_publisher, vault-rotation) within PostgreSQL's default max_connections=100
    # 4 services * 15 = 60, leaving headroom for superuser/admin connections
    db_pool_max: int = 15
    # Test environment override - higher pool to handle parallel test connections
    db_pool_max_test: int = 20

    # ── JWT ───────────────────────────────────────────────────────
    # No default: deps.py refuses to boot with an empty/placeholder
    # JWT_SECRET, so a mis-configured deploy fails loudly.
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # ── App ───────────────────────────────────────────────────────
    environment: str = "development"
    platform_name: str = "RiskUW"
    api_base: str = "http://localhost:8000"
    # Sandbox keys require a separately configured sandbox service/database.
    api_key_environment: Literal["live", "sandbox"] = "live"
    log_level: str = "INFO"
    log_format: str = "json"  # "json" | "console"

    # ── Observability ──────────────────────────────────────────────
    # Sentry
    sentry_dsn: str = ""
    sentry_environment: str = ""
    sentry_traces_sample_rate: float = 0.1
    sentry_profiles_sample_rate: float = 0.1

    # OpenTelemetry
    otel_service_name: str = "riskuw-api"
    otel_exporter_otlp_endpoint: str = ""
    otel_sampling_rate: float = 1.0

    # Prometheus /metrics endpoint (on by default; disable in air-gapped deploys)
    prometheus_enabled: bool = True

    # ── Tenant ───────────────────────────────────────────────────
    default_tenant_id: str = ""

    # ── SMTP ─────────────────────────────────────────────────────
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_tls: bool = True
    smtp_from: str = "noreply@riskuw.online"

    # ── Security / MFA ─────────────────────────────────────────────
    # When false (dev default) MFA is strictly per-user optional.
    # Flip to true for a client to make MFA mandatory for privileged roles
    # (admin/super_admin/underwriter/senior_underwriter/agent) at login.
    mfa_enforced: bool = False

    # ── Rate Limiting (Tier1) ────────────────────────────────────────
    # Per-subject sliding window (per user or per IP)
    rate_per_minute: int = 120
    rate_window_seconds: int = 60
    # Per-tenant daily quota (0 = unlimited)
    rate_tenant_daily_quota: int = 0
    # Disable rate limiting in test environment
    rate_limit_enabled: bool = True

    # ── Redis (shared rate limiting / caching) ──────────────────────
    redis_url: str = ""

    # ── Vault / Secrets Management (Tier1) ───────────────────────────
    # If VAULT_ADDR is set (plus a token or AppRole), secrets are pulled
    # from Vault KV v2. Otherwise, the values below are used as-is (env/.env).
    vault_addr: str = ""
    vault_token: str = ""
    vault_role_id: str = ""
    vault_secret_id: str = ""
    vault_kv_mount: str = "secret"      # KV v2 mount point
    vault_kv_path_prefix: str = "riskuw" # path prefix under mount (e.g. secret/data/riskuw/...)

    # ── AI / ML ──────────────────────────────────────────────────────
    anthropic_api_key: str = ""         # resolved from Vault if configured
    medical_document_model: str = "claude-sonnet-4-20250514"
    medical_document_storage_dir: str = "var/medical_documents"
    medical_document_encryption_key: str = ""
    medical_document_max_bytes: int = 10 * 1024 * 1024

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def vault_enabled(self) -> bool:
        """Check if Vault is configured via environment variables."""
        return bool(self.vault_addr and (self.vault_token or (self.vault_role_id and self.vault_secret_id)))

    def log_startup_summary(self) -> None:
        logger = logging.getLogger("uw_platform")
        logger.info(
            "RiskUW starting",
            extra={
                "env":       self.environment,
                "db_pool":   f"{self.db_pool_min}–{self.db_pool_max}",
                "log_level": self.log_level,
            },
        )

    def validate_production_config(self) -> None:
        """Fail fast if critical secrets are still placeholder values in production."""
        if not self.is_production:
            return

        _PLACEHOLDERS = {
            "", "CHANGE_ME", "CHANGE_ME_USE_SECRETS_TOKEN_HEX_32",
            "CHANGE_THIS_STRONG_PASSWORD", "CHANGE_THIS_64_CHAR_HEX_VALUE",
            "dev_only_change_me_9f2c1e7b4a8d", "dev-root-token",
        }

        errors = []

        if not self.jwt_secret or self.jwt_secret in _PLACEHOLDERS:
            errors.append(
                "JWT_SECRET is not set or still has a placeholder value. "
                "Generate one: python3 -c \"import secrets; print(secrets.token_hex(32))\""
            )

        # Allow empty vault_token if using AppRole (vault_role_id + vault_secret_id)
        using_approle = bool(self.vault_role_id and self.vault_secret_id)
        if not using_approle and self.vault_token in ("dev-root-token", ""):
            errors.append(
                "VAULT_TOKEN is set to the dev default or empty. "
                "Configure a production Vault token or AppRole credentials (vault_role_id + vault_secret_id)."
            )

        if errors:
            raise RuntimeError(
                "Production configuration errors:\n  - " + "\n  - ".join(errors)
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    # Isolated tests must not load the project's private development .env.
    if os.environ.get("ENVIRONMENT") == "test":
        return Settings(_env_file=None)
    return Settings()


cfg = get_settings()


# Validate Vault is available (optional - called explicitly during startup if desired)
def validate_vault() -> dict:
    """
    Check Vault connectivity and return status.
    Does not raise - returns status dict for health checks.
    """
    if cfg.environment == "test":
        return {"enabled": False, "error": "test environment"}
    # Lazy import to avoid import cycle
    from backend.vaultmgr.vault_client import get_vault_status

    return get_vault_status()


# ── Secret resolution (Tier1 Vault integration) ─────────────────────────────────
# After config loads from env/.env, overlay Vault-sourced secrets when configured.
def _resolve_secrets() -> None:
    """Overlay Vault secrets onto cfg (Vault is guaranteed enabled at this point)."""
    if cfg.environment == "test":
        return
    # Lazy import to avoid import cycle (vault_client imports nothing from config at module level)
    from backend.vaultmgr.vault_client import resolve_secret

    env = cfg.environment or "development"

    # JWT secret
    jwt = resolve_secret(f"{env}/jwt_secret", "value", "JWT_SECRET", cfg.jwt_secret)
    if jwt:
        object.__setattr__(cfg, "jwt_secret", jwt)

    # SMTP password
    smtp_pw = resolve_secret(f"{env}/smtp_password", "value", "SMTP_PASSWORD", cfg.smtp_password)
    if smtp_pw:
        object.__setattr__(cfg, "smtp_password", smtp_pw)

    # DB password → rebuild DATABASE_URL
    db_pw = resolve_secret(f"{env}/db_password", "value", "DB_PASSWORD", "")
    if db_pw:
        # Replace password in the existing DSN (postgresql://user:pass@host/db)
        import re
        dsn = cfg.database_url
        new_dsn = re.sub(r"(://[^:]+:)[^@]+(@)", rf"\1{db_pw}\2", dsn)
        object.__setattr__(cfg, "database_url", new_dsn)

    # Anthropic API key
    ak = resolve_secret(f"{env}/anthropic_api_key", "value", "ANTHROPIC_API_KEY", cfg.anthropic_api_key)
    if ak:
        object.__setattr__(cfg, "anthropic_api_key", ak)

    medical_key = resolve_secret(
        f"{env}/medical_document_encryption_key",
        "value",
        "MEDICAL_DOCUMENT_ENCRYPTION_KEY",
        cfg.medical_document_encryption_key,
    )
    if medical_key:
        object.__setattr__(cfg, "medical_document_encryption_key", medical_key)


_resolve_secrets()
