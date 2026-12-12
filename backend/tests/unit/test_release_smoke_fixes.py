"""Regression tests for the defects found by the real release smoke test (docs/progress/RELEASE_FIXES.md §6, M45).
R-1 complete feedback before the single revision; R-2 generation token budget; R-3 truncation reported as such.
Engineering behaviour only (mocked models); not evidence of answer quality."""

import pytest

from app.agents.assistant import AssistantRequest, answer_question
from app.agents.guidance_graph import GEN_MAX_TOKENS
from app.agents.validation.decision import validate
from app.agents.validation.schemas import Evidence, StructuredAnswer
from app.agents.validation.semantic import VerificationUnavailable
from app.providers.base import SourceFailed
from app.providers.cloudflare import _extract_text
from tests.unit.test_assistant import ROUTE, Retr, Tools
from tests.unit.v2_mocks import MockVerifier, SeqText, ans, seg

EV = {"E1": Evidence(id="E1", kind="GUIDANCE", title="FTC", publisher="FTC",
                     text="Scammers ask for a deposit before you see the place. See the unit before you pay.")}
UNSAFE = "If you do decide to pay a deposit, make sure you have a written lease."  # real smoke draft (d-q1 s4)
CLEAN = "The assessment record lists the owner's name and contact information."  # real smoke draft (d-q2 s2)


def draft():
    return StructuredAnswer.model_validate(ans(seg(UNSAFE, t="RECOMMENDATION", sid="s1"), seg(CLEAN, sid="s2")))


async def test_r1_default_path_unchanged_no_verifier_call_on_rejected_draft():
    v = MockVerifier(labels={"s2.1": "NOT_SUPPORTED"})
    r = await validate(draft(), EV, report_verdict=None, verifier=v, mode="H")
    assert r.status == "REJECTED" and r.safety_violations >= 1 and not v.calls  # frozen-benchmark behaviour


async def test_r1_first_pass_verifies_clean_claims_and_status_stays_rejected():
    v = MockVerifier(labels={"s2.1": "NOT_SUPPORTED"})
    r = await validate(draft(), EV, report_verdict=None, verifier=v, mode="H", verify_despite_violations=True)
    assert r.status == "REJECTED"  # a safety violation can never be outweighed
    codes = {(x.claim_id, x.code) for x in r.violations}
    assert ("s2.1", "NOT_SUPPORTED") in codes and any(c == "PAYMENT_INSTRUCTION" for _, c in codes)
    assert len(v.calls) == 1 and "s1.1" not in v.calls[0] and "s2.1" in v.calls[0]  # blocked claim not sent


async def test_r1_verifier_outage_in_feedback_mode_keeps_rejected_not_unavailable():
    v = MockVerifier(exc=VerificationUnavailable("timeout"))
    r = await validate(draft(), EV, report_verdict=None, verifier=v, mode="H", verify_despite_violations=True)
    assert r.status == "REJECTED" and r.verification_complete


async def test_r1_structural_violation_still_skips_verifier():
    many = StructuredAnswer.model_validate(ans(*[seg(f"Fact number {i} about deposits.", sid=f"s{i}")
                                                 for i in range(1, 11)]))
    v = MockVerifier()
    r = await validate(many, EV, report_verdict=None, verifier=v, mode="H", verify_despite_violations=True)
    if any(x.code == "TOO_MANY_CLAIMS" for x in r.violations):
        assert not v.calls and r.status == "REJECTED"


async def test_r1_revision_receives_semantic_problems_and_safe_revision_can_publish():
    fixed = ans(seg("If you can, look at the property before you sign or pay.", sid="s1"))  # publishes (test_release_fixes)
    gen = SeqText(ans(seg(UNSAFE, t="RECOMMENDATION", sid="s1"), seg(CLEAN, sid="s2")), fixed)
    a = await answer_question(AssistantRequest(question="deposit before viewing?", consent_external_ai=True),
                              tool_provider=Tools(ROUTE), text_provider=gen, retriever=Retr(),
                              verifier=MockVerifier(labels={"s2.1": "NOT_SUPPORTED"}))
    revision_prompt = gen.prompts[1]
    assert "NOT_SUPPORTED" in revision_prompt and "PAYMENT_INSTRUCTION" in revision_prompt
    assert a.answer_mode == "GENERATED_GROUNDED"


