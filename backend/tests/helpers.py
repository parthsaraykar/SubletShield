"""Builders for minimal *valid* check results, used by risk-engine and invariant tests."""
from __future__ import annotations

from app.providers.base import ContextualAnalysis
from app.schemas.checks import (
    PASSING_QUALITIES,
    PRIMARY_CLAIM,
    REQUIRED_PASSING_QUALITIES,
    ConversationResult,
    ImageResult,
    LandlordResult,
    PropertyResult,
    RentResult,
)
from app.schemas.enums import (
    CheckName,
    CheckStatus,
    EvidenceAvailability,
    EvidenceRelevance,
    EvidenceStance,
    Severity,
)
from app.schemas.evidence import EvidenceItem, RiskIndicator
from app.schemas.report import Checks

CLS = {CheckName.PROPERTY: PropertyResult, CheckName.LANDLORD: LandlordResult, CheckName.RENT: RentResult,
       CheckName.IMAGE: ImageResult, CheckName.CONVERSATION: ConversationResult}


def ev(check: CheckName, stance=EvidenceStance.SUPPORTS, relevance=EvidenceRelevance.DIRECT, quality=None,
       claim=None, eid=None, fixture=False) -> EvidenceItem:
    return EvidenceItem(id=eid or f"{check.value.lower()}-1", check=check, claim=claim or PRIMARY_CLAIM[check],
                        stance=stance, relevance=relevance,
                        quality=quality or sorted(PASSING_QUALITIES[check])[0], summary="test evidence",
                        source_name="test", is_fixture=fixture)


def make(check: CheckName, status: CheckStatus, *, direct_indicator: bool = False, fixture: bool = False):
    cls = CLS[check]
    base = dict(title=check.value.title(), summary="test")
    if status == CheckStatus.PASSED:
        quals = sorted(REQUIRED_PASSING_QUALITIES.get(check, frozenset())) or [None]
        evidence = [ev(check, quality=q, eid=f"{check.value.lower()}-p{i}", fixture=fixture)
                    for i, q in enumerate(quals)]
        return cls(status=status, availability=EvidenceAvailability.AVAILABLE, evidence=evidence, **base)
    if status in (CheckStatus.WARNING, CheckStatus.HIGH_RISK):
        e = ev(check, stance=EvidenceStance.CONTRADICTS, fixture=fixture)
        sev = Severity.HIGH if status == CheckStatus.HIGH_RISK else Severity.MODERATE
        return cls(status=status, availability=EvidenceAvailability.AVAILABLE, evidence=[e],
                   indicators=[RiskIndicator(code="TEST_SIGNAL", severity=sev, description="t",
                                             direct_scam_indicator=direct_indicator, evidence_ids=[e.id])], **base)
    if status == CheckStatus.UNKNOWN:
        return cls(status=status, availability=EvidenceAvailability.MISSING_USER_INPUT,
                   missing_information=[f"{check.value} input"], **base)
    return cls(status=status, availability=EvidenceAvailability.DECLARED_NOT_APPLICABLE, **base)


def checks(**statuses: CheckStatus) -> Checks:
    """checks(property=PASSED, ...) — unspecified checks default to PASSED."""
    from app.risk.aggregate import mark_critical

    built = {name: make(CheckName(name.upper()), statuses.get(name, CheckStatus.PASSED))
             for name in ("property", "landlord", "rent", "image", "conversation")}
    return mark_critical(Checks(**built))


class StubAnalyzer:
    """Test double for ContextualConversationAnalyzer (mocked — not a model)."""

    name = "test:stub-analyzer"

    def __init__(self, findings=None, exc: Exception | None = None):
        self.findings, self.exc = findings or [], exc

    async def analyze(self, turns):
        if self.exc:
            raise self.exc
        return ContextualAnalysis(findings=self.findings, model_id="test:stub")
