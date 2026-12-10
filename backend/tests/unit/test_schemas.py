"""Software-correctness tests for contract validation and evidentiary invariants."""
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.risk.aggregate import completeness
from app.schemas.checks import LandlordResult, PropertyResult
from app.schemas.enums import (
    AnalysisMode,
    CheckName,
    CheckStatus,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    RiskVerdict,
    Severity,
)
from app.schemas.evidence import RiskIndicator
from app.schemas.listing import ListingInput
from app.schemas.report import DEMONSTRATION_NOTICE, AnalysisReport, AnalysisRequest, InputSummary
from tests.helpers import checks, ev, make

P, L = CheckName.PROPERTY, CheckName.LANDLORD


# ---- ListingInput / AnalysisRequest -----------------------------------------------------------

def test_listing_minimal_and_strict():
    assert ListingInput(messages_text="hello").messages_text == "hello"
    with pytest.raises(ValidationError):
        ListingInput(messages_text="x", unexpected_field=1)
    for bad in [dict(zip_code="2115"), dict(advertised_rent_usd=-5), dict(advertised_rent_usd=0),
                dict(bedrooms=11), dict(messages_text="x" * 20_001), dict(listing_url="javascript:alert(1)")]:
        with pytest.raises(ValidationError):
            ListingInput(**bad)


def test_request_requires_exactly_one_of_demo_or_listing():
    AnalysisRequest(demo_scenario="low_risk_verified")
    AnalysisRequest(listing=ListingInput(address="1 Main St"))
    with pytest.raises(ValidationError, match="not both"):
        AnalysisRequest(demo_scenario="low_risk_verified", listing=ListingInput(address="9 Real St, 02115"))
    with pytest.raises(ValidationError):
        AnalysisRequest()
    with pytest.raises(ValidationError, match="at least one"):
        AnalysisRequest(listing=ListingInput(bedrooms=2))
    with pytest.raises(ValidationError):
        AnalysisRequest(demo_scenario="../etc/passwd")


# ---- CheckResult invariants ---------------------------------------------------------------------

def test_passed_requires_direct_supporting_evidence_for_own_claim():
    with pytest.raises(ValidationError, match="without direct supporting evidence"):
        PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t", summary="s")
    # indirect evidence is not enough
    with pytest.raises(ValidationError, match="without direct supporting evidence"):
        PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t", summary="s",
                       evidence=[ev(P, relevance=EvidenceRelevance.INDIRECT)])
    # evidence about a different claim (housing record) is not enough
    with pytest.raises(ValidationError, match="without direct supporting evidence"):
        PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t", summary="s",
                       evidence=[ev(P, claim=ClaimType.HOUSING_CONDITION_RECORD)])
    # wrong quality: a user attestation cannot prove a property exists
    with pytest.raises(ValidationError, match="without direct supporting evidence"):
        PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t", summary="s",
                       evidence=[ev(P, quality=EvidenceQuality.USER_ATTESTATION)])


def test_owner_name_match_alone_cannot_pass_landlord_check():
    name_match = ev(L, claim=ClaimType.ROLE_CONSISTENT_WITH_RECORDS, quality=EvidenceQuality.OFFICIAL_RECORD)
    with pytest.raises(ValidationError, match="AUTHORIZATION_INDEPENDENTLY_CONFIRMED"):
        LandlordResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t",
                       summary="s", evidence=[name_match])
    with pytest.raises(ValidationError):
        LandlordResult(status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.PARTIAL, title="t",
                       summary="s", identity_verified=True)


def test_passed_incompatible_with_direct_contradiction_or_moderate_indicator():
    sup, con = ev(P, eid="p-1"), ev(P, stance=EvidenceStance.CONTRADICTS, eid="p-2")
    with pytest.raises(ValidationError, match="contradicting"):
        PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t", summary="s",
                       evidence=[sup, con])
    with pytest.raises(ValidationError, match="MODERATE/HIGH"):
        PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t", summary="s",
                       evidence=[sup], indicators=[RiskIndicator(code="TEST_X", severity=Severity.MODERATE, description="d")])


def test_passed_requires_available_evidence_state():
    with pytest.raises(ValidationError, match="availability"):
        PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.SOURCE_ERROR, title="t",
                       summary="s", evidence=[ev(P)])


