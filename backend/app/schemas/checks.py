"""Per-check result contracts with enforced evidentiary invariants.

Invariants (validated on construction, so no engine can violate them silently):
  I1  PASSED requires >=1 evidence item that SUPPORTS this check's primary claim, with DIRECT
      relevance and a quality acceptable for that check (e.g. PROPERTY needs an OFFICIAL_RECORD).
      Merely having *some* evidence is not enough.
  I2  PASSED is incompatible with any DIRECT CONTRADICTS evidence in the check, and with any
      indicator of severity MODERATE or HIGH.
  I3  HIGH_RISK requires >=1 HIGH indicator; WARNING requires >=1 indicator of severity >= MODERATE.
  I4  UNKNOWN cannot carry MODERATE/HIGH indicators (risk must not be hidden inside UNKNOWN).
  I5  NOT_APPLICABLE <=> availability DECLARED_NOT_APPLICABLE, with no evidence and no indicators.
  I6  All evidence/indicator references belong to this check.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.schemas.enums import (
    AnalysisStepStatus,
    CheckName,
    CheckStatus,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    ImageSearchScope,
    LandlordRole,
    NameMatch,
    RentalType,
    Severity,
    SpeakerRole,
)
from app.schemas.evidence import EvidenceItem, RiskIndicator
from app.schemas.listing import ConversationTurn, VerificationSteps

_SEVERITY_RANK = {Severity.LOW: 1, Severity.MODERATE: 2, Severity.HIGH: 3}

PRIMARY_CLAIM: dict[CheckName, ClaimType] = {
    CheckName.PROPERTY: ClaimType.PROPERTY_EXISTS,
    CheckName.LANDLORD: ClaimType.AUTHORIZATION_INDEPENDENTLY_CONFIRMED,
    CheckName.RENT: ClaimType.RENT_NOT_ANOMALOUSLY_LOW,
    CheckName.IMAGE: ClaimType.IMAGES_NOT_REUSED_ELSEWHERE,
    CheckName.CONVERSATION: ClaimType.CONVERSATION_NO_WARNING_SIGNS_DETECTED,
}

# Evidence qualities that may establish PASSED for each check (I1).
PASSING_QUALITIES: dict[CheckName, frozenset[EvidenceQuality]] = {
    CheckName.PROPERTY: frozenset({EvidenceQuality.OFFICIAL_RECORD}),
    # Phase 2.0 (external review): a user's statement is preserved but never sufficient. Only a verification
    # performed by a SubletShield-run source can establish authorization; matching records cannot.
    CheckName.LANDLORD: frozenset({EvidenceQuality.INDEPENDENT_VERIFICATION}),
    CheckName.RENT: frozenset({EvidenceQuality.PUBLISHED_BENCHMARK}),
    CheckName.IMAGE: frozenset({EvidenceQuality.SEARCH_SERVICE}),
    CheckName.CONVERSATION: frozenset({EvidenceQuality.DETERMINISTIC_RULE, EvidenceQuality.MODEL_INFERENCE}),
}
# Additional requirement: PASSED needs direct supporting evidence of EVERY listed quality. For the conversation
# check the regex baseline alone can never establish PASSED; a completed contextual analysis is also required.
REQUIRED_PASSING_QUALITIES: dict[CheckName, frozenset[EvidenceQuality]] = {
    CheckName.CONVERSATION: frozenset({EvidenceQuality.DETERMINISTIC_RULE, EvidenceQuality.MODEL_INFERENCE}),
}


class CheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    check: CheckName
    status: CheckStatus
    availability: EvidenceAvailability
    critical: bool = Field(default=False, description="Set by the risk policy; critical checks must PASS "
                                                       "for CHECKS_PASSED.")
    title: str
    summary: str = Field(max_length=800)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    indicators: list[RiskIndicator] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    error: str | None = Field(default=None, max_length=300, description="Sanitized error, no internals.")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def claim(self) -> ClaimType:
        return PRIMARY_CLAIM[self.check]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def risk_severity(self) -> Severity | None:
        """Highest indicator severity; None when no indicators. Not a probability."""
        if not self.indicators:
            return None
        return max((i.severity for i in self.indicators), key=_SEVERITY_RANK.__getitem__)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def applicable(self) -> bool:
        return self.status != CheckStatus.NOT_APPLICABLE

    def _max_rank(self) -> int:
        return max((_SEVERITY_RANK[i.severity] for i in self.indicators), default=0)

    def passing_evidence(self) -> list[EvidenceItem]:
        claim = PRIMARY_CLAIM[self.check]
        return [e for e in self.evidence
                if e.claim == claim and e.stance == EvidenceStance.SUPPORTS
                and e.relevance == EvidenceRelevance.DIRECT
                and e.quality in PASSING_QUALITIES[self.check]]

    @model_validator(mode="after")
    def _invariants(self) -> CheckResult:
        ev_ids = {e.id for e in self.evidence}
        if len(ev_ids) != len(self.evidence):
            raise ValueError("duplicate evidence ids")
        for e in self.evidence:  # I6
            if e.check != self.check:
                raise ValueError(f"evidence {e.id} belongs to {e.check}, not {self.check}")
        for ind in self.indicators:
            missing = set(ind.evidence_ids) - ev_ids
            if missing:
                raise ValueError(f"indicator {ind.code} references unknown evidence {sorted(missing)}")
        rank = self._max_rank()
        s = self.status
        if s == CheckStatus.PASSED:
            passing = self.passing_evidence()
            if not passing:  # I1
                raise ValueError(f"{self.check} PASSED without direct supporting evidence for "
                                 f"{PRIMARY_CLAIM[self.check]}")
            missing_q = REQUIRED_PASSING_QUALITIES.get(self.check, frozenset()) - {e.quality for e in passing}
            if missing_q:
                raise ValueError(f"{self.check} PASSED requires supporting evidence of qualities "
                                 f"{sorted(q.value for q in missing_q)}")
            if any(e.stance == EvidenceStance.CONTRADICTS and e.relevance == EvidenceRelevance.DIRECT
                   for e in self.evidence):  # I2
                raise ValueError(f"{self.check} PASSED despite direct contradicting evidence")
            if rank >= 2:
                raise ValueError(f"{self.check} PASSED with MODERATE/HIGH indicators")
            if self.availability not in (EvidenceAvailability.AVAILABLE, EvidenceAvailability.PARTIAL):
                raise ValueError(f"{self.check} PASSED with availability {self.availability}")
        elif s == CheckStatus.HIGH_RISK and rank < 3:  # I3
            raise ValueError(f"{self.check} HIGH_RISK requires a HIGH indicator")
        elif s == CheckStatus.WARNING and rank < 2:
            raise ValueError(f"{self.check} WARNING requires a MODERATE or HIGH indicator")
        elif s == CheckStatus.UNKNOWN and rank >= 2:  # I4
            raise ValueError(f"{self.check} UNKNOWN must not hide MODERATE/HIGH indicators")
        is_na = s == CheckStatus.NOT_APPLICABLE  # I5
        if is_na != (self.availability == EvidenceAvailability.DECLARED_NOT_APPLICABLE):
            raise ValueError("NOT_APPLICABLE status and DECLARED_NOT_APPLICABLE availability must coincide")
        if is_na and (self.evidence or self.indicators):
            raise ValueError("NOT_APPLICABLE checks carry no evidence or indicators")
        return self


# ---- Engine-specific results ------------------------------------------------------------------

class PropertyRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    parcel_id: str
    address: str
    zip_code: str | None = None
    land_use: str | None = None
    residential_units: int | None = None
    owner_name: str | None = None
    owner_occupied: bool | None = None
    source_dataset: str
    is_fixture: bool = False


class HousingIssue(BaseModel):
    """Housing-condition record (e.g. RentSmart / code violations). Reported separately; never a
    fraud indicator."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    date: str | None = None
    category: str
    description: str = Field(max_length=300)
    status: str | None = None
    source_dataset: str
    is_fixture: bool = False


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    source_organization: str
    dataset_id: str
    resource_id: str
    source_url: str
    record_id: str | None = None
    source_date: str | None = None
    retrieved_at: str
    match_quality: str  # e.g. "EXACT_NORMALIZED", "SUFFIX_VARIANT"
    limitations: list[str] = Field(default_factory=list)
    is_fixture: bool = False


