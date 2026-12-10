"""Synthetic-scenario regression tests (fictional fixtures) and fixture/live isolation.
These verify pipeline behaviour on designed scenarios; they are NOT evidence of real-world accuracy."""
import pytest

from app.agents.pipeline import run_analysis
from app.providers.base import SourceFailed
from app.providers.fixtures import FixturePropertySource, load_scenarios
from app.providers.registry import fixture_providers, live_providers
from app.schemas.enums import AnalysisMode, CheckStatus, RiskVerdict
from app.schemas.listing import ListingInput
from app.schemas.report import DEMONSTRATION_NOTICE
from app.tools.address import normalize_address

SCENARIOS = load_scenarios()


@pytest.mark.parametrize("sid", sorted(SCENARIOS))
async def test_scenario_expected_outcome(sid):
    sc = SCENARIOS[sid]
    r = await run_analysis(sc.input, fixture_providers(sc), demo_scenario=sid, engine_timeout_s=0.3)
    assert r.verdict == sc.expected.verdict
    assert {c.check.value: c.status for c in r.checks.all()} == sc.expected.statuses
    assert r.mode == AnalysisMode.FIXTURE and r.demonstration_notice == DEMONSTRATION_NOTICE
    assert all(e.is_fixture for e in r.all_evidence())
    assert r.fired_rules and r.headline and r.explanation and r.limitations
    if r.verdict == RiskVerdict.CHECKS_PASSED:
        assert "not a guarantee" in r.explanation
    if r.verdict == RiskVerdict.LIKELY_SCAM:
        assert "not a finding that any person committed fraud" in r.explanation


def test_ui_visible_scenarios_cover_three_verdicts():
    visible = {s.expected.verdict for s in SCENARIOS.values() if s.ui_visible}
    assert visible == {RiskVerdict.CHECKS_PASSED, RiskVerdict.CAUTION, RiskVerdict.LIKELY_SCAM}


async def test_real_address_does_not_imply_legitimacy():
    r = await run_analysis(SCENARIOS["real_address_scam"].input, fixture_providers(SCENARIOS["real_address_scam"]),
                           demo_scenario="real_address_scam", engine_timeout_s=1)
    assert r.checks.property.status == CheckStatus.PASSED and r.verdict == RiskVerdict.LIKELY_SCAM


async def test_owner_impersonation_name_match_not_trusted():
    sc = SCENARIOS["owner_impersonation"]
    r = await run_analysis(sc.input, fixture_providers(sc), demo_scenario=sc.id, engine_timeout_s=1)
    assert r.checks.landlord.name_match.value == "MATCH"
    assert r.checks.landlord.status != CheckStatus.PASSED


async def test_failed_tools_never_pass():
    sc = SCENARIOS["tool_failure"]
    r = await run_analysis(sc.input, fixture_providers(sc), demo_scenario=sc.id, engine_timeout_s=0.3)
    for c in (r.checks.property, r.checks.rent, r.checks.image):
        assert c.status == CheckStatus.UNKNOWN and c.error
    assert r.verdict != RiskVerdict.CHECKS_PASSED
    assert r.completeness.unavailable_sources


async def test_fixture_source_refuses_foreign_address():
    src = FixturePropertySource(SCENARIOS["low_risk_verified"])
    with pytest.raises(SourceFailed):
        await src.lookup(normalize_address("1 Real Street, Boston, MA 02115"))


async def test_fixture_providers_require_explicit_scenario():
    sc = SCENARIOS["low_risk_verified"]
    with pytest.raises(ValueError, match="explicitly selected"):
        await run_analysis(sc.input, fixture_providers(sc), demo_scenario=None, engine_timeout_s=1)
    with pytest.raises(ValueError):
        await run_analysis(sc.input, live_providers(), demo_scenario=sc.id, engine_timeout_s=1)


async def test_live_mode_with_scenario_input_has_no_fixture_data_and_fails_closed():
    """The same 'perfect' inputs that pass in the demo can never pass in LIVE mode, because the record
    sources are not configured (fail closed)."""
    sc = SCENARIOS["low_risk_verified"]
    r = await run_analysis(sc.input, live_providers(), demo_scenario=None, engine_timeout_s=1)
    assert r.mode == AnalysisMode.LIVE and r.demonstration_notice is None
    assert not any(e.is_fixture for e in r.all_evidence())
    assert all(not c.is_fixture for c in r.citations)
    assert r.checks.property.status == CheckStatus.UNKNOWN
    assert r.verdict == RiskVerdict.CAUTION


async def test_live_mode_still_runs_local_conversation_analysis():
    text = "Please pay the deposit in Bitcoin before the tour."
    r = await run_analysis(ListingInput(messages_text=text, messages_source="LANDLORD_ONLY"),
                           live_providers(), demo_scenario=None, engine_timeout_s=1)
    assert r.checks.conversation.status == CheckStatus.HIGH_RISK
    assert r.verdict == RiskVerdict.LIKELY_SCAM
    # Same words from an unidentified speaker: high risk, but no direct indicator (attribution uncertain).
    r2 = await run_analysis(ListingInput(messages_text=text), live_providers(), demo_scenario=None, engine_timeout_s=1)
    assert r2.checks.conversation.status == CheckStatus.HIGH_RISK
    assert r2.verdict == RiskVerdict.CAUTION
