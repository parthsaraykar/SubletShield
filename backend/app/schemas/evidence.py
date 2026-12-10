"""Evidence architecture.

Every claim a check makes must be traceable to EvidenceItems. Each item records, independently:
  * which claim it bears on (ClaimType)
  * stance        (SUPPORTS / CONTRADICTS / NEUTRAL)
  * relevance     (DIRECT / INDIRECT / CONTEXTUAL)
  * quality       (OFFICIAL_RECORD, PUBLISHED_BENCHMARK, ..., MODEL_INFERENCE)
  * provenance    (source name, citation URL, retrieval time)
  * is_fixture    (True for demonstration data — never allowed in LIVE reports)
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.enums import (
    CheckName,
    ClaimType,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    Severity,
)


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,80}$")
    check: CheckName
    claim: ClaimType
    stance: EvidenceStance
    relevance: EvidenceRelevance
    quality: EvidenceQuality
    summary: str = Field(max_length=600)
    source_name: str = Field(max_length=200)
    citation_id: str | None = Field(default=None, description="Key into AnalysisReport.citations.")
    retrieved_at: datetime | None = None
    data: dict[str, Any] = Field(default_factory=dict, description="Small structured excerpt.")
    is_fixture: bool = False


class RiskIndicator(BaseModel):
    """A specific warning sign found by a check. `direct_scam_indicator` marks behaviours that
    authoritative guidance treats as hallmarks of rental scams (e.g. gift-card payment requests)."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    code: str = Field(pattern=r"^[A-Z0-9_]{2,60}$")
    severity: Severity
    description: str = Field(max_length=400)
    direct_scam_indicator: bool = False
    evidence_ids: list[str] = Field(default_factory=list)
    basis: list[str] = Field(default_factory=list, description=(
        "Identifiers of the underlying observations (e.g. 'turn:t3', 'payment_request:0', 'benchmark:hud', "
        "'image_search'). Rules that require several independent findings use these to avoid counting the "
        "same or correlated observations twice."))
    counts_for_escalation: bool = Field(default=True, description=(
        "False for indicators whose attribution is uncertain or that come only from a model observation; such "
        "indicators still affect the check status but never count towards LIKELY_SCAM escalation rules."))


class Contradiction(BaseModel):
    """Two pieces of evidence (or a claim and a record) that disagree."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str
    claim: ClaimType
    description: str = Field(max_length=400)
    significant: bool
    resolved: bool = False
    evidence_ids: list[str]


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)

    id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,80}$")
    title: str = Field(max_length=300)
    publisher: str = Field(max_length=200)
    url: str | None = Field(default=None, max_length=2048)
    accessed: str | None = Field(default=None, description="ISO date the source was accessed/verified.")
    is_fixture: bool = False
