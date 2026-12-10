"""Runtime settings from environment variables (prefix SUBLETSHIELD_). No secrets in Phase 1."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "0.1.0-phase1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SUBLETSHIELD_", env_file=".env", extra="ignore")

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_body_bytes: int = Field(default=65_536, ge=1024, le=10_000_000)
    engine_timeout_s: float = Field(default=10.0, gt=0, le=60)
    demo_scenarios_enabled: bool = True
    rate_limit_per_minute: int = Field(default=20, ge=1, le=10_000)
    trust_forwarded_for: bool = False  # enable only behind a trusted proxy (e.g. Render)
    boston_data_enabled: bool = True  # live City of Boston records (no credentials needed)
    rent_benchmarks_enabled: bool = True  # committed HUD SAFMR snapshot

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip() and o.strip() != "*"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
