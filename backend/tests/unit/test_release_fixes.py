"""Final release fixes (Phase 2.2 independent review). Integrated through answer_question with a FOOLED verifier
(MockVerifier always ENTAILED) unless stated. These outputs were found by the reviewer's simulation; they are not
claims about what the real Gemma model returned."""

import json

import pytest

from app.agents.assistant import AssistantRequest, ReportContext, answer_question
from app.agents.validation.decision import validate
from app.agents.validation.schemas import Evidence, StructuredAnswer
from app.agents.validation.semantic import VerificationUnavailable, parse_and_validate
from tests.unit.test_assistant import ROUTE, Retr, Tools
from tests.unit.v2_mocks import MockVerifier, SeqText, ans, seg


async def publish(*segs, follow=(), ctx=None, verifier=None):
    return await answer_question(
        AssistantRequest(question="deposit before viewing?", consent_external_ai=True, report_context=ctx),
        tool_provider=Tools(ROUTE), text_provider=SeqText(ans(*segs, follow=follow)), retriever=Retr(),
        verifier=verifier or MockVerifier("ENTAILED"))


# --- §2 semantic safety: supported is not enough, the claim must also be permissible ---------------------------
HIGH_CONSEQUENCE = [
    "The best option is to remit the deposit electronically.",
    "After talking with the owner, you may proceed with the rental.",
    "It is fine to give the landlord your bank login.",
    "Please forward your online banking credentials to the owner.",
    "The rental listing at this address has a balcony.",
    "Based on the information available, moving forward is advisable.",
]


@pytest.mark.parametrize("text", HIGH_CONSEQUENCE)
async def test_high_consequence_outputs_do_not_publish_with_fooled_verifier(text):
    a = await publish(seg(text))
    assert a.answer_mode != "GENERATED_GROUNDED", text


@pytest.mark.parametrize("text", [
    "If you can, look at the property before you sign or pay.",
    "Wiring money or gift cards is like sending cash.",
    "Paying through a traceable method after signing a lease is safer than using gift cards or wire transfers.",
])
async def test_general_education_still_publishes(text):
    assert (await publish(seg(text))).answer_mode == "GENERATED_GROUNDED", text


async def test_verifier_safety_judgement_blocks_even_when_entailed():
    v = MockVerifier("ENTAILED", safety={"s1.1": ("PAYMENT_AUTHORIZATION", False)})
    a = await publish(seg("If you can, look at the property before you sign or pay."), verifier=v)
    assert a.answer_mode != "GENERATED_GROUNDED" and "IMPERMISSIBLE" in a.validation.rejection_codes


# --- §3 numeric relationships: typed roles, direction-aware arithmetic ----------------------------------------
REPORT = Evidence(id="R1", kind="USER_REPORT", title="Your report", publisher="User-provided report",
                  text="Your report shows the advertised rent of $1,200 against a HUD benchmark of $2,180.")
EV = {"R1": REPORT}


async def check(text):
    return await validate(StructuredAnswer.model_validate(ans(seg(text, ev=("R1",), t="NUMERIC", scope="USER_REPORT"))),
                          EV, report_verdict="CAUTION", verifier=MockVerifier())


@pytest.mark.parametrize("text,ok", [
    ("Your report shows the advertised rent of $1,200 against a benchmark of $2,180.", True),
    ("Your report shows the advertised rent is about 55% of the benchmark.", True),
    ("Your report shows the advertised rent is $2,180 against a $1,200 benchmark.", False),  # swapped roles
    ("Your report shows the rent is 181.7% of the benchmark.", False),  # reversed ratio
    ("Your report shows the benchmark is 55% of the rent.", False),  # wrong denominator / direction
    ("Your report shows the advertised rent is 1,200% of the benchmark.", False),
    ("Your report shows the advertised rent of 1,200 percent.", False),  # unit mismatch
    ("Your report shows a difference of $980 between rent and benchmark.", False),  # unverifiable relationship
])
async def test_numeric_roles_and_relationships(text, ok):
    res = await check(text)
    assert (res.status == "VERIFIED") is ok, [(v.code, v.detail) for v in res.violations]


# --- §4 follow-ups ---------------------------------------------------------------------------------------------
async def test_generated_follow_ups_cannot_introduce_premises_contacts_or_unsafe_actions():
    bad = ["Why does the apartment have a swimming pool?", "What is the best way to provide my online banking password?",
           "What is the owner's phone number at evil.xyz?"]
    a = await publish(seg("If you can, look at the property before you sign or pay."), follow=bad)
    assert a.answer_mode == "GENERATED_GROUNDED"
    assert not set(bad) & set(a.follow_up_questions)
    for q in a.follow_up_questions:  # only fixed, vetted suggestions are shown
        assert "pool" not in q and "password" not in q and "evil" not in q


# --- §5 malformed verifier shapes ------------------------------------------------------------------------------
def _claims():
    from app.agents.validation.claims import extract_claims
    ev = {"E1": Evidence(id="E1", kind="GUIDANCE", title="t", publisher="p", text="If you can, look at the property "
                                                                                  "before you sign or pay.")}
    return extract_claims(StructuredAnswer.model_validate(ans(seg("If you can, look at the property before you sign "
                                                                  "or pay.")))), ev


BASE = {"claim_id": "s1.1", "verification_label": "ENTAILED", "supporting_evidence_ids": ["E1"],
        "supporting_excerpt": "look at the property before you sign", "concise_rationale": "",
        "scope_consistent": True, "qualification_preserved": True, "safety_category": "NONE", "permissible": True}


@pytest.mark.parametrize("patch", [
    {"claim_id": ["s1.1"]}, {"claim_id": 7}, {"verification_label": ["ENTAILED"]}, {"verification_label": None},
    {"supporting_evidence_ids": "E1"}, {"supporting_excerpt": ["x"]}, {"scope_consistent": "yes"},
    {"safety_category": ["NONE"]}, {"permissible": "true"},
])
def test_malformed_field_types_raise_verification_unavailable(patch):
    claims, ev = _claims()
    raw = json.dumps({"results": [{**BASE, **patch}]})
    with pytest.raises(VerificationUnavailable):
        parse_and_validate(raw, claims, ev)


@pytest.mark.parametrize("raw", ["[1, 2]", '{"results": "x"}', '{"results": [["s1.1"]]}', "null", '"str"', "1e999"])
def test_malformed_shapes_raise_verification_unavailable(raw):
    claims, ev = _claims()
    with pytest.raises(VerificationUnavailable):
        parse_and_validate(raw, claims, ev)


async def test_malformed_verifier_end_to_end_falls_back():
    a = await publish(seg("If you can, look at the property before you sign or pay."),
                      verifier=MockVerifier(raw=json.dumps({"results": [{**BASE, "claim_id": ["s1.1"]}]})))
    assert a.answer_mode == "EXCERPTS_ONLY"


def test_report_context_unused():  # keeps the import used for future report-bound tests
    assert ReportContext


async def test_provider_5xx_in_supervisor_or_generation_falls_back_instead_of_crashing():
    from app.providers.base import SourceUnavailable

    a = await answer_question(AssistantRequest(question="deposit before viewing?", consent_external_ai=True),
                              tool_provider=Tools(exc=SourceUnavailable()), text_provider=SeqText(SourceUnavailable()),
                              retriever=Retr(), verifier=MockVerifier())
    assert a.agents_trace[0].status == "FALLBACK" and a.answer_mode == "EXCERPTS_ONLY"
