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
    AuthorizationVerification,
    ContextualAnalysis,
    ImageSearch,
    ImageSearchStatus,
    LookupStatus,
    ModelFinding,
    PropertyLookup,
    QuotaExhausted,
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


class FixtureAuthorizationOutcome(_M):
    outcome: Literal["VERIFIED", "NOT_VERIFIED"] | Failure = "NOT_CONFIGURED"
    method: str = "Fictional demonstration verification"


class FixtureModelFinding(_M):
    code: str
    turn_id: str
    excerpt: str
    severity: Literal["LOW", "MODERATE", "HIGH"]
    context: str = "ASSERTED"
    legitimate_interpretation: str | None = None
    verification_recommendation: str | None = None


class FixtureConversationModelOutcome(_M):
    outcome: Literal["COMPLETED"] | Failure | Literal["QUOTA_EXHAUSTED"] = "NOT_CONFIGURED"
    findings: list[FixtureModelFinding] = Field(default_factory=list)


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
    authorization: FixtureAuthorizationOutcome = Field(default_factory=FixtureAuthorizationOutcome)
    conversation_model: FixtureConversationModelOutcome = Field(default_factory=FixtureConversationModelOutcome)
    expected: FixtureExpectation


async def _fail(outcome: str) -> None:
    if outcome == "TIMEOUT":
        await asyncio.sleep(3600)
    raise {"ERROR": SourceFailed, "UNAVAILABLE": SourceUnavailable, "QUOTA_EXHAUSTED": QuotaExhausted,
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
        from datetime import UTC, datetime

        from app.schemas.checks import Provenance
        prov = Provenance(source_organization="Demonstration data (fictional)", dataset_id="demo-fixtures",
                          resource_id=self.scenario.id, source_url="about:demo", record_id=o.record.parcel_id
                          if o.record else None, retrieved_at=datetime.now(UTC).isoformat(timespec="seconds"),
                          match_quality="FIXTURE", is_fixture=True)
        return PropertyLookup(
            status=LookupStatus(o.outcome), record=o.record, housing_issues=o.housing_issues,
            source_name="Demonstration property records (fictional)", citation=FIXTURE_CITATION,
            match_level="BUILDING" if o.record else "NONE", candidate_count=1 if o.record else 0, provenance=prov)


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

    async def search(self, images: list[bytes], listing_address: NormalizedAddress | None) -> ImageSearch:
        self._guard_address(listing_address)
        o = self.scenario.image_search
        if o.outcome not in ("NO_MATCHES", "MATCHES"):
            await _fail(o.outcome)
        return ImageSearch(status=ImageSearchStatus(o.outcome), scope=o.scope, images_checked=o.images_checked,
                           matches=o.matches, source_name="Demonstration image search (fictional)",
                           citation=FIXTURE_CITATION)


class FixtureAuthorizationSource(_FixtureBase):
    name = "fixture:authorization-verification"

    async def verify(self, landlord_name, claimed_role, record) -> AuthorizationVerification:
        o = self.scenario.authorization
        if o.outcome not in ("VERIFIED", "NOT_VERIFIED"):
            await _fail(o.outcome)
        return AuthorizationVerification(verified=o.outcome == "VERIFIED", method=o.method,
                                         source_name="Demonstration verification (fictional)",
                                         citation=FIXTURE_CITATION)


class FixtureConversationAnalyzer(_FixtureBase):
    """Returns the scenario's pre-written contextual findings. Not a model; labelled as demonstration data."""

    name = "fixture:contextual-analysis"

    async def analyze(self, turns) -> ContextualAnalysis:
        o = self.scenario.conversation_model
        if o.outcome != "COMPLETED":
            await _fail(o.outcome)
        return ContextualAnalysis(
            findings=[ModelFinding(**f.model_dump()) for f in o.findings], model_id="fixture:demo-analysis")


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

