"""
backend/config.py
──────────────────
Single source of truth for all environment-driven configuration.
Imported as:  from config import cfg
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache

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
    db_pool_max: int = 10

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

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


cfg = get_settings()
