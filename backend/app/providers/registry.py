"""Provider selection and lifecycle.

* Fixture providers exist only for an explicitly selected demo scenario; every other request gets LIVE providers.
* External AI providers are created for a request ONLY when AI is configured AND the user gave per-request consent
  (`consent_external_ai`). Without consent no private content is sent anywhere (Phase 2.1 audit A1).
* One shared Cloudflare HTTP client and one Boston client per process (no per-request client leaks); both are closed
  on application shutdown (`aclose_all`).
* Guidance retrieval: Postgres hybrid (FTS + pgvector) when a database is configured, else local BM25.
"""

from __future__ import annotations

import httpx

from app.agents.pipeline import ProviderSet
from app.config import get_settings
from app.providers.boston import BostonPropertySource
from app.providers.cloudflare import (
    CONTEXTUAL_MODEL,
    VISION_MODEL,
    CloudflareClient,
    CloudflareEmbeddingProvider,
    CloudflareTextGenerationProvider,
    CloudflareToolCallingProvider,
    CloudflareVisionProvider,
)
from app.providers.contextual import ModelContextualAnalyzer
from app.providers.fixtures import (
    FixtureAuthorizationSource,
    FixtureConversationAnalyzer,
    FixtureImageSource,
    FixturePropertySource,
    FixtureRentSource,
    FixtureScenario,
)
from app.providers.http import AllowListedClient
from app.providers.live import (
    UnconfiguredAuthorizationSource,
    UnconfiguredConversationAnalyzer,
    UnconfiguredImageSource,
    UnconfiguredPropertySource,
    UnconfiguredRentSource,
)
from app.providers.rent_snapshot import SafmrSnapshotRentSource
from app.quota import AnalysisBudget, InferenceBudget, InMemoryQuota, PostgresQuota
from app.retrieval.knowledge import LocalRetriever, PgHybridRetriever
from app.schemas.enums import AnalysisMode
from app.security.middleware import SlidingWindowLimiter
from app.tools.engines import conversation

_BOSTON: BostonPropertySource | None = None
_BUDGET: InferenceBudget | None = None
_CF: CloudflareClient | None = None
_CF_TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests only


def reset_for_tests(transport: httpx.AsyncBaseTransport | None = None) -> None:
    """Drop process singletons (and optionally route Cloudflare traffic to a mock transport). Tests only."""
    global _BOSTON, _BUDGET, _CF, _CF_TRANSPORT, _AI_DAILY
    _BOSTON, _BUDGET, _CF, _CF_TRANSPORT, _AI_DAILY = None, None, None, transport, None


async def aclose_all() -> None:
    global _CF, _BOSTON
    for c in (_CF.http if _CF else None, _BOSTON.client if _BOSTON else None):
        if c is not None:
            await c.aclose()
    _CF = _BOSTON = None


def _boston() -> BostonPropertySource:
    global _BOSTON
    if _BOSTON is None:
        _BOSTON = BostonPropertySource()
    return _BOSTON


def inference_budget() -> InferenceBudget:
    global _BUDGET
    if _BUDGET is None:
        s = get_settings()
        backend = None
        if s.database_url:
            backend = PostgresQuota(s.database_url.get_secret_value())
        elif not s.quota_strict:
            backend = InMemoryQuota()
        _BUDGET = InferenceBudget(
            enabled=s.ai_enabled,
            backend=backend,
            strict=s.quota_strict,
            daily_limit=s.ai_daily_neuron_limit,
            per_analysis_limit=s.ai_per_analysis_neuron_limit,
            max_concurrency=s.ai_max_concurrency,
            rolling_limit=s.ai_rolling_24h_neuron_limit or None,
        )
    return _BUDGET


def cloudflare_client() -> CloudflareClient | None:
    global _CF
    s = get_settings()
    if not (s.ai_enabled and s.cloudflare_account_id and s.cloudflare_api_token):
        return None
    if _CF is None:
        # retries=0: every potentially billable inference attempt must be covered by its own reservation.
        http = AllowListedClient(
            timeout_s=s.ai_stage_timeout_s,
            retries=0,
            max_concurrency=s.ai_max_concurrency,
            transport=_CF_TRANSPORT,
            retry_on_429=False,
        )
        _CF = CloudflareClient(s.cloudflare_account_id, s.cloudflare_api_token.get_secret_value(), http)
    return _CF


def ai_status() -> str:
    s = get_settings()
    if not s.ai_enabled:
        return "disabled (SUBLETSHIELD_AI_ENABLED=false)"
    if not (s.cloudflare_account_id and s.cloudflare_api_token):
        return "enabled but Cloudflare credentials missing"
    if not s.database_url and s.quota_strict:
        return "enabled but quota database missing (strict mode blocks model calls)"
    return "Cloudflare Workers AI configured (used only with per-request consent)"


