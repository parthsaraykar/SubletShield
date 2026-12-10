"""Provider selection. Fixture providers exist only for an explicitly selected demo scenario; every
other request gets LIVE providers. There is no global "fixture mode" that could leak into real
analyses."""
from __future__ import annotations

from app.agents.pipeline import ProviderSet
from app.config import get_settings
from app.providers.boston import BostonPropertySource
from app.providers.cloudflare import CloudflareClient, CloudflareTextGenerationProvider, CloudflareVisionProvider
from app.providers.contextual import ModelContextualAnalyzer
from app.providers.fixtures import (
    FixtureAuthorizationSource,
    FixtureConversationAnalyzer,
    FixtureImageSource,
    FixturePropertySource,
    FixtureRentSource,
    FixtureScenario,
)
from app.providers.live import (
    UnconfiguredAuthorizationSource,
    UnconfiguredConversationAnalyzer,
    UnconfiguredImageSource,
    UnconfiguredPropertySource,
    UnconfiguredRentSource,
)
from app.providers.rent_snapshot import SafmrSnapshotRentSource
from app.quota import AnalysisBudget, InferenceBudget, InMemoryQuota, PostgresQuota
from app.schemas.enums import AnalysisMode
from app.tools.engines import conversation

_BOSTON: BostonPropertySource | None = None


def _boston() -> BostonPropertySource:
    global _BOSTON
    if _BOSTON is None:
        _BOSTON = BostonPropertySource()
    return _BOSTON


_BUDGET: InferenceBudget | None = None


def inference_budget() -> InferenceBudget:
    global _BUDGET
    if _BUDGET is None:
        s = get_settings()
        backend = None
        if s.database_url:
            backend = PostgresQuota(s.database_url.get_secret_value())
        elif not s.quota_strict:
            backend = InMemoryQuota()
        _BUDGET = InferenceBudget(enabled=s.ai_enabled, backend=backend, strict=s.quota_strict,
                                  daily_limit=s.ai_daily_neuron_limit,
                                  per_analysis_limit=s.ai_per_analysis_neuron_limit,
                                  max_concurrency=s.ai_max_concurrency)
    return _BUDGET


def cloudflare_client() -> CloudflareClient | None:
    s = get_settings()
    if not (s.ai_enabled and s.cloudflare_account_id and s.cloudflare_api_token):
        return None
    return CloudflareClient(s.cloudflare_account_id, s.cloudflare_api_token.get_secret_value())


def ai_status() -> str:
    s = get_settings()
    if not s.ai_enabled:
        return "disabled (SUBLETSHIELD_AI_ENABLED=false)"
    if not (s.cloudflare_account_id and s.cloudflare_api_token):
        return "enabled but Cloudflare credentials missing"
    if not s.database_url and s.quota_strict:
        return "enabled but quota database missing (strict mode blocks model calls)"
    return "Cloudflare Workers AI configured"


def live_providers(analysis_budget: AnalysisBudget | None = None) -> ProviderSet:
    settings = get_settings()
    client = cloudflare_client()
    analysis_budget = analysis_budget or inference_budget().new_analysis()
    text = CloudflareTextGenerationProvider(client, inference_budget(), analysis_budget) if client else None
    analyzer = ModelContextualAnalyzer(text) if text else UnconfiguredConversationAnalyzer()
    prop = _boston() if settings.boston_data_enabled else UnconfiguredPropertySource()
    rent = SafmrSnapshotRentSource() if settings.rent_benchmarks_enabled else UnconfiguredRentSource()
    return ProviderSet(mode=AnalysisMode.LIVE, property_source=prop,
                       rent_source=rent, image_source=UnconfiguredImageSource(),
                       auth_source=UnconfiguredAuthorizationSource(), conversation_analyzer=analyzer,
                       text_provider=text)


def fixture_providers(scenario: FixtureScenario) -> ProviderSet:
    return ProviderSet(mode=AnalysisMode.FIXTURE, property_source=FixturePropertySource(scenario),
                       rent_source=FixtureRentSource(scenario), image_source=FixtureImageSource(scenario),
                       auth_source=FixtureAuthorizationSource(scenario),
                       conversation_analyzer=FixtureConversationAnalyzer(scenario))


def provider_status() -> dict[str, str]:
    live = live_providers()  # constructs only; no network calls
    return {
        "property_records": live.property_source.name,
        "rent_benchmarks": live.rent_source.name + (
            "" if getattr(live.rent_source, "path", None) else " (no snapshot ingested)"),
        "image_search": live.image_source.name,
        "conversation_analysis": f"{conversation.ANALYZER} (local, no external calls)",
        "ai_models": ai_status(),
    }


def vision_provider(analysis_budget: AnalysisBudget | None = None):
    client = cloudflare_client()
    if client is None:
        return None
    return CloudflareVisionProvider(client, inference_budget(), analysis_budget or inference_budget().new_analysis())
