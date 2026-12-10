"""Engine 3 — rental price intelligence.

Claim tested: the advertised rent is not anomalously low for a comparable rental.
Rules (deterministic; thresholds are design choices to be calibrated in Phase 3 evaluation):
  * A benchmark is DIRECT only if it matches rental type and bedroom count at ZIP (or finer) level.
    HUD SAFMR (ZIP x bedrooms) can be DIRECT for entire units. Zillow ZORI is a ZIP-level, all-unit-size
    index and is only INDIRECT; it can never establish PASSED.
  * No suitable benchmark for rooms, shared rooms or short-term sublets -> UNKNOWN (never PASSED).
  * ratio = advertised / benchmark.  DIRECT: < 0.50 HIGH_RISK, < 0.75 WARNING, else PASSED.
    INDIRECT: < 0.50 WARNING, else UNKNOWN.
  * Low rent is never treated as proof of fraud: rent indicators are not `direct_scam_indicator`s and
    the risk engine never returns LIKELY_SCAM on price alone.
"""
from __future__ import annotations

from app.providers.base import RentBenchmarkSource
from app.retrieval.guidance import guidance_for
from app.schemas.checks import RentResult
from app.schemas.enums import (
    CheckName,
    CheckStatus,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    RentalType,
    Severity,
)
from app.schemas.evidence import RiskIndicator
from app.schemas.listing import ExtractedListing
from app.tools.engines.common import EngineContext, EvidenceBuilder, availability_for_error

TITLE = "Rent comparison"
HIGH_RISK_RATIO = 0.50
WARNING_RATIO = 0.75


def _unknown(listing: ExtractedListing, availability: EvidenceAvailability, summary: str,
             missing: list[str] | None = None, error: str | None = None) -> RentResult:
    return RentResult(status=CheckStatus.UNKNOWN, availability=availability, title=TITLE, summary=summary,
                      missing_information=missing or [], error=error,
                      advertised_rent_usd=listing.advertised_rent_usd, rental_type=listing.rental_type,
                      limitations=["Low rent alone is never proof of a scam."])


async def run(listing: ExtractedListing, source: RentBenchmarkSource, ctx: EngineContext) -> RentResult:
    missing = []
    if listing.advertised_rent_usd is None:
        missing.append("Advertised monthly rent")
    if listing.rental_type == RentalType.UNSPECIFIED:
        missing.append("Rental type (entire unit, private room, shared room or short-term sublet)")
    zip_code = listing.address.zip_code if listing.address else None
    if not zip_code:
        missing.append("ZIP code")
    if listing.rental_type == RentalType.ENTIRE_UNIT and listing.bedrooms is None:
        missing.append("Number of bedrooms")
    if missing:
        return _unknown(listing, EvidenceAvailability.MISSING_USER_INPUT,
                        "Rent could not be compared because some details are missing.", missing)
    assert zip_code is not None and listing.advertised_rent_usd is not None

    try:
        bench, citation = await source.benchmark(zip_code, listing.rental_type, listing.bedrooms)
    except Exception as exc:  # noqa: BLE001
        availability, msg = availability_for_error(exc)
        return _unknown(listing, availability, f"Rent benchmarks could not be retrieved. {msg}",
                        ["Rent benchmark for this area"], error=msg)
    if bench is None:
        return _unknown(listing, EvidenceAvailability.NO_SUITABLE_BENCHMARK,
                        f"No suitable public rent benchmark exists for a {listing.rental_type.value.lower()
                        .replace('_', ' ')} in ZIP {zip_code}, so rent was not compared.",
                        ["Comparable listings for the same rental type"])

    rent = listing.advertised_rent_usd
    ratio = round(rent / bench.monthly_rent_usd, 3)
    ev = EvidenceBuilder(CheckName.RENT, ctx)
    direct = bench.relevance == EvidenceRelevance.DIRECT
    pct = round(ratio * 100)
    desc = (f"Advertised ${rent:,.0f}/month is {pct}% of the benchmark ${bench.monthly_rent_usd:,.0f} "
            f"({bench.statistic}, {bench.geography}, {bench.benchmark_date}).")
    limitations = ["Low rent alone is never proof of a scam; discounts, sublets and included roommates are "
                   "common.", f"Benchmark: {bench.source}, {bench.benchmark_date}."]
    if not direct:
        limitations.append("This benchmark is not specific to the rental type and bedroom count, so it can "
                           "only flag extreme differences.")
    bench_cid = ctx.cite(citation)
    bench = bench.model_copy(update={"citation_id": bench_cid})

    indicators: list[RiskIndicator] = []
    high_cut, warn_cut = (HIGH_RISK_RATIO, WARNING_RATIO) if direct else (None, HIGH_RISK_RATIO)
    if high_cut is not None and ratio < high_cut:
        status, sev = CheckStatus.HIGH_RISK, Severity.HIGH
    elif ratio < warn_cut:
        status, sev = CheckStatus.WARNING, Severity.MODERATE
    elif direct:
        status, sev = CheckStatus.PASSED, None
    else:
        status, sev = CheckStatus.UNKNOWN, None

    stance = EvidenceStance.CONTRADICTS if sev else (EvidenceStance.SUPPORTS if direct else EvidenceStance.NEUTRAL)
    eid = ev.add(ClaimType.RENT_NOT_ANOMALOUSLY_LOW, stance, bench.relevance, EvidenceQuality.PUBLISHED_BENCHMARK,
                 desc, bench.source, citation=citation,
                 data={"ratio": ratio, "benchmark_usd": bench.monthly_rent_usd, "advertised_usd": rent})
    if sev:
        g = guidance_for("BELOW_MARKET_RENT")
        if g:
            ctx.cite(g[0])
        indicators.append(RiskIndicator(
            code="BELOW_MARKET_RENT", severity=sev, evidence_ids=[eid],
            description=f"Rent is {pct}% of the comparison benchmark. " + (g[1] if g else "")))
    summary = {
        CheckStatus.HIGH_RISK: f"The rent is far below the benchmark ({pct}%). This is a common scam lure, "
                               "but not proof on its own.",
        CheckStatus.WARNING: f"The rent is noticeably below the benchmark ({pct}%). Ask why.",
        CheckStatus.PASSED: f"The rent is in a plausible range ({pct}% of the benchmark).",
        CheckStatus.UNKNOWN: f"Only a general area index was available ({pct}% of it); it is not specific "
                             "enough to judge this rent.",
    }[status]
    return RentResult(status=status, availability=EvidenceAvailability.AVAILABLE if direct
                      else EvidenceAvailability.PARTIAL, title=TITLE, summary=summary, evidence=ev.items,
                      indicators=indicators, limitations=limitations, advertised_rent_usd=rent,
                      rental_type=listing.rental_type, benchmark=bench, ratio_to_benchmark=ratio)
