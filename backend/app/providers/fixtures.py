"""Explicit demonstration (fixture) providers.

Fixture data is fictional and exists to demonstrate and test the pipeline. Isolation guarantees:
  * Fixture providers are constructed only for an explicitly selected demo scenario.
  * A scenario supplies its OWN listing input; the API rejects user listing fields alongside a scenario.
  * Fixture sources refuse to answer for any address other than their scenario's (defense in depth).
  * Every record/benchmark/citation they return is flagged is_fixture=True, and the report validator
    rejects fixture data in LIVE reports.
"""
from __future__ import annotations

import asyncio
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.providers.base import (
    ImageSearch,
    ImageSearchStatus,
    LookupStatus,
    PropertyLookup,
    SourceFailed,
    SourceNotConfigured,
    SourceUnavailable,
)
from app.schemas.checks import HousingIssue, ImageMatch, PropertyRecord, RentBenchmark
from app.schemas.enums import CheckStatus, ImageSearchScope, RentalType, RiskVerdict
from app.schemas.evidence import Citation
from app.schemas.listing import ListingInput, NormalizedAddress
from app.tools.address import normalize_address, same_location

SCENARIO_DIR = Path(__file__).resolve().parents[3] / "data" / "fixtures" / "scenarios"

FIXTURE_CITATION = Citation(
    id="demo_fixture_data", title="Fictional demonstration data (not a real record)",
    publisher="SubletShield demonstration fixtures", url=None, accessed=None, is_fixture=True)

Failure = Literal["ERROR", "UNAVAILABLE", "NOT_CONFIGURED", "TIMEOUT"]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FixturePropertyOutcome(_M):
    outcome: Literal["FOUND", "NOT_FOUND"] | Failure
    record: PropertyRecord | None = None
    housing_issues: list[HousingIssue] = Field(default_factory=list)


class FixtureRentOutcome(_M):
    outcome: Literal["FOUND", "NONE"] | Failure
    benchmark: RentBenchmark | None = None


class FixtureImageOutcome(_M):
    outcome: Literal["NO_MATCHES", "MATCHES"] | Failure
    scope: ImageSearchScope = ImageSearchScope.INTERNET_REVERSE_SEARCH
    images_checked: int = 0
    matches: list[ImageMatch] = Field(default_factory=list)


class FixtureExpectation(_M):
    """Expected outcome, used only by regression tests (never by the pipeline)."""

    verdict: RiskVerdict
    statuses: dict[str, CheckStatus]


class FixtureScenario(_M):
    id: str = Field(pattern=r"^[a-z0-9_]{1,64}$")
    title: str
    description: str
    ui_visible: bool
    input: ListingInput
    property: FixturePropertyOutcome
    rent_benchmark: FixtureRentOutcome
    image_search: FixtureImageOutcome
    expected: FixtureExpectation


async def _fail(outcome: str) -> None:
    if outcome == "TIMEOUT":
        await asyncio.sleep(3600)
    raise {"ERROR": SourceFailed, "UNAVAILABLE": SourceUnavailable,
           "NOT_CONFIGURED": SourceNotConfigured}.get(outcome, SourceFailed)()


class _FixtureBase:
    def __init__(self, scenario: FixtureScenario):
        self.scenario = scenario
        self._addr = (normalize_address(scenario.input.address, scenario.input.zip_code)
                      if scenario.input.address else None)

    def _guard_address(self, address: NormalizedAddress | None) -> None:
        if address is None and self._addr is None:
            return
        if address is None or self._addr is None or not same_location(address, self._addr):
            raise SourceFailed("fixture source queried for an address outside its scenario")


class FixturePropertySource(_FixtureBase):
    name = "fixture:property-records"

    async def lookup(self, address: NormalizedAddress) -> PropertyLookup:
        self._guard_address(address)
        o = self.scenario.property
        if o.outcome not in ("FOUND", "NOT_FOUND"):
            await _fail(o.outcome)
        return PropertyLookup(
            status=LookupStatus(o.outcome), record=o.record, housing_issues=o.housing_issues,
            source_name="Demonstration property records (fictional)", citation=FIXTURE_CITATION)


class FixtureRentSource(_FixtureBase):
    name = "fixture:rent-benchmarks"

    async def benchmark(self, zip_code: str, rental_type: RentalType, bedrooms: int | None
                        ) -> tuple[RentBenchmark | None, Citation | None]:
        if self._addr is None or zip_code != self._addr.zip_code:
            raise SourceFailed("fixture rent source queried outside its scenario")
        o = self.scenario.rent_benchmark
        if o.outcome not in ("FOUND", "NONE"):
            await _fail(o.outcome)
        if o.outcome == "NONE" or o.benchmark is None:
            return None, None
        b = o.benchmark
        if b.rental_type != rental_type or (b.bedrooms is not None and b.bedrooms != bedrooms):
            return None, None  # never compare against a mismatched rental type / size
        return b, FIXTURE_CITATION


class FixtureImageSource(_FixtureBase):
    name = "fixture:image-search"

    async def search(self, listing_address: NormalizedAddress | None) -> ImageSearch:
        self._guard_address(listing_address)
        o = self.scenario.image_search
        if o.outcome not in ("NO_MATCHES", "MATCHES"):
            await _fail(o.outcome)
        return ImageSearch(status=ImageSearchStatus(o.outcome), scope=o.scope, images_checked=o.images_checked,
                           matches=o.matches, source_name="Demonstration image search (fictional)",
                           citation=FIXTURE_CITATION)


@lru_cache(maxsize=1)
def load_scenarios() -> dict[str, FixtureScenario]:
    scenarios: dict[str, FixtureScenario] = {}
    for path in sorted(SCENARIO_DIR.glob("*.json")):
        sc = FixtureScenario.model_validate(json.loads(path.read_text()))
        if sc.id != path.stem:
            raise ValueError(f"scenario id {sc.id!r} does not match file name {path.name}")
        for item in [sc.property.record, *sc.property.housing_issues, sc.rent_benchmark.benchmark]:
            if item is not None and not item.is_fixture:
                raise ValueError(f"{path.name}: fixture records must set is_fixture=true")
        scenarios[sc.id] = sc
    return scenarios