def test_status_severity_consistency_and_no_hidden_risk_in_unknown():
    with pytest.raises(ValidationError, match="HIGH indicator"):
        PropertyResult(status=CheckStatus.HIGH_RISK, availability=EvidenceAvailability.AVAILABLE, title="t", summary="s")
    with pytest.raises(ValidationError, match="must not hide"):
        PropertyResult(status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.PARTIAL, title="t", summary="s",
                       indicators=[RiskIndicator(code="TEST_X", severity=Severity.HIGH, description="d")])


def test_unknown_and_not_applicable_are_distinct():
    with pytest.raises(ValidationError, match="NOT_APPLICABLE"):
        PropertyResult(status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.DECLARED_NOT_APPLICABLE,
                       title="t", summary="s")
    with pytest.raises(ValidationError, match="NOT_APPLICABLE"):
        PropertyResult(status=CheckStatus.NOT_APPLICABLE, availability=EvidenceAvailability.MISSING_USER_INPUT,
                       title="t", summary="s")
    na = make(CheckName.IMAGE, CheckStatus.NOT_APPLICABLE)
    unk = make(CheckName.IMAGE, CheckStatus.UNKNOWN)
    assert na.applicable is False and unk.applicable is True


def test_indicator_must_reference_existing_evidence_of_same_check():
    with pytest.raises(ValidationError, match="unknown evidence"):
        PropertyResult(status=CheckStatus.WARNING, availability=EvidenceAvailability.AVAILABLE, title="t", summary="s",
                       indicators=[RiskIndicator(code="TEST_X", severity=Severity.MODERATE, description="d",
                                                 evidence_ids=["nope"])])
    with pytest.raises(ValidationError, match="belongs to"):
        PropertyResult(status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.PARTIAL, title="t", summary="s",
                       evidence=[ev(L)])


# ---- Report invariants --------------------------------------------------------------------------

def _report(**over):
    c = over.pop("checks", checks())
    base = dict(report_id="r", created_at=datetime.now(UTC), mode=AnalysisMode.LIVE, ruleset_version="t",
                verdict=RiskVerdict.CAUTION, headline="h", explanation="e", fired_rules=[], checks=c,
                contradictions=[], completeness=completeness(c), missing_information=[],
                questions_for_landlord=[], next_actions=[], limitations=[], citations=[],
                input_summary=InputSummary(address=None, advertised_rent_usd=None, rental_type="UNSPECIFIED",
                                           bedrooms=None, claimed_role="UNKNOWN", listing_url_host=None,
                                           conversation_provided=False, payment_requests_count=0))
    base.update(over)
    return AnalysisReport(**base)


def test_live_report_rejects_fixture_evidence():
    from app.risk.aggregate import mark_critical
    from app.schemas.report import Checks
    c = checks()
    fixture_prop = PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t",
                                  summary="s", evidence=[ev(P, fixture=True)])
    c = mark_critical(Checks(**{**{k: getattr(c, k) for k in ("landlord", "rent", "image", "conversation")},
                                "property": fixture_prop}))
    with pytest.raises(ValidationError, match="never appear in a LIVE"):
        _report(checks=c)


def test_fixture_report_requires_notice_and_scenario():
    with pytest.raises(ValidationError, match="demonstration notice"):
        _report(mode=AnalysisMode.FIXTURE, demo_scenario="x")
    with pytest.raises(ValidationError, match="LIVE reports cannot"):
        _report(demonstration_notice=DEMONSTRATION_NOTICE)


def test_checks_passed_report_invariants():
    _report(verdict=RiskVerdict.CHECKS_PASSED)  # all PASSED is fine
    with pytest.raises(ValidationError, match="critical"):
        _report(verdict=RiskVerdict.CHECKS_PASSED, checks=checks(landlord=CheckStatus.UNKNOWN))
    with pytest.raises(ValidationError, match="WARNING/HIGH_RISK"):
        _report(verdict=RiskVerdict.CHECKS_PASSED, checks=checks(rent=CheckStatus.WARNING))


def test_dangling_citation_rejected():
    from app.risk.aggregate import mark_critical
    from app.schemas.report import Checks
    c = checks()
    bad = PropertyResult(status=CheckStatus.PASSED, availability=EvidenceAvailability.AVAILABLE, title="t",
                         summary="s", evidence=[ev(P).model_copy(update={"citation_id": "missing_source"})])
    c = mark_critical(Checks(**{**{k: getattr(c, k) for k in ("landlord", "rent", "image", "conversation")},
                                "property": bad}))
    with pytest.raises(ValidationError, match="unresolved citation"):
        _report(checks=c)
