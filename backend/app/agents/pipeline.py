"""Investigation pipeline (Phase 1 orchestration).

Stages:  extract -> normalize -> [property | rent | image | conversation] (parallel)
         -> landlord (depends on property record) -> aggregate -> risk -> report.

Implemented as plain asyncio. Each stage boundary maps 1:1 onto a future LangGraph node (Phase 2),
when conditional routing over real tools and LLM calls justifies the dependency.
Failure policy: every engine runs under a timeout; any exception or timeout becomes an UNKNOWN
result for that check (never PASSED), with a sanitized error message.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable
from dataclasses import dataclass
from typing import Any

from app.providers.base import (
    AuthorizationVerificationSource,
    ContextualConversationAnalyzer,
    ImageSearchSource,
    PropertyRecordsSource,
    RentBenchmarkSource,
    TextGenerationProvider,
)
from app.schemas.checks import (
    CheckResult,
    ConversationResult,
    ImageResult,
    LandlordResult,
    PropertyResult,
    RentResult,
)
from app.schemas.enums import AnalysisMode, CheckStatus, EvidenceAvailability
from app.schemas.listing import ExtractedListing, ExtractionMethod, ListingInput
from app.schemas.report import AnalysisReport
from app.security.url_safety import url_host
from app.tools.address import normalize_address
from app.tools.conversation_turns import parse_turns
from app.tools.engines import conversation, image, landlord, property, rent

log = logging.getLogger("subletshield.pipeline")


@dataclass(frozen=True)
class ProviderSet:
    mode: AnalysisMode
    property_source: PropertyRecordsSource
    rent_source: RentBenchmarkSource
    image_source: ImageSearchSource
    auth_source: AuthorizationVerificationSource | None = None
    conversation_analyzer: ContextualConversationAnalyzer | None = None
    text_provider: TextGenerationProvider | None = None  # explanations (only with consent + non-template mode)
    retriever: Any = None  # guidance retriever (LocalRetriever / PgHybridRetriever)
    analysis_budget: Any = None  # shared per-analysis AI budget (embeddings, text)
    explanation_mode: str = "template"


def extract(listing: ListingInput) -> ExtractedListing:
    """Phase 1: structured fields only. Phase 2 adds vision/text-model extraction with schema validation."""
    # P-10: a ZIP code on its own is enough for the ZIP-level HUD benchmark; previously it was dropped when no street
    # address was given, so every ZIP-only rent check was UNKNOWN. The property check still needs a street address.
    addr = (
        normalize_address(listing.address or "", listing.zip_code) if (listing.address or listing.zip_code) else None
    )
    return ExtractedListing(
        extraction_method=ExtractionMethod.STRUCTURED_INPUT,
        address=addr,
        advertised_rent_usd=listing.advertised_rent_usd,
        rental_type=listing.rental_type,
        bedrooms=listing.bedrooms,
        lease_duration_months=listing.lease_duration_months,
        landlord_name=listing.landlord_name,
        claimed_role=listing.claimed_role,
        messages_text=listing.messages_text,
        messages_source=listing.messages_source,
        turns=parse_turns(listing.messages_text, listing.messages_source, listing.landlord_name)
        if listing.messages_text
        else [],
        utilities_included=listing.utilities_included,
        deposit_usd=listing.deposit_usd,
        payment_requests=listing.payment_requests,
        listing_has_photos=listing.listing_has_photos,
        landlord_contacted=listing.landlord_contacted,
        verification_steps=listing.verification_steps,
        listing_url_host=url_host(listing.listing_url),
    )


_FAILED_TITLES = {
    PropertyResult: property.TITLE,
    LandlordResult: landlord.TITLE,
    RentResult: rent.TITLE,
    ImageResult: image.TITLE,
    ConversationResult: conversation.TITLE,
}


async def _guard[T: CheckResult](coro: Awaitable[T], cls: type[T], timeout_s: float) -> T:
    try:
        return await asyncio.wait_for(coro, timeout=timeout_s)
    except TimeoutError:
        log.warning("engine timeout", extra={"engine": cls.__name__})
        msg = "The check timed out."
    except Exception as exc:  # noqa: BLE001
        log.error("engine failure", extra={"engine": cls.__name__, "error_type": type(exc).__name__})
        msg = "The check could not be completed due to an internal error."
    return cls(
        status=CheckStatus.UNKNOWN,
        availability=EvidenceAvailability.SOURCE_ERROR,
        title=_FAILED_TITLES[cls],
        summary=f"{msg} This check is treated as not verified.",
        error=msg,
    )


async def run_analysis(
    listing: ListingInput,
    providers: ProviderSet,
    *,
    demo_scenario: str | None,
    engine_timeout_s: float,
    images: list[bytes] | None = None,
    max_steps: int | None = None,
) -> AnalysisReport:
    """Run the LangGraph investigation workflow (app/agents/graph.py) and return the validated report."""
    from app.agents.graph import GRAPH, MAX_GRAPH_STEPS

    fixture = providers.mode == AnalysisMode.FIXTURE
    if fixture != (demo_scenario is not None):
        raise ValueError("fixture providers are only valid for an explicitly selected demo scenario")
    state = await GRAPH.ainvoke(
        {
            "listing": listing,
            "providers": providers,
            "demo_scenario": demo_scenario,
            "engine_timeout_s": engine_timeout_s,
            "images": images or [],
            "trace": [],
        },
        {"recursion_limit": max_steps or MAX_GRAPH_STEPS},
    )
    return state["report"]