def retriever(analysis_budget: AnalysisBudget, consent: bool = False):
    """Select the guidance retriever. Query embeddings are requested only with consent. Investigation queries are
    fixed signal-derived strings (which still reveal the detected signals); the rental assistant embeds the user's
    question, redacted by sanitize_outbound (activation review L5)."""
    s = get_settings()
    mode = s.retrieval_mode
    if mode == "local" or (mode == "auto" and not s.database_url) or not s.database_url:
        return LocalRetriever()
    client = cloudflare_client() if consent else None
    embedder = CloudflareEmbeddingProvider(client, inference_budget(), analysis_budget) if client else None
    return PgHybridRetriever(s.database_url.get_secret_value(), embedder, fallback=LocalRetriever())


def live_providers(analysis_budget: AnalysisBudget | None = None, *, consent: bool = False) -> ProviderSet:
    settings = get_settings()
    analysis_budget = analysis_budget or inference_budget().new_analysis()
    prop = _boston() if settings.boston_data_enabled else UnconfiguredPropertySource()
    rent = SafmrSnapshotRentSource() if settings.rent_benchmarks_enabled else UnconfiguredRentSource()
    client = cloudflare_client()
    if client is None:
        analyzer, text = UnconfiguredConversationAnalyzer(), None
    elif not consent:
        analyzer, text = None, None  # configured, but the user did not consent: nothing is sent (NOT_REQUESTED)
    else:
        text = CloudflareTextGenerationProvider(client, inference_budget(), analysis_budget)
        analyzer = ModelContextualAnalyzer(
            CloudflareTextGenerationProvider(client, inference_budget(), analysis_budget, model_id=CONTEXTUAL_MODEL)
        )
    explain_text = text if settings.explanation_mode != "template" else None
    return ProviderSet(
        mode=AnalysisMode.LIVE,
        property_source=prop,
        rent_source=rent,
        image_source=UnconfiguredImageSource(),
        auth_source=UnconfiguredAuthorizationSource(),
        conversation_analyzer=analyzer,
        text_provider=explain_text,
        retriever=retriever(analysis_budget, consent),
        analysis_budget=analysis_budget,
        explanation_mode=settings.explanation_mode,
    )


_AI_DAILY: SlidingWindowLimiter | None = None


def ai_allowance(client_key: str | None) -> bool:
    """True if this client may make another AI-consented request today (in-memory, single instance; review M5)."""
    global _AI_DAILY
    if _AI_DAILY is None:
        _AI_DAILY = SlidingWindowLimiter(get_settings().ai_requests_per_client_per_day, window_s=86_400)
    return _AI_DAILY.allow(client_key or "unknown")


def exhausted_budget() -> AnalysisBudget:
    """A zero allowance: model steps report QUOTA_EXHAUSTED (accurate wording) while deterministic checks run."""
    return AnalysisBudget(limit=0)


def assistant_providers(consent: bool, analysis_budget: AnalysisBudget | None = None):
    """(tool_provider, text_provider, retriever, analysis_budget) for the rental assistant. Without consent, or when AI
    is unconfigured, no model receives the question (deterministic routing + excerpts; FTS stays in our database)."""
    budget = analysis_budget or inference_budget().new_analysis()
    client = cloudflare_client() if consent else None
    if client is None:
        return None, None, retriever(budget, consent=False), budget
    return (
        CloudflareToolCallingProvider(client, inference_budget(), budget),
        CloudflareTextGenerationProvider(client, inference_budget(), budget),
        retriever(budget, consent=True),
        budget,
    )


def assistant_verifier(analysis_budget: AnalysisBudget, consent: bool):
    """Validator V2 Verification Agent: Gemma 4 (independent of the gpt-oss generator), same per-analysis budget."""
    client = cloudflare_client() if consent else None
    if client is None:
        return None
    return CloudflareTextGenerationProvider(client, inference_budget(), analysis_budget, model_id=VISION_MODEL)


def fixture_providers(scenario: FixtureScenario) -> ProviderSet:
    return ProviderSet(
        mode=AnalysisMode.FIXTURE,
        property_source=FixturePropertySource(scenario),
        rent_source=FixtureRentSource(scenario),
        image_source=FixtureImageSource(scenario),
        auth_source=FixtureAuthorizationSource(scenario),
        conversation_analyzer=FixtureConversationAnalyzer(scenario),
        retriever=LocalRetriever(),
    )


def provider_status() -> dict[str, str]:
    s = get_settings()
    rent = SafmrSnapshotRentSource() if s.rent_benchmarks_enabled else UnconfiguredRentSource()
    return {
        "property_records": _boston().name if s.boston_data_enabled else UnconfiguredPropertySource.name,
        "rent_benchmarks": rent.name + ("" if getattr(rent, "path", None) else " (no snapshot ingested)"),
        "image_search": UnconfiguredImageSource.name,
        "conversation_analysis": f"{conversation.ANALYZER} (local, no external calls)",
        "ai_models": ai_status(),
        "guidance_retrieval": (
            (
                "postgres FTS + pgvector (vectors used when embeddings exist)"
                if s.ai_enabled
                else "postgres FTS (no embeddings: AI disabled)"
            )
            if s.database_url and s.retrieval_mode != "local"
            else "local BM25"
        ),
        "explanations": s.explanation_mode,
    }


def vision_provider(analysis_budget: AnalysisBudget | None = None):
    client = cloudflare_client()
    if client is None:
        return None
    return CloudflareVisionProvider(client, inference_budget(), analysis_budget or inference_budget().new_analysis())
