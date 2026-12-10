"""SW: LangGraph workflow routing/trace/bounds and grounded-explanation validation (mocked model)."""
import json

import pytest
from langgraph.errors import GraphRecursionError

from app.agents import explainer
from app.agents.pipeline import ProviderSet, run_analysis
from app.providers.base import ModelUsage, TextGeneration
from app.providers.fixtures import load_scenarios
from app.providers.registry import fixture_providers, live_providers
from app.schemas.enums import AnalysisMode, CheckStatus, RiskVerdict
from app.schemas.listing import ListingInput

SC = load_scenarios()


async def test_conditional_routing_and_trace():
    secret = "My SSN is 123-45-6789 please send gift cards"
    r = await run_analysis(ListingInput(address="1 Example St, Boston, MA 02115", messages_text=secret),
                           live_providers(), demo_scenario=None, engine_timeout_s=1)
    nodes = [t.node for t in r.execution_trace]
    assert nodes[:4] == ["validate_submission", "extract", "validate_extraction", "plan_investigation"]
    assert "check_conversation" in nodes and "check_rent" not in nodes  # no rent given -> not routed
    assert nodes[-1] == "finalize" and "aggregate" in nodes
    agg = next(t for t in r.execution_trace if t.node == "aggregate")
    assert "rent" in agg.detail  # skipped check filled by the engine's missing-input path
    assert r.checks.rent.status == CheckStatus.UNKNOWN
    blob = json.dumps([t.model_dump() for t in r.execution_trace])
    assert "123-45-6789" not in blob and "gift cards" not in blob  # no user text in the trace


async def test_graph_step_bound():
    with pytest.raises(GraphRecursionError):
        await run_analysis(SC["low_risk_verified"].input, fixture_providers(SC["low_risk_verified"]),
                           demo_scenario="low_risk_verified", engine_timeout_s=1, max_steps=3)


async def test_tool_error_recovery_marks_failed_step():
    class Boom:
        name = "boom"

        async def lookup(self, address):
            raise RuntimeError("unexpected")
    base = live_providers()
    providers = ProviderSet(mode=AnalysisMode.LIVE, property_source=Boom(), rent_source=base.rent_source,
                            image_source=base.image_source, auth_source=base.auth_source,
                            conversation_analyzer=base.conversation_analyzer)
    r = await run_analysis(ListingInput(address="1 Example St, Boston, MA 02115"), providers, demo_scenario=None,
                           engine_timeout_s=1)
    assert r.checks.property.status == CheckStatus.UNKNOWN and r.verdict != RiskVerdict.CHECKS_PASSED
    assert r.checks.property.error  # engine caught it; trace shows a completed node with UNKNOWN status


class FakeText:
    model_id = "test:text"

    def __init__(self, out):
        self.out = out

    async def generate(self, system, user, *, max_tokens, json_schema=None):
        return TextGeneration(text=self.out if isinstance(self.out, str) else json.dumps(self.out),
                              usage=ModelUsage("test:text", 1, 1))


async def _rep(provider, mode="experimental_freeform"):
    sc = SC["high_risk_payment_scam"]
    ps = fixture_providers(sc)
    ps = ProviderSet(**{**ps.__dict__, "text_provider": provider, "explanation_mode": mode})
    return await run_analysis(sc.input, ps, demo_scenario=sc.id, engine_timeout_s=1)


async def test_valid_model_explanation_is_used_and_verdict_unchanged():
    out = {"paragraphs": [{"text": "The messages ask for payment with gift cards before any viewing.",
                           "evidence_ids": ["conversation-1"]}]}
    r = await _rep(FakeText(out))
    assert r.explanation_source.startswith("EXPERIMENTAL_MODEL:test:text") and r.verdict == RiskVerdict.LIKELY_SCAM


async def test_template_is_default_even_with_a_provider():
    r = await _rep(FakeText({"paragraphs": [{"text": "x", "evidence_ids": ["conversation-1"]}]}), mode="template")
    assert r.explanation_source == "TEMPLATE"


async def test_constrained_selection_uses_only_deterministic_sentences():
    r = await _rep(FakeText({"fact_ids": ["R0", "C_CONVERSATION", "F0"]}), mode="constrained_selection")
    assert r.explanation_source.startswith("MODEL_SELECTED_FACTS")
    assert r.explanation.startswith("This listing shows warning signs")  # verdict fact forced first
    bad = await _rep(FakeText({"fact_ids": ["INVENTED"]}), mode="constrained_selection")
    assert bad.explanation_source.startswith("TEMPLATE")


@pytest.mark.parametrize("out", [
    {"paragraphs": [{"text": "Rent issue.", "evidence_ids": ["invented-99"]}]},                    # unknown id
    {"paragraphs": [{"text": "This listing is safe to rent.", "evidence_ids": ["conversation-1"]}]},  # guarantee
    {"paragraphs": [{"text": "The owner is a scammer.", "evidence_ids": ["conversation-1"]}]},      # accusation
    {"paragraphs": [{"text": "Rent is $999 per month.", "evidence_ids": ["rent-1"]}]},             # invented price
    {"paragraphs": [{"text": "No ids here.", "evidence_ids": []}]},
    "not json at all",
])
async def test_invalid_model_explanations_fall_back_to_template(out):
    r = await _rep(FakeText(out))
    assert r.explanation_source.startswith("TEMPLATE") and r.verdict == RiskVerdict.LIKELY_SCAM


def test_validate_rejects_scam_claim_on_checks_passed():
    t = json.dumps({"paragraphs": [{"text": "This is likely a scam.", "evidence_ids": ["a"]}]})
    assert explainer.validate(t, {"a"}, "", RiskVerdict.CHECKS_PASSED) is None
