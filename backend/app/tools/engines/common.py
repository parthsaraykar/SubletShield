"""Shared helpers for verification engines."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.providers.base import ProviderError, SourceNotConfigured, SourceUnavailable
from app.schemas.enums import (
    CheckName,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
)
from app.schemas.evidence import Citation, EvidenceItem


@dataclass
class EngineContext:
    """Per-analysis context. `fixture` marks every produced evidence item as demonstration data."""

    fixture: bool
    now: datetime = field(default_factory=lambda: datetime.now(UTC))
    citations: dict[str, Citation] = field(default_factory=dict)

    def cite(self, citation: Citation | None) -> str | None:
        if citation is None:
            return None
        self.citations[citation.id] = citation
        return citation.id


class EvidenceBuilder:
    def __init__(self, check: CheckName, ctx: EngineContext):
        self.check = check
        self.ctx = ctx
        self.items: list[EvidenceItem] = []

    def add(self, claim: ClaimType, stance: EvidenceStance, relevance: EvidenceRelevance,
            quality: EvidenceQuality, summary: str, source_name: str, *,
            citation: Citation | None = None, data: dict[str, Any] | None = None) -> str:
        eid = f"{self.check.value.lower()}-{len(self.items) + 1}"
        self.items.append(EvidenceItem(
            id=eid, check=self.check, claim=claim, stance=stance, relevance=relevance, quality=quality,
            summary=summary[:600], source_name=source_name, citation_id=self.ctx.cite(citation),
            retrieved_at=self.ctx.now, data=data or {}, is_fixture=self.ctx.fixture,
        ))
        return eid


def availability_for_error(exc: Exception) -> tuple[EvidenceAvailability, str]:
    if isinstance(exc, SourceNotConfigured):
        return EvidenceAvailability.NOT_CONFIGURED, exc.public_message
    if isinstance(exc, SourceUnavailable):
        return EvidenceAvailability.SOURCE_UNAVAILABLE, exc.public_message
    if isinstance(exc, ProviderError):
        return EvidenceAvailability.SOURCE_ERROR, exc.public_message
    return EvidenceAvailability.SOURCE_ERROR, "The check could not be completed due to an internal error."
