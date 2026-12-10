"""Final analysis report contract and API request/error envelopes."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.checks import (
    CheckResult,
    ConversationResult,
    ImageResult,
    LandlordResult,
    PropertyResult,
    RentResult,
)
from app.schemas.enums import AnalysisMode, CheckName, CheckStatus, RiskVerdict
from app.schemas.evidence import Citation, Contradiction, EvidenceItem
from app.schemas.listing import ListingInput

DEMONSTRATION_NOTICE = (
    "DEMONSTRATION ONLY: this report was generated from a fictional, pre-built demonstration scenario. "
    "No real property records, rent benchmarks, image searches or landlords were checked. "
    "Do not use it to make decisions about a real rental."
)


class Checks(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    property: PropertyResult
    landlord: LandlordResult
    rent: RentResult
    image: ImageResult
    conversation: ConversationResult

    def all(self) -> list[CheckResult]:
        return [self.property, self.landlord, self.rent, self.image, self.conversation]


class EvidenceCompleteness(BaseModel):
    """Coverage of the checks that apply to this listing. Not a probability and not a confidence.

    denominator = applicable checks (status != NOT_APPLICABLE). NOT_APPLICABLE only arises from an
    explicit user declaration, so omitting inputs cannot shrink the denominator: missing inputs
    produce UNKNOWN checks that stay in the denominator and lower the score.
    """

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    applicable_checks: int = Field(ge=0, le=5)
    determined_checks: int = Field(ge=0, le=5)
    score: float = Field(ge=0, le=1, description="determined / applicable (0 when nothing applies)")
    critical_checks: list[CheckName]
    critical_checks_unresolved: list[CheckName]
    missing_user_inputs: list[str]
    unavailable_sources: list[str]


class FiredRule(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str
    description: str
    effect: RiskVerdict


class TraceEvent(BaseModel):
    """One executed workflow step. Never contains user text, conversation content or model reasoning."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    node: str
    status: Literal["COMPLETED", "FAILED", "SKIPPED"]
    duration_ms: float
    detail: str = Field(default="", max_length=200)


class GuidancePassage(BaseModel):
    """A retrieved passage of consumer guidance (RAG). Context about warning signs — never proof about a person."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    citation_id: str
    chunk_ref: str  # "<source_key>#<chunk_index>" in knowledge base version kb-v1
    passage: str = Field(max_length=1200)
    matched_for: str  # signal code / check outcome that triggered the query
    related_check: str = "CONVERSATION"  # check whose finding this guidance explains
    retrieval_method: str
    score: float


class InputSummary(BaseModel):
    """Non-sensitive echo of the analysed listing. Conversation text is never echoed back."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    address: str | None
    advertised_rent_usd: float | None
    rental_type: str
    bedrooms: int | None
    claimed_role: str
    listing_url_host: str | None
    conversation_provided: bool
    payment_requests_count: int


