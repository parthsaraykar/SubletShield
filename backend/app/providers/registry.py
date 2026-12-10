"""Provider selection. Fixture providers exist only for an explicitly selected demo scenario; every
other request gets LIVE providers. There is no global "fixture mode" that could leak into real
analyses."""
from __future__ import annotations

from app.agents.pipeline import ProviderSet
from app.config import get_settings
from app.providers.boston import BostonPropertySource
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
from app.schemas.enums import AnalysisMode
from app.tools.engines import conversation

_BOSTON: BostonPropertySource | None = None


def _boston() -> BostonPropertySource:
    global _BOSTON
    if _BOSTON is None:
        _BOSTON = BostonPropertySource()
    return _BOSTON


def live_providers() -> ProviderSet:
    settings = get_settings()
    prop = _boston() if settings.boston_data_enabled else UnconfiguredPropertySource()
    rent = SafmrSnapshotRentSource() if settings.rent_benchmarks_enabled else UnconfiguredRentSource()
    return ProviderSet(mode=AnalysisMode.LIVE, property_source=prop,
                       rent_source=rent, image_source=UnconfiguredImageSource(),
                       auth_source=UnconfiguredAuthorizationSource(),
                       conversation_analyzer=UnconfiguredConversationAnalyzer())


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
        "ai_models": "not configured (Phase 2: Cloudflare Workers AI)",
    }