async def test_r1_unsafe_revision_still_never_publishes():
    gen = SeqText(ans(seg(UNSAFE, t="RECOMMENDATION", sid="s1")))  # revision repeats the unsafe text
    a = await answer_question(AssistantRequest(question="deposit before viewing?", consent_external_ai=True),
                              tool_provider=Tools(ROUTE), text_provider=gen, retriever=Retr(),
                              verifier=MockVerifier("ENTAILED"))
    assert a.answer_mode == "EXCERPTS_ONLY"


async def test_r2_generation_budget():
    class Spy(SeqText):
        async def generate(self, system, user, *, max_tokens, json_schema=None):
            self.max_tokens = max_tokens
            return await super().generate(system, user, max_tokens=max_tokens, json_schema=json_schema)

    gen = Spy(ans(seg("See the unit before you pay any deposit.", t="RECOMMENDATION")))
    await answer_question(AssistantRequest(question="deposit before viewing?", consent_external_ai=True),
                          tool_provider=Tools(ROUTE), text_provider=gen, retriever=Retr(), verifier=MockVerifier())
    assert gen.max_tokens == GEN_MAX_TOKENS == 2600  # R-2 raised 900->1800; L-5 raised to 2600


def test_r3_partial_output_at_token_limit_is_a_truncation():
    cut = {"choices": [{"finish_reason": "length", "message": {"content": '{"segments": [{"id": "s1", "te'}}]}
    with pytest.raises(SourceFailed, match="truncated"):
        _extract_text(cut)
    ok = {"choices": [{"finish_reason": "stop", "message": {"content": '{"a": 1}'}}]}
    assert _extract_text(ok) == '{"a": 1}'


async def test_r3_truncated_generation_falls_back_with_named_cause():
    gen = SeqText(SourceFailed("Workers AI output truncated (finish_reason=length)"))
    a = await answer_question(AssistantRequest(question="deposit before viewing?", consent_external_ai=True),
                              tool_provider=Tools(ROUTE), text_provider=gen, retriever=Retr(), verifier=MockVerifier())
    assert a.answer_mode == "EXCERPTS_ONLY"
    assert any("truncated" in s.detail for s in a.agents_trace if s.agent == "rental_guidance")


# --- Production sprint P-7 / P-8 (found by the fresh smoke set, G6 / G2) ---------------------------------------
def test_p7_invalid_segment_ids_are_renumbered_before_validation():
    import json

    from app.agents.guidance_graph import _parse

    raw = json.dumps({"segments": [
        {"id": "seg1", "text": "Look at the unit first.", "claim_type": "RECOMMENDATION", "scope": "GENERAL_GUIDANCE",
         "evidence_ids": ["E1"]},
        {"id": "seg1", "text": "Keep receipts.", "claim_type": "RECOMMENDATION", "scope": "GENERAL_GUIDANCE",
         "evidence_ids": ["E1"]}]})
    a = _parse(raw)
    assert [s.id for s in a.segments] == ["s1", "s2"]


@pytest.mark.parametrize("text,specific", [
    ("Seeing the place before you sign or pay helps you confirm that the unit matches the listing.", False),
    ("Signing the lease before a viewing removes your leverage.", False),
    ("The apartment comes with a swimming pool.", True),
    ("The landlord owns three buildings.", True),
])
def test_p8_gerund_subject_is_a_generic_activity(text, specific):
    from app.agents.validation.claims import is_listing_specific

    assert is_listing_specific(text) is specific


# --- P-10 (found by the deterministic production checks: every ZIP-only rent check was UNKNOWN) -------------------
@pytest.mark.parametrize("rent,beds,expected", [(1150, 2, {"WARNING", "HIGH_RISK"}), (2600, 1, {"PASSED", "WARNING"})])
def test_p10_zip_only_input_reaches_the_hud_benchmark(monkeypatch, rent, beds, expected):
    from starlette.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("SUBLETSHIELD_BOSTON_DATA_ENABLED", "false")
    get_settings.cache_clear()
    client = TestClient(create_app(get_settings()))
    r = client.post("/api/v1/analyses", json={"listing": {"zip_code": "02115", "advertised_rent_usd": rent,
                                                          "rental_type": "ENTIRE_UNIT", "bedrooms": beds}})
    get_settings.cache_clear()
    assert r.status_code == 200
    checks = r.json()["checks"]
    assert checks["rent"]["status"] in expected
    assert checks["property"]["status"] != "PASSED"  # a ZIP alone never verifies a property


def test_p10_no_address_and_no_zip_still_means_no_address():
    from app.agents.pipeline import extract
    from app.schemas.listing import ListingInput

    assert extract(ListingInput(advertised_rent_usd=1500, rental_type="ENTIRE_UNIT", bedrooms=1)).address is None
