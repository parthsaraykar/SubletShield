"""SW: rent engine metadata validation, staleness and utilities (Phase 2.2). Thresholds are provisional."""
import pytest

from app.agents.pipeline import extract
from app.schemas.checks import RentBenchmark
from app.schemas.enums import CheckStatus, EvidenceAvailability, EvidenceRelevance, RentalType
from app.schemas.listing import ListingInput
from app.tools.engines import rent
from app.tools.engines.common import EngineContext


class Src:
    name = "stub"

    def __init__(self, b):
        self.b = b

    async def benchmark(self, zip_code, rental_type, bedrooms):
        return self.b, None


def B(amount=3000, **kw):
    base = dict(source="HUD SAFMR", source_kind="HUD_SAFMR", zip_code="02115", effective_date="2026-10-01",
                includes_utilities=True, geography="ZIP 02115", rental_type=RentalType.ENTIRE_UNIT, bedrooms=2,
                monthly_rent_usd=amount, benchmark_date="FY2027", statistic="SAFMR",
                relevance=EvidenceRelevance.DIRECT)
    base.update(kw)
    return RentBenchmark(**base)


async def run(bench, **kw):
    base = dict(address="1 Example St, Boston, MA 02115", rental_type="ENTIRE_UNIT", bedrooms=2,
                advertised_rent_usd=2900, utilities_included=True)
    base.update(kw)
    return await rent.run(extract(ListingInput(**base)), Src(bench), EngineContext(fixture=False))


async def test_studio_category_matches_zero_bedrooms():
    r = await run(B(bedrooms=0, amount=2400), bedrooms=0, advertised_rent_usd=2300)
    assert r.status == CheckStatus.PASSED


@pytest.mark.parametrize("bench_kw,listing_kw", [
    (dict(zip_code="02130"), {}),                          # conflicting benchmark geography
    (dict(rental_type=RentalType.PRIVATE_ROOM), {}),       # incompatible rental type
    (dict(bedrooms=3), {}),                                # bedroom mismatch
])
async def test_metadata_mismatch_means_no_comparison(bench_kw, listing_kw):
    r = await run(B(**bench_kw), **listing_kw)
    assert r.status == CheckStatus.UNKNOWN and r.availability == EvidenceAvailability.NO_SUITABLE_BENCHMARK


async def test_provider_relevance_label_is_not_trusted():
    r = await run(B(source_kind="ZILLOW_ZORI", relevance=EvidenceRelevance.DIRECT))
    assert r.status == CheckStatus.UNKNOWN and r.benchmark.relevance == EvidenceRelevance.INDIRECT


async def test_outdated_benchmark_cannot_pass():
    r = await run(B(effective_date="2021-10-01"))
    assert r.status == CheckStatus.UNKNOWN and any("years old" in x for x in r.limitations)


async def test_missing_utilities_information_caps_low_rent_at_warning():
    r = await run(B(), advertised_rent_usd=1200, utilities_included=None)
    assert r.status == CheckStatus.WARNING
    r2 = await run(B(), advertised_rent_usd=1200, utilities_included=True)
    assert r2.status == CheckStatus.HIGH_RISK  # extremely low with like-for-like utilities
    assert not any(i.direct_scam_indicator for i in r2.indicators)


@pytest.mark.parametrize("listing_kw,missing", [
    (dict(bedrooms=None), "bedrooms"), (dict(address="1 Example St"), "ZIP code"),
])
async def test_missing_inputs(listing_kw, missing):
    r = await run(B(), **listing_kw)
    assert r.status == CheckStatus.UNKNOWN and any(missing.lower() in m.lower() for m in r.missing_information)


@pytest.mark.parametrize("rt", ["PRIVATE_ROOM", "SHARED_ROOM", "SHORT_TERM_SUBLET"])
async def test_rooms_and_sublets_get_no_apartment_benchmark(rt):
    from app.providers.rent_snapshot import SafmrSnapshotRentSource
    src = SafmrSnapshotRentSource.__new__(SafmrSnapshotRentSource)
    src._data = {"records": [], "fiscal_year": 2027}
    src.path = None
    b, _ = await SafmrSnapshotRentSource.benchmark(src, "02115", RentalType(rt), 2)
    assert b is None


async def test_legitimate_discounted_sublet_is_never_likely_scam_on_price():
    from app.agents.pipeline import run_analysis
    from app.providers.registry import live_providers
    r = await run_analysis(ListingInput(address="1 Example St, Boston, MA 02115", rental_type="SHORT_TERM_SUBLET",
                                        bedrooms=2, advertised_rent_usd=700), live_providers(), demo_scenario=None,
                           engine_timeout_s=2)
    assert r.verdict.value != "LIKELY_SCAM" and r.checks.rent.status == CheckStatus.UNKNOWN
