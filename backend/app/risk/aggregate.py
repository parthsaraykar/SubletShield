"""Evidence aggregation: criticality policy, contradiction detection and evidence completeness."""
from __future__ import annotations

from app.schemas.checks import CheckResult
from app.schemas.enums import (
    DETERMINATE_STATUSES,
    CheckName,
    CheckStatus,
    EvidenceAvailability,
    EvidenceRelevance,
    EvidenceStance,
    Severity,
)
from app.schemas.evidence import Contradiction
from app.schemas.report import Checks, EvidenceCompleteness

ALWAYS_CRITICAL = frozenset({CheckName.PROPERTY, CheckName.LANDLORD})
_UNAVAILABLE = {EvidenceAvailability.NOT_CONFIGURED, EvidenceAvailability.SOURCE_UNAVAILABLE,
                EvidenceAvailability.SOURCE_ERROR}


def is_critical(result: CheckResult) -> bool:
    """Property existence and landlord authorization are always critical. The conversation check is
    critical whenever it applies (i.e. the user has been in contact with the landlord): we cannot call a
    listing 'checks passed' while ignoring what the landlord has said. Rent and image checks are
    supporting checks: they can block CHECKS_PASSED (WARNING/HIGH_RISK) but UNKNOWN does not."""
    if result.check in ALWAYS_CRITICAL:
        return True
    return result.check == CheckName.CONVERSATION and result.status != CheckStatus.NOT_APPLICABLE


def mark_critical(checks: Checks) -> Checks:
    return Checks(**{name: getattr(checks, name).model_copy(update={"critical": is_critical(getattr(checks, name))})
                     for name in ("property", "landlord", "rent", "image", "conversation")})


def detect_contradictions(checks: Checks) -> list[Contradiction]:
    """A contradiction is DIRECT evidence that contradicts a claim (a listing claim vs a record or
    rule), or a claim with both direct supporting and direct contradicting evidence. Significance is
    taken from the severity of the indicator that cites the evidence."""
    out: list[Contradiction] = []
    for c in checks.all():
        sev_by_ev: dict[str, Severity] = {}
        for ind in c.indicators:
            for eid in ind.evidence_ids:
                sev_by_ev[eid] = ind.severity
        direct = [e for e in c.evidence if e.relevance == EvidenceRelevance.DIRECT]
        for e in direct:
            if e.stance != EvidenceStance.CONTRADICTS:
                continue
            supporting = [s.id for s in direct if s.claim == e.claim and s.stance == EvidenceStance.SUPPORTS]
            sev = sev_by_ev.get(e.id)
            out.append(Contradiction(
                id=f"contradiction-{len(out) + 1}", claim=e.claim,
                description=e.summary[:400] + (" (conflicts with supporting evidence)" if supporting else ""),
                significant=sev in (Severity.MODERATE, Severity.HIGH) or bool(supporting),
                evidence_ids=[e.id, *supporting]))
    return out


def completeness(checks: Checks) -> EvidenceCompleteness:
    results = checks.all()
    applicable = [r for r in results if r.status != CheckStatus.NOT_APPLICABLE]
    determined = [r for r in applicable if r.status in DETERMINATE_STATUSES]
    critical = [r for r in results if r.critical]
    missing: list[str] = []
    for r in results:
        if r.availability == EvidenceAvailability.MISSING_USER_INPUT or r.status == CheckStatus.UNKNOWN:
            missing.extend(m for m in r.missing_information if m not in missing)
    return EvidenceCompleteness(
        applicable_checks=len(applicable),
        determined_checks=len(determined),
        score=round(len(determined) / len(applicable), 2) if applicable else 0.0,
        critical_checks=[r.check for r in critical],
        critical_checks_unresolved=[r.check for r in critical if r.status != CheckStatus.PASSED],
        missing_user_inputs=missing,
        unavailable_sources=[f"{r.title}: {r.availability.value}" for r in results if r.availability in _UNAVAILABLE],
    )