class AnalysisReport(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    report_id: str
    created_at: datetime
    mode: AnalysisMode
    demo_scenario: str | None = None
    demonstration_notice: str | None = None
    ruleset_version: str
    verdict: RiskVerdict
    headline: str
    explanation: str
    fired_rules: list[FiredRule]
    checks: Checks
    contradictions: list[Contradiction]
    completeness: EvidenceCompleteness
    missing_information: list[str]
    questions_for_landlord: list[str]
    next_actions: list[str]
    limitations: list[str]
    citations: list[Citation]
    guidance: list[GuidancePassage] = Field(default_factory=list)
    explanation_source: str = "TEMPLATE"
    execution_trace: list[TraceEvent] = Field(default_factory=list)
    input_summary: InputSummary

    def for_storage(self) -> dict:
        """Persistable form built from an explicit ALLOW-LIST (Phase 2, external review): anything not listed is
        dropped, so new fields are private by default. Never includes conversation turns or excerpts, record
        owner names, image match URLs or free-form evidence data."""
        d = self.model_dump(mode="json")
        return _allow(d, STORAGE_ALLOWLIST)

    def all_evidence(self) -> list[EvidenceItem]:
        return [e for c in self.checks.all() for e in c.evidence]

    @model_validator(mode="after")
    def _report_invariants(self) -> AnalysisReport:
        fixture_flags: list[bool] = [e.is_fixture for e in self.all_evidence()]
        p = self.checks.property
        if p.matched_record:
            fixture_flags.append(p.matched_record.is_fixture)
        if p.provenance:
            fixture_flags.append(p.provenance.is_fixture)
        fixture_flags += [h.is_fixture for h in p.housing_issues]
        if self.checks.rent.benchmark:
            fixture_flags.append(self.checks.rent.benchmark.is_fixture)
        fixture_flags += [c.is_fixture for c in self.citations]

        if self.mode == AnalysisMode.LIVE:
            if any(fixture_flags):
                raise ValueError("fixture data must never appear in a LIVE report")
            if self.demo_scenario or self.demonstration_notice:
                raise ValueError("LIVE reports cannot carry demo scenario fields")
        else:
            if not self.demo_scenario or self.demonstration_notice != DEMONSTRATION_NOTICE:
                raise ValueError("FIXTURE reports must name the scenario and carry the demonstration notice")
            if not all(e.is_fixture for e in self.all_evidence()):
                raise ValueError("all evidence in a FIXTURE report must be marked is_fixture")

        # Citation validation: every reference must resolve.
        cids = {c.id for c in self.citations}
        refs = [e.citation_id for e in self.all_evidence() if e.citation_id]
        refs += [s.guidance_citation_id for s in self.checks.conversation.signals if s.guidance_citation_id]
        if self.checks.rent.benchmark and self.checks.rent.benchmark.citation_id:
            refs.append(self.checks.rent.benchmark.citation_id)
        refs += [g.citation_id for g in self.guidance]
        dangling = set(refs) - cids
        if dangling:
            raise ValueError(f"unresolved citation ids: {sorted(dangling)}")

        # Defense in depth: CHECKS_PASSED invariants (the risk engine enforces these too).
        if self.verdict == RiskVerdict.CHECKS_PASSED:
            checks = self.checks.all()
            if any(c.critical and c.status != CheckStatus.PASSED for c in checks):
                raise ValueError("CHECKS_PASSED requires every critical check to be PASSED")
            if any(c.status in (CheckStatus.WARNING, CheckStatus.HIGH_RISK) for c in checks):
                raise ValueError("CHECKS_PASSED is incompatible with WARNING/HIGH_RISK checks")
            if any(i.direct_scam_indicator for c in checks for i in c.indicators):
                raise ValueError("CHECKS_PASSED is incompatible with direct scam indicators")
            if any(x.significant and not x.resolved for x in self.contradictions):
                raise ValueError("CHECKS_PASSED is incompatible with unresolved significant contradictions")
        return self


# ---- API envelopes ----------------------------------------------------------------------------

class AnalysisRequest(BaseModel):
    """Either an explicitly selected demonstration scenario (whose inputs are pre-populated by the
    server) OR a user listing — never both. Supplying listing fields together with a demo scenario
    is rejected so fictional records can never be attached to a real address."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    demo_scenario: str | None = Field(default=None, pattern=r"^[a-z0-9_]{1,64}$")
    listing: ListingInput | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> AnalysisRequest:
        if self.demo_scenario and self.listing is not None:
            raise ValueError("Provide either demo_scenario or listing, not both. Demonstration scenarios "
                             "use their own pre-defined inputs.")
        if not self.demo_scenario and self.listing is None:
            raise ValueError("Provide demo_scenario or listing.")
        if self.listing is not None and not self.listing.has_substantive_content():
            raise ValueError("Listing must include at least one of: URL, address, rent, landlord name, "
                             "messages or payment requests.")
        return self


class DemoScenarioInfo(BaseModel):
    id: str
    title: str
    description: str


class ErrorDetail(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    code: str
    message: str
    request_id: str | None = None
    fields: list[dict[str, str]] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadyResponse(BaseModel):
    status: Literal["ready", "degraded"]
    version: str
    ruleset_version: str
    demo_scenarios_enabled: bool
    providers: dict[str, str]


# ---- storage allow-list ---------------------------------------------------------------------------------
def _k(*names: str, **nested: dict) -> dict:
    """Allow-list spec: listed names kept as-is (None), nested specs filter sub-objects/lists."""
    return {**{n: None for n in names}, **nested}


_EVIDENCE = _k("id", "check", "claim", "stance", "relevance", "quality", "summary", "source_name", "citation_id",
               "retrieved_at", "is_fixture",
               data=_k("parcel_id", "land_use", "residential_units", "match_level", "ratio", "benchmark_usd",
                       "advertised_usd"))
_INDICATOR = _k("code", "severity", "description", "direct_scam_indicator", "basis", "evidence_ids")


def _check(*extra: str, **nested: dict) -> dict:
    return _k("check", "claim", "status", "availability", "critical", "title", "summary", "risk_severity",
              "applicable", "missing_information", "limitations", "error", *extra,
              evidence=_EVIDENCE, indicators=_INDICATOR, **nested)


STORAGE_ALLOWLIST: dict = _k(
    "report_id", "created_at", "mode", "demo_scenario", "demonstration_notice", "ruleset_version", "verdict",
    "headline", "explanation", "fired_rules", "contradictions", "completeness", "missing_information",
    "questions_for_landlord", "next_actions", "limitations", "citations", "input_summary",
    "guidance", "explanation_source", "execution_trace",
    checks=_k(
        property=_check("match_level", "candidate_count", "provenance", "housing_issues",
                        matched_record=_k("parcel_id", "address", "zip_code", "land_use", "residential_units",
                                          "source_dataset", "is_fixture")),
        landlord=_check("claimed_role", "name_match", "authorization_independently_verified",
                        "authorization_verification_method", "identity_verified"),
        rent=_check("advertised_rent_usd", "rental_type", "benchmark", "ratio_to_benchmark"),
        image=_check("search_scope", "images_checked"),
        conversation=_check("analyzer", "rules_status", "model_status", "model_id",
                            signals=_k("code", "severity", "guidance_citation_id", "speaker", "context",
                                       "detected_by")),
    ),
)


def _allow(value, spec):
    """Recursively keep only allow-listed keys (spec None = keep value)."""
    if spec is None:
        return value
    if isinstance(value, list):
        return [_allow(v, spec) for v in value]
    if not isinstance(value, dict):
        return None
    return {k: _allow(value[k], sub) for k, sub in spec.items() if k in value}
