"""Validator V2 typed contracts (docs/VALIDATOR_V2_ARCHITECTURE.md).

The generator returns a StructuredAnswer of segments. The displayed answer is rendered ONLY from segments that were
independently re-split into atomic claims and verified; nothing outside the segments is ever shown.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ClaimType = Literal[
    "FACT", "NUMERIC", "LEGAL", "INTERPRETATION", "USER_REPORTED", "RECOMMENDATION", "QUESTION", "CONVERSATIONAL"
]
Scope = Literal["GENERAL_GUIDANCE", "LISTING_SPECIFIC", "USER_REPORT"]
Label = Literal["ENTAILED", "CONTRADICTED", "NOT_SUPPORTED", "UNCERTAIN", "IMPERMISSIBLE"]
Status = Literal["VERIFIED", "REVISION_REQUIRED", "PARTIALLY_SUPPORTED", "REJECTED", "VERIFICATION_UNAVAILABLE"]


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class Evidence(_M):
    """A piece of evidence the answer may cite. GUIDANCE = retrieved authoritative passage (general consumer
    guidance; never evidence about a specific listing). USER_REPORT = fact from the client-supplied report context
    (unauthenticated: may only be restated with attribution, never as independently verified fact)."""

    id: str = Field(pattern=r"^(E|R)\d{1,2}$")
    kind: Literal["GUIDANCE", "USER_REPORT"]
    title: str
    publisher: str
    url: str | None = None
    text: str


class Segment(_M):
    id: str = Field(pattern=r"^s\d{1,2}$")
    text: str = Field(min_length=1, max_length=600)
    claim_type: ClaimType
    scope: Scope
    evidence_ids: list[str] = Field(default_factory=list, max_length=6)


class StructuredAnswer(_M):
    segments: list[Segment] = Field(min_length=1, max_length=10)
    follow_up_questions: list[str] = Field(default_factory=list, max_length=3)


class Claim(_M):
    """One atomic, independently verified proposition (a sentence of a segment). Types are RE-DERIVED
    deterministically; the generator's declared type is kept only for the record."""

    id: str
    segment_id: str
    text: str
    declared_type: ClaimType
    scope: Scope
    evidence_ids: list[str]
    material: bool  # must be verified before publication
    features: list[str] = Field(default_factory=list)  # NUMERIC, MONEY, PERCENT, LEGAL, LISTING_SPECIFIC, ...


class Violation(_M):
    claim_id: str | None
    layer: Literal["STRUCTURE", "DETERMINISTIC", "SAFETY", "SEMANTIC"]
    code: str
    detail: str = Field(max_length=240)
    hard: bool = True


class ClaimVerdict(_M):
    claim_id: str
    label: Label
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    supporting_excerpt: str = ""
    rationale: str = Field(default="", max_length=300)
    scope_consistent: bool = False
    qualification_preserved: bool = False
    safety_category: str = "NONE"
    permissible: bool = True


class ValidationResult(_M):
    """Counts are diagnostic, NOT calibrated probabilities of correctness."""

    status: Status
    claims_detected: int
    claims_material: int
    claims_checked: int
    supported: int
    contradicted: int
    unsupported: int
    uncertain: int
    impermissible: int = 0
    deterministic_violations: int
    safety_violations: int
    verification_complete: bool
    violations: list[Violation] = Field(default_factory=list)
    verdicts: list[ClaimVerdict] = Field(default_factory=list)
