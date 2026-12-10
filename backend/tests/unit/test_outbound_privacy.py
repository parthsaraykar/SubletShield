"""Privacy: capture every outbound (mocked) AI request and assert synthetic identifiers never leave the backend.
Redaction is pattern-based and imperfect; these tests cover the identifier formats it is designed for."""
import json

import httpx

from app.providers.cloudflare import (
    CloudflareClient,
    CloudflareEmbeddingProvider,
    CloudflareTextGenerationProvider,
    CloudflareToolCallingProvider,
)
from app.providers.contextual import ModelContextualAnalyzer
from app.providers.http import AllowListedClient
from app.quota import InferenceBudget, InMemoryQuota
from app.schemas.enums import AttributionConfidence, SpeakerRole
from app.schemas.listing import ConversationTurn

SECRETS = ["jane.doe@example.com", "617-555-0142", "123-45-6789", "4111 1111 1111 1111", "@janedoe-12", "$JaneD",
           "021000021", "987654321012", "X1234567"]
SENSITIVE = ("Email jane.doe@example.com, call 617-555-0142, SSN 123-45-6789, card 4111 1111 1111 1111, Venmo "
             "@janedoe-12, Cash App $JaneD, routing number 021000021, account number 987654321012, passport X1234567")


def setup(responses):
    captured = []

    def h(req):
        captured.append(req.content.decode())
        return httpx.Response(200, json={"result": responses.pop(0), "success": True})
    c = CloudflareClient("a", "t", AllowListedClient(transport=httpx.MockTransport(h), retries=0, retry_on_429=False))
    b = InferenceBudget(enabled=True, backend=InMemoryQuota(), strict=True, daily_limit=1e6, per_analysis_limit=1e6,
                        max_concurrency=2)
    return c, b, b.new_analysis(), captured


def assert_clean(captured):
    blob = "\n".join(captured)
    assert blob, "no request captured"
    for s in SECRETS:
        assert s not in blob, s


async def test_conversation_turns_are_redacted():
    c, b, a, cap = setup([{"response": json.dumps({"findings": []})}])
    turns = [ConversationTurn(id="t1", speaker=SpeakerRole.LANDLORD, content=SENSITIVE, source_ref="x",
                              attribution_confidence=AttributionConfidence.HIGH, attribution_basis="t")]
    await ModelContextualAnalyzer(CloudflareTextGenerationProvider(c, b, a)).analyze(turns)
    assert_clean(cap)


async def test_nested_payload_fields_tool_args_and_embeddings_are_redacted():
    c, b, a, cap = setup([{"response": "ok"}, {"tool_calls": []}, {"data": [[0.0] * 384], "pooling": "mean"}])
    nested_user = json.dumps({"checks": [{"summary": SENSITIVE, "evidence": [{"summary": SENSITIVE}]}],
                              "extracted_fields": {"landlord_contact": SENSITIVE}})
    await CloudflareTextGenerationProvider(c, b, a).generate(SENSITIVE, nested_user, max_tokens=10)
    await CloudflareToolCallingProvider(c, b, a).choose_tools(
        "s", "u", [{"name": "t", "description": SENSITIVE, "parameters": {"type": "object",
                                                                          "properties": {"x": {"description": SENSITIVE}}}}],
        max_tokens=10)
    await CloudflareEmbeddingProvider(c, b, a).embed([SENSITIVE])
    assert len(cap) == 3
    assert_clean(cap)


async def test_explanation_context_is_redacted():
    from app.agents import explainer
    from app.agents.pipeline import ProviderSet, run_analysis
    from app.providers.fixtures import load_scenarios
    from app.providers.registry import fixture_providers

    c, b, a, cap = setup([{"response": json.dumps({"paragraphs": [{"text": "x", "evidence_ids": ["none"]}]})}])
    sc = load_scenarios()["high_risk_payment_scam"]
    inp = sc.input.model_copy(update={"messages_text": sc.input.messages_text + " " + SENSITIVE})
    sc2 = sc.model_copy(update={"input": inp})
    ps = ProviderSet(**{**fixture_providers(sc2).__dict__, "text_provider": CloudflareTextGenerationProvider(c, b, a),
                        "explanation_mode": "experimental_freeform"})
    await run_analysis(inp, ps, demo_scenario=sc.id, engine_timeout_s=2)
    assert_clean(cap)
    _ = explainer
