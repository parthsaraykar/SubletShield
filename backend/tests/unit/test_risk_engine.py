"""Risk engine: table-driven rules plus property-based invariants over all status combinations.
Software-correctness tests — they say nothing about real-world scam-detection accuracy."""
import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.risk.aggregate import completeness, detect_contradictions, mark_critical
from app.risk.engine import MIN_COMPLETENESS, RiskInputs, assess
from app.schemas.enums import CheckName, CheckStatus, RiskVerdict
from app.schemas.report import Checks
from tests.helpers import checks, make

S = CheckStatus
NAMES = ("property", "landlord", "rent", "image", "conversation")


def verdict_of(c: Checks):
    return assess(RiskInputs(checks=c, contradictions=detect_contradictions(c), completeness=completeness(c)))


def test_all_passed_gives_checks_passed_with_cp1():
    v, fired = verdict_of(checks())
    assert v == RiskVerdict.CHECKS_PASSED and [f.id for f in fired] == ["CP-1"]


@pytest.mark.parametrize("override,expected,rule", [
    (dict(rent=S.HIGH_RISK), RiskVerdict.CAUTION, "CA-1"),  # very low rent alone is never LIKELY_SCAM
    (dict(rent=S.HIGH_RISK, image=S.HIGH_RISK), RiskVerdict.LIKELY_SCAM, "LS-2"),
    (dict(image=S.HIGH_RISK, landlord=S.WARNING), RiskVerdict.LIKELY_SCAM, "LS-3"),
    (dict(image=S.HIGH_RISK), RiskVerdict.CAUTION, "CA-1"),
    (dict(landlord=S.WARNING), RiskVerdict.CAUTION, "CA-2"),
    (dict(landlord=S.UNKNOWN), RiskVerdict.CAUTION, "CA-4"),
    (dict(property=S.UNKNOWN), RiskVerdict.CAUTION, "CA-4"),
    (dict(conversation=S.UNKNOWN), RiskVerdict.CAUTION, "CA-4"),
    (dict(rent=S.UNKNOWN, image=S.UNKNOWN), RiskVerdict.CHECKS_PASSED, "CP-1"),  # supporting checks only
])
def test_rule_table(override, expected, rule):
    v, fired = verdict_of(checks(**override))
    assert v == expected
    assert rule in [f.id for f in fired]


def test_direct_scam_indicator_alone_is_likely_scam():
    c = checks()
    conv = make(CheckName.CONVERSATION, S.HIGH_RISK, direct_indicator=True)
    c = mark_critical(Checks(**{**{k: getattr(c, k) for k in NAMES if k != "conversation"}, "conversation": conv}))
    v, fired = verdict_of(c)
    assert v == RiskVerdict.LIKELY_SCAM and "LS-1" in [f.id for f in fired]


def test_high_completeness_cannot_compensate_for_unverified_authorization():
    c = checks(landlord=S.UNKNOWN)
    comp = completeness(c)
    assert comp.score == 0.8 and comp.score >= MIN_COMPLETENESS  # coverage is high...
    v, _ = verdict_of(c)
    assert v == RiskVerdict.CAUTION  # ...but the critical check still blocks CHECKS_PASSED


def test_conversation_not_critical_only_when_explicitly_not_applicable():
    c = checks(conversation=S.NOT_APPLICABLE)
    assert not c.conversation.critical
    assert verdict_of(c)[0] == RiskVerdict.CHECKS_PASSED
    assert checks(conversation=S.UNKNOWN).conversation.critical


def test_completeness_denominator_excludes_only_declared_not_applicable():
    c = checks(rent=S.UNKNOWN, image=S.NOT_APPLICABLE)
    comp = completeness(c)
    assert (comp.applicable_checks, comp.determined_checks, comp.score) == (4, 3, 0.75)
    # Missing inputs (UNKNOWN) stay in the denominator: omitting everything gives a low score, not a high one.
    c2 = checks(**{n: S.UNKNOWN for n in NAMES})
    assert completeness(c2).score == 0.0 and completeness(c2).applicable_checks == 5


ALL = [S.PASSED, S.WARNING, S.HIGH_RISK, S.UNKNOWN, S.NOT_APPLICABLE]


# Property and landlord engines never emit NOT_APPLICABLE, so those combinations are excluded: 4*4*5*5*5 = 2000.
REACHABLE = [c for c in itertools.product(ALL, repeat=5) if S.NOT_APPLICABLE not in c[:2]]


@pytest.mark.parametrize("combo", REACHABLE)
def test_exhaustive_status_combinations_invariants(combo):
    """All 2000 reachable status combinations: CHECKS_PASSED only when every critical check PASSED and nothing
    is WARNING/HIGH_RISK; LIKELY_SCAM never from rent alone; verdict deterministic."""
    st_map = dict(zip(NAMES, combo, strict=True))
    c = checks(**st_map)
    v, fired = verdict_of(c)
    assert v == verdict_of(c)[0]  # deterministic
    statuses = list(combo)
    if v == RiskVerdict.CHECKS_PASSED:
        assert all(x.status == S.PASSED for x in c.all() if x.critical)
        assert S.WARNING not in statuses and S.HIGH_RISK not in statuses
        assert completeness(c).score >= MIN_COMPLETENESS
    if S.HIGH_RISK in statuses or S.WARNING in statuses or st_map["property"] != S.PASSED \
            or st_map["landlord"] != S.PASSED:
        assert v != RiskVerdict.CHECKS_PASSED  # false-reassurance guard
    risky = [n for n, s in st_map.items() if s in (S.WARNING, S.HIGH_RISK)]
    if risky == ["rent"]:
        assert v == RiskVerdict.CAUTION  # price alone never LIKELY_SCAM


@given(st.lists(st.sampled_from([S.PASSED, S.UNKNOWN, S.NOT_APPLICABLE]), min_size=3, max_size=3))
def test_unknowns_never_become_passed(supporting):
    c = checks(property=S.PASSED, landlord=S.UNKNOWN, rent=supporting[0], image=supporting[1],
               conversation=supporting[2])
    assert verdict_of(c)[0] != RiskVerdict.CHECKS_PASSED
