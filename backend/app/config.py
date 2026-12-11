"""Runtime settings from environment variables (prefix SUBLETSHIELD_). No secrets in Phase 1."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "0.2.1-phase2.1"


class Settings(BaseSettings):
    # SUBLETSHIELD_IGNORE_DOTENV=1 (set by the test suite) keeps backend/.env — real hosted credentials — out of tests.
    model_config = SettingsConfigDict(
        env_prefix="SUBLETSHIELD_",
        env_file=None if os.environ.get("SUBLETSHIELD_IGNORE_DOTENV") == "1" else ".env",
        extra="ignore",
    )

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_body_bytes: int = Field(default=65_536, ge=1024, le=10_000_000)
    engine_timeout_s: float = Field(default=10.0, gt=0, le=60)
    demo_scenarios_enabled: bool = True
    rate_limit_per_minute: int = Field(default=20, ge=1, le=10_000)
    trust_forwarded_for: bool = False  # enable only behind a trusted proxy (e.g. Render)
    # Release fix R-4: on Render the rightmost X-Forwarded-For entry is a Cloudflare edge IP that varies per connection
    # (measured: 59/60 parallel requests passed a 20/min limit), so per-client limits did not hold. When set (Render:
    # "cf-connecting-ip", written by Cloudflare's edge), this header is the client key; otherwise the XFF logic applies.
    trusted_client_ip_header: str | None = Field(default=None, pattern=r"^[a-z0-9-]{1,64}$")
    # Production sprint P-4: access-controlled AI beta. When set (SHA-256 hex digests, comma-separated), every
    # AI-consented request must carry an X-Beta-Access code whose digest matches. Only digests are configured on the
    # server; codes are given to authorised testers. Unset = no beta gate (Turnstile, quotas and limits still apply).
    ai_beta_code_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}(,[0-9a-f]{64})*$")
    # P-4 deployment guard: set ONLY on the public host (Render). With AI enabled there, the server refuses to start
    # unless bot protection is configured AND access is either beta-gated or explicitly opened (ai_public_access).
    public_deployment: bool = False
    ai_public_access: bool = False
    boston_data_enabled: bool = True  # live City of Boston records (no credentials needed)
    rent_benchmarks_enabled: bool = True  # committed HUD SAFMR snapshot
    # --- AI (Cloudflare Workers AI). Disabled unless explicitly enabled AND credentials are present. ---
    ai_enabled: bool = False  # emergency switch: false -> all AI steps NOT_CONFIGURED
    cloudflare_account_id: str | None = None
    cloudflare_api_token: SecretStr | None = None
    database_url: SecretStr | None = None  # RUNTIME connection (least-privilege subletshield_app role)
    admin_database_url: SecretStr | None = None  # migrations / ingestion only; never used for public requests
    quota_strict: bool = True  # refuse model calls if the quota database is unavailable
    ai_daily_neuron_limit: float = Field(default=8000, ge=0, le=10_000)  # margin under the 10,000/day free tier
    # Rolling 24 h guard (provider limitation, docs/QUOTA_INVESTIGATION.md); 0 disables. Below Workers AI's 10,000.
    ai_rolling_24h_neuron_limit: float = Field(default=9000, ge=0, le=10_000)
    ai_per_analysis_neuron_limit: float = Field(default=1500, ge=0)
    ai_max_concurrency: int = Field(default=2, ge=1, le=10)
    max_images_per_analysis: int = Field(default=4, ge=1, le=6)
    # Review M5: per-client daily allowance of AI-consented requests (analyses + extractions + assistant), so one
    # client cannot drain the shared daily neuron cap. Over the allowance the request still runs, without AI.
    ai_requests_per_client_per_day: int = Field(default=40, ge=1, le=10_000)
    # Optional Cloudflare Turnstile secret: when set, AI-consented requests need a valid X-Turnstile-Token header.
    turnstile_secret_key: SecretStr | None = None
    # Release review §7: concurrency slots acquired before request bodies are buffered (memory protection on 512 MB).
    max_concurrent_uploads: int = Field(default=2, ge=1, le=8)
    max_concurrent_ai_requests: int = Field(default=6, ge=1, le=32)
    upload_timeout_s: float = Field(default=75.0, ge=5, le=300)
    # Report explanations. "template" (deterministic) is AUTHORITATIVE and the default. "constrained_selection" lets
    # the model only choose/order pre-validated deterministic sentences. "experimental_freeform" is development-only.
    explanation_mode: Literal["template", "constrained_selection", "experimental_freeform"] = "template"
    # Guidance retrieval: auto = Postgres hybrid (FTS + pgvector when embeddings available) if DATABASE_URL is set,
    # otherwise local BM25 over the committed/ingested corpus.
    retrieval_mode: Literal["auto", "local", "postgres"] = "auto"
    environment: Literal["development", "production"] = "production"
    ai_stage_timeout_s: float = Field(default=30.0, gt=0, le=120)  # per AI-dependent graph node
    retrieval_timeout_s: float = Field(default=10.0, gt=0, le=60)  # guidance retrieval (incl. query embeddings)
    analysis_deadline_s: float = Field(default=90.0, gt=0, le=300)  # whole request (no partial reports)

    @model_validator(mode="after")
    def _require_db_tls(self) -> Settings:
        """Release check: Supabase's pooler also accepts plaintext, so any non-local postgres URL without an explicit
        sslmode gets sslmode=require (TLS cannot be silently downgraded). Local sockets / localhost are left alone."""
        from urllib.parse import urlsplit

        for name in ("database_url", "admin_database_url"):
            secret = getattr(self, name)
            if secret is None:
                continue
            url = secret.get_secret_value()
            parts = urlsplit(url)
            local = parts.hostname in (None, "", "localhost", "127.0.0.1")
            if parts.scheme in ("postgres", "postgresql") and not local and "sslmode=" not in parts.query:
                object.__setattr__(self, name, SecretStr(url + ("&" if parts.query else "?") + "sslmode=require"))
        return self

    @model_validator(mode="after")
    def _consistent(self) -> Settings:
        if self.explanation_mode == "experimental_freeform" and self.environment != "development":
            raise ValueError("explanation_mode=experimental_freeform is development-only (set environment=development)")
        # conversation AI stage + explanation AI stage + retrieval must fit inside the overall deadline
        if 2 * self.ai_stage_timeout_s + self.retrieval_timeout_s >= self.analysis_deadline_s:
            raise ValueError("stage timeouts must sum to less than analysis_deadline_s")
        if self.public_deployment and self.ai_enabled:
            if self.turnstile_secret_key is None:
                raise ValueError("public deployment with AI requires SUBLETSHIELD_TURNSTILE_SECRET_KEY")
            if not (self.ai_beta_code_sha256 or self.ai_public_access):
                raise ValueError(
                    "public deployment with AI requires SUBLETSHIELD_AI_BETA_CODE_SHA256 (private beta) or an explicit "
                    "SUBLETSHIELD_AI_PUBLIC_ACCESS=true"
                )
        return self

    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip() and o.strip() != "*"]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
