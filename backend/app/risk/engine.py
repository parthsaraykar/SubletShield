"""Deterministic, versioned risk decision rules.

The verdict is computed only from typed check results — never from free text or a model. Every rule
that matches is recorded (`fired_rules`) so the verdict is fully explainable; the final verdict is the
most severe effect among fired rules. There are no probabilities.

Ruleset (RULESET_VERSION below). Evaluation order does not matter; severity order does.
  LS-1  Any direct scam indicator (e.g. gift-card / crypto / wire payment, money before viewing,
        keys by mail)                                                       -> LIKELY_SCAM
  LS-2  Two or more HIGH_RISK checks whose HIGH findings rest on separate observations
        (indicator `basis` sets are disjoint)                               -> LIKELY_SCAM
  LS-3  Photos reused at another address (image HIGH_RISK) together with another WARNING/HIGH_RISK
        check based on separate observations                                -> LIKELY_SCAM
p2.0 change (external review): LS-2/LS-3 no longer treat checks as independent merely because they belong to
different engines; they compare the underlying observation identifiers. Direct indicators are narrower: plain bank
transfers, remote landlords and mailed keys are only escalated in combination with payment/no-viewing context, and
only for messages attributed to the landlord.
  CA-1  Any check HIGH_RISK                                                 -> CAUTION
        (e.g. very low rent alone is never enough for LIKELY_SCAM)
  CA-2  Any check WARNING                                                   -> CAUTION
  CA-3  Any significant unresolved contradiction                            -> CAUTION
  CA-4  Any critical check not PASSED (UNKNOWN = not verified)              -> CAUTION
  CA-5  Evidence completeness below MIN_COMPLETENESS                        -> CAUTION
  CP-1  No rule above fired                                                 -> CHECKS_PASSED
CHECKS_PASSED therefore requires: every critical check PASSED with direct evidence, no WARNING or
HIGH_RISK anywhere, no direct scam indicator, no significant contradiction and adequate coverage.
High completeness can never compensate for a failed critical check (CA-4 is independent of CA-5).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.schemas.enums import CheckName, CheckStatus, RiskVerdict
from app.schemas.evidence import Contradiction
from app.schemas.report import Checks, EvidenceCompleteness, FiredRule

RULESET_VERSION = "2026.12-p2.2"  # p2.2: bank-credential requests are a direct indicator (dev eval finding)
MIN_COMPLETENESS = 0.6
_ORDER = {RiskVerdict.CHECKS_PASSED: 0, RiskVerdict.CAUTION: 1, RiskVerdict.LIKELY_SCAM: 2}


@dataclass(frozen=True)
class RiskInputs:
    checks: Checks
    contradictions: list[Contradiction]
    completeness: EvidenceCompleteness


@dataclass(frozen=True)
class Rule:
    id: str
    effect: RiskVerdict
    description: str
    predicate: Callable[[RiskInputs], bool]


def _statuses(x: RiskInputs) -> list[CheckStatus]:
    return [c.status for c in x.checks.all()]


def _basis(c, min_rank: int) -> set[str]:
    rank = {"LOW": 1, "MODERATE": 2, "HIGH": 3}
    out: set[str] = set()
    for i in c.indicators:
        if rank[i.severity.value] >= min_rank and i.counts_for_escalation:
            out |= set(i.basis) or {f"check:{c.check.value}"}
    return out


def _independent_high_pair(x: RiskInputs) -> bool:
    # Only indicators that count for escalation (trusted attribution, not model-only) contribute.
    highs = [b for c in x.checks.all() if c.status == CheckStatus.HIGH_RISK and (b := _basis(c, 3))]
    return any(a.isdisjoint(b) for i, a in enumerate(highs) for b in highs[i + 1:])


def _image_plus_independent_concern(x: RiskInputs) -> bool:
    img = x.checks.image
    if img.status != CheckStatus.HIGH_RISK:
        return False
    ib = _basis(img, 3)
    return bool(ib) and any(c.status in (CheckStatus.WARNING, CheckStatus.HIGH_RISK) and _basis(c, 2)
                            and _basis(c, 2).isdisjoint(ib)
               for c in x.checks.all() if c.check != CheckName.IMAGE)


RULES: tuple[Rule, ...] = (
    Rule("LS-1", RiskVerdict.LIKELY_SCAM, "A direct scam indicator was found (for example a request for gift "
         "cards, cryptocurrency, wire transfer, money before viewing, or keys by mail).",
         lambda x: any(i.direct_scam_indicator for c in x.checks.all() for i in c.indicators)),
    Rule("LS-2", RiskVerdict.LIKELY_SCAM, "Two or more checks found high-risk results based on separate "
         "observations.", _independent_high_pair),
    Rule("LS-3", RiskVerdict.LIKELY_SCAM, "Listing photos appear with a different address, and a separate "
         "observation in another check also raised a concern.", _image_plus_independent_concern),
    Rule("CA-1", RiskVerdict.CAUTION, "At least one check found a high-risk result.",
         lambda x: CheckStatus.HIGH_RISK in _statuses(x)),
    Rule("CA-2", RiskVerdict.CAUTION, "At least one check raised a warning.",
         lambda x: CheckStatus.WARNING in _statuses(x)),
    Rule("CA-3", RiskVerdict.CAUTION, "Some evidence contradicts the listing's claims.",
         lambda x: any(c.significant and not c.resolved for c in x.contradictions)),
    Rule("CA-4", RiskVerdict.CAUTION, "A critical check (property, landlord authorization, or conversation) "
         "could not be verified.",
         lambda x: bool(x.completeness.critical_checks_unresolved)),
    Rule("CA-5", RiskVerdict.CAUTION, f"Too few checks could be completed (below {MIN_COMPLETENESS:.0%} of "
         "applicable checks).",
         lambda x: x.completeness.score < MIN_COMPLETENESS),
)
_PASS_RULE = FiredRule(id="CP-1", effect=RiskVerdict.CHECKS_PASSED,
                       description="All critical checks passed with direct evidence and no warning signs were "
                                   "found by the checks that ran.")


def assess(inputs: RiskInputs) -> tuple[RiskVerdict, list[FiredRule]]:
    fired = [FiredRule(id=r.id, effect=r.effect, description=r.description) for r in RULES if r.predicate(inputs)]
    if not fired:
        return RiskVerdict.CHECKS_PASSED, [_PASS_RULE]
    verdict = max((f.effect for f in fired), key=_ORDER.__getitem__)
    return verdict, fired