class PropertyResult(CheckResult):
    check: Literal[CheckName.PROPERTY] = CheckName.PROPERTY
    matched_record: PropertyRecord | None = None
    match_level: Literal["UNIT", "BUILDING", "NONE"] = "NONE"
    candidate_count: int = Field(default=0, ge=0)
    provenance: Provenance | None = None
    housing_issues: list[HousingIssue] = Field(default_factory=list)


class LandlordResult(CheckResult):
    """Separates four things that are easy to conflate: what the user reports, whether public ownership records
    are consistent with the claimed role, whether SubletShield independently verified authorization, and identity
    (never verified)."""

    check: Literal[CheckName.LANDLORD] = CheckName.LANDLORD
    claimed_role: LandlordRole = LandlordRole.UNKNOWN
    record_owner_name: str | None = None
    name_match: NameMatch = NameMatch.UNKNOWN  # public ownership consistency only
    user_reported_verification: VerificationSteps = Field(default_factory=VerificationSteps)
    authorization_independently_verified: bool = False
    authorization_verification_method: str | None = None
    identity_verified: Literal[False] = Field(
        default=False, description="Always False: SubletShield cannot verify personal identity.")


class RentBenchmark(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    source: str
    source_kind: Literal["HUD_SAFMR", "ZILLOW_ZORI", "OTHER"] = "OTHER"
    zip_code: str | None = None
    effective_date: str | None = Field(default=None, description="ISO date the benchmark takes effect")
    includes_utilities: bool | None = None
    geography: str  # e.g. "ZIP 02115"
    rental_type: RentalType
    bedrooms: int | None
    monthly_rent_usd: float = Field(gt=0)
    benchmark_date: str  # ISO date or fiscal period
    statistic: str  # e.g. "40th percentile gross rent (SAFMR)"
    relevance: EvidenceRelevance
    citation_id: str | None = None
    is_fixture: bool = False


class RentResult(CheckResult):
    check: Literal[CheckName.RENT] = CheckName.RENT
    advertised_rent_usd: float | None = None
    rental_type: RentalType = RentalType.UNSPECIFIED
    benchmark: RentBenchmark | None = None
    ratio_to_benchmark: float | None = None


class ImageMatch(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    page_url: str | None = None
    page_title: str | None = None
    associated_address: str | None = None
    conflicting_address: bool = False


class ImageResult(CheckResult):
    check: Literal[CheckName.IMAGE] = CheckName.IMAGE
    search_scope: ImageSearchScope = ImageSearchScope.NONE
    images_checked: int = Field(default=0, ge=0)
    matches: list[ImageMatch] = Field(default_factory=list)


class ConversationSignal(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    code: str
    severity: Severity
    excerpt: str | None = Field(default=None, max_length=240)
    guidance_citation_id: str | None = None
    turn_id: str | None = None
    speaker: SpeakerRole = SpeakerRole.UNKNOWN
    context: str = "ASSERTED"  # ASSERTED / NEGATED / CAUTIONARY / QUESTION / HYPOTHETICAL
    detected_by: Literal["RULES", "MODEL", "RULES+MODEL", "STRUCTURED_INPUT"] = "RULES"
    legitimate_interpretation: str | None = Field(default=None, max_length=300)
    verification_recommendation: str | None = Field(default=None, max_length=300)


class ConversationResult(CheckResult):
    check: Literal[CheckName.CONVERSATION] = CheckName.CONVERSATION
    analyzer: str = "none"
    rules_status: AnalysisStepStatus = AnalysisStepStatus.NOT_REQUESTED
    model_status: AnalysisStepStatus = AnalysisStepStatus.NOT_REQUESTED
    model_id: str | None = None
    turns: list[ConversationTurn] = Field(default_factory=list)
    signals: list[ConversationSignal] = Field(default_factory=list)
