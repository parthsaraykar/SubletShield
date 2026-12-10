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
import uuid
from collections.abc import Awaitable
from dataclasses import dataclass
from datetime import UTC, datetime

from app.agents import report_builder
from app.providers.base import (
    AuthorizationVerificationSource,
    ContextualConversationAnalyzer,
    ImageSearchSource,
    PropertyRecordsSource,
    RentBenchmarkSource,
)
from app.retrieval.knowledge import retrieve_guidance
from app.risk import aggregate
from app.risk.engine import RULESET_VERSION, RiskInputs, assess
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
from app.schemas.report import DEMONSTRATION_NOTICE, AnalysisReport, Checks, InputSummary
from app.security.url_safety import url_host
from app.tools.address import normalize_address
from app.tools.conversation_turns import parse_turns
from app.tools.engines import conversation, image, landlord, property, rent
from app.tools.engines.common import EngineContext

log = logging.getLogger("subletshield.pipeline")


@dataclass(frozen=True)
class ProviderSet:
    mode: AnalysisMode
    property_source: PropertyRecordsSource
    rent_source: RentBenchmarkSource
    image_source: ImageSearchSource
    auth_source: AuthorizationVerificationSource | None = None
    conversation_analyzer: ContextualConversationAnalyzer | None = None


def extract(listing: ListingInput) -> ExtractedListing:
    """Phase 1: structured fields only. Phase 2 adds vision/text-model extraction with schema validation."""
    addr = normalize_address(listing.address, listing.zip_code) if listing.address else None
    return ExtractedListing(
        extraction_method=ExtractionMethod.STRUCTURED_INPUT, address=addr,
        advertised_rent_usd=listing.advertised_rent_usd, rental_type=listing.rental_type,
        bedrooms=listing.bedrooms, lease_duration_months=listing.lease_duration_months,
        landlord_name=listing.landlord_name, claimed_role=listing.claimed_role,
        messages_text=listing.messages_text, messages_source=listing.messages_source,
        turns=parse_turns(listing.messages_text, listing.messages_source, listing.landlord_name)
        if listing.messages_text else [],
        utilities_included=listing.utilities_included, deposit_usd=listing.deposit_usd,
        payment_requests=listing.payment_requests,
        listing_has_photos=listing.listing_has_photos, landlord_contacted=listing.landlord_contacted,
        verification_steps=listing.verification_steps, listing_url_host=url_host(listing.listing_url))


_FAILED_TITLES = {PropertyResult: property.TITLE, LandlordResult: landlord.TITLE, RentResult: rent.TITLE,
                  ImageResult: image.TITLE, ConversationResult: conversation.TITLE}


async def _guard[T: CheckResult](coro: Awaitable[T], cls: type[T], timeout_s: float) -> T:
    try:
        return await asyncio.wait_for(coro, timeout=timeout_s)
    except TimeoutError:
        log.warning("engine timeout", extra={"engine": cls.__name__})
        msg = "The check timed out."
    except Exception as exc:  # noqa: BLE001
        log.error("engine failure", extra={"engine": cls.__name__, "error_type": type(exc).__name__})
        msg = "The check could not be completed due to an internal error."
    return cls(status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.SOURCE_ERROR,
               title=_FAILED_TITLES[cls], summary=f"{msg} This check is treated as not verified.", error=msg)


async def run_analysis(listing: ListingInput, providers: ProviderSet, *, demo_scenario: str | None,
                       engine_timeout_s: float, images: list[bytes] | None = None) -> AnalysisReport:
    fixture = providers.mode == AnalysisMode.FIXTURE
    if fixture != (demo_scenario is not None):
        raise ValueError("fixture providers are only valid for an explicitly selected demo scenario")
    ctx = EngineContext(fixture=fixture)
    x = extract(listing)

    prop_r, rent_r, image_r, conv_r = await asyncio.gather(
        _guard(property.run(x, providers.property_source, ctx), PropertyResult, engine_timeout_s),
        _guard(rent.run(x, providers.rent_source, ctx), RentResult, engine_timeout_s),
        _guard(image.run(x, providers.image_source, ctx, images), ImageResult, engine_timeout_s),
        _guard(conversation.run(x, providers.conversation_analyzer, ctx), ConversationResult, engine_timeout_s),
    )
    land_r = await _guard(landlord.run(x, prop_r, ctx, providers.auth_source), LandlordResult, engine_timeout_s)

    checks = aggregate.mark_critical(Checks(property=prop_r, landlord=land_r, rent=rent_r, image=image_r,
                                            conversation=conv_r))
    contradictions = aggregate.detect_contradictions(checks)
    comp = aggregate.completeness(checks)
    verdict, fired = assess(RiskInputs(checks=checks, contradictions=contradictions, completeness=comp))
    guidance, guidance_cits, guidance_lims = retrieve_guidance(checks)
    for c in guidance_cits:
        ctx.citations.setdefault(c.id, c)

    return AnalysisReport(
        report_id=str(uuid.uuid4()), created_at=datetime.now(UTC), mode=providers.mode,
        demo_scenario=demo_scenario, demonstration_notice=DEMONSTRATION_NOTICE if fixture else None,
        ruleset_version=RULESET_VERSION, verdict=verdict, headline=report_builder.HEADLINES[verdict],
        explanation=report_builder.explanation(verdict, fired, checks), fired_rules=fired, checks=checks,
        contradictions=contradictions, completeness=comp, missing_information=comp.missing_user_inputs,
        questions_for_landlord=report_builder.questions_for_landlord(checks),
        next_actions=report_builder.next_actions(verdict, checks),
        limitations=report_builder.limitations(checks, fixture) + guidance_lims,
        guidance=guidance,
        citations=sorted(ctx.citations.values(), key=lambda c: c.id),
        input_summary=InputSummary(
            address=x.address.raw if x.address else None, advertised_rent_usd=x.advertised_rent_usd,
            rental_type=x.rental_type.value, bedrooms=x.bedrooms, claimed_role=x.claimed_role.value,
            listing_url_host=x.listing_url_host, conversation_provided=bool(x.messages_text),
            payment_requests_count=len(x.payment_requests)),
    )
