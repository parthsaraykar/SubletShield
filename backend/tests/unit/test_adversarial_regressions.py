"""Regression tests for findings of the Phase 1 adversarial self-review (docs/review/PHASE_01_SELF_REVIEW.md).
Each case reproduces a concrete counterexample the reviewer executed against the previous code."""
import pytest

from app.agents.pipeline import extract, run_analysis
from app.providers.fixtures import load_scenarios
from app.providers.registry import fixture_providers, live_providers
from app.schemas.enums import CheckStatus, RiskVerdict
from app.schemas.listing import ListingInput
from app.security.url_safety import UnsafeURLError, validate_listing_url
from app.tools.engines import conversation
from app.tools.engines.common import EngineContext

SC = load_scenarios()["low_risk_verified"]


async def conv(text=None, **kw):
    kw.setdefault("messages_source", "LANDLORD_ONLY")  # Phase 1 cases model landlord-written text
    return await conversation.run(extract(ListingInput(messages_text=text, **kw)), None, EngineContext(fixture=False))


async def demo_with(**changes):
    sc = SC.model_copy(update={"input": SC.input.model_copy(update=changes)})
    return await run_analysis(sc.input, fixture_providers(sc), demo_scenario=sc.id, engine_timeout_s=1)


# ---- C1: bypasses must never yield PASSED / CHECKS_PASSED ---------------------------------------------
BYPASSES = [
    "Don't worry, just send me Apple gift cards for the deposit.",
    "This is not a scam lol, pay with gift cards",
    "Please pay the deposit with gift-cards today.",
    "Please pay the deposit with gіft cards today.",  # Cyrillic i
    "Please pay the deposit with ｇｉｆｔ ｃａｒｄｓ today.",  # full-width
    "Please pay the deposit with gift\ncards today.",
    "You can pay the deposit in bit coin.",
    "Send the deposit by bank transfer first, then I'll show you the place.",
    "Don't worry, I will mail you the keys after payment.",
    "Please pay the holding fee with gift-cards or a bank transfer first, then I will show you the place.",
    "Pay the deposit with gift​cards please.",  # zero-width space
]


@pytest.mark.parametrize("text", BYPASSES)
async def test_bypass_texts_are_high_risk(text):
    r = await conv(text)
    assert r.status == CheckStatus.HIGH_RISK, ([s.code for s in r.signals], r.status)


@pytest.mark.parametrize("text", BYPASSES[:2] + BYPASSES[-2:])
async def test_bypass_texts_never_checks_passed_in_pipeline(text):
    r = await demo_with(messages_text=text)
    assert r.verdict != RiskVerdict.CHECKS_PASSED
    assert r.checks.conversation.status != CheckStatus.PASSED


async def test_negated_mentions_downgrade_to_unknown_not_passed():
    r = await conv("We never accept gift cards or crypto. You can tour the apartment on Saturday and sign the lease "
                   "at our office.")
    assert r.status == CheckStatus.UNKNOWN
    assert "UNCLEAR_PAYMENT_MENTION" in {s.code for s in r.signals}


# ---- H1: no conversation => never PASSED ---------------------------------------------------------------
async def test_payment_request_without_text_is_not_passed():
    assert (await conv(None, payment_requests=[{}])).status == CheckStatus.UNKNOWN
    r = await demo_with(messages_text=None, payment_requests=[{}])
    assert r.verdict != RiskVerdict.CHECKS_PASSED


async def test_not_toured_plus_irreversible_payment_is_payment_before_viewing():
    r = await conv(None, payment_requests=[{"method": "ZELLE", "purpose": "HOLDING_FEE"}],
                   verification_steps={"toured_in_person": False})
    assert r.status == CheckStatus.HIGH_RISK and "PAYMENT_BEFORE_VIEWING" in {s.code for s in r.signals}


# ---- H2: benign / cautionary texts must not become direct scam indicators --------------------------------
@pytest.mark.parametrize("text", [
    "Hi, I'll send photos before the viewing so you know what to expect. Lease signed at the tour.",
    "I'll e-mail you when the keys are ready for pickup at the tour.",
    "I posted the ad yesterday, keys available at the showing.",
    "Some scammers ask for gift cards; I only accept checks after you see the unit and sign the lease.",
    "The FTC warns about wire transfer requests, so I only take checks when we sign the lease in person.",
])
async def test_benign_or_cautionary_texts_are_not_likely_scam(text):
    r = await run_analysis(ListingInput(messages_text=text), live_providers(), demo_scenario=None, engine_timeout_s=1)
    assert r.verdict != RiskVerdict.LIKELY_SCAM, [(s.code, s.severity) for s in r.checks.conversation.signals]
    assert not any(i.direct_scam_indicator for i in r.checks.conversation.indicators)


# ---- M1: URL host normalisation bypasses ---------------------------------------------------------------
@pytest.mark.parametrize("url", ["http://127．0.0.1/", "http://169.254.169．254/latest/meta-data",
                                 "http://metadata.google．internal/", "http://foo.internal．/",
                                 "http://exämple.com/", "http://%31%32%37.0.0.1/"])
def test_non_ascii_or_encoded_hosts_rejected(url):
    with pytest.raises(UnsafeURLError):
        validate_listing_url(url)


# ---- M2/M3: report text must match what was actually checked ------------------------------------------
async def test_landlord_attestation_is_labelled_and_live_never_claims_records():
    # Phase 1 M2 fix labelled attestation-based passes; Phase 2.0 removed attestation-based passes entirely.
    r = await run_analysis(ListingInput(landlord_name="Bob", verification_steps={"owner_confirmed_independently": True}),
                           live_providers(), demo_scenario=None, engine_timeout_s=1)
    ll = r.checks.landlord
    assert ll.status == CheckStatus.UNKNOWN
    assert "your report, not a check we performed" in ll.summary.lower()
    assert "nothing in public records" not in ll.summary.lower()


async def test_checks_passed_explanation_reflects_not_applicable_conversation():
    r = await demo_with(messages_text=None, payment_requests=[], landlord_contacted=False)
    assert r.verdict == RiskVerdict.CHECKS_PASSED
    assert "conversation showed no known scam patterns" not in r.explanation
    assert "not contacted" in r.explanation.lower() or "no conversation" in r.explanation.lower()


# ---- M4: excerpts removable for storage ---------------------------------------------------------------
async def test_storage_form_strips_conversation_excerpts():
    r = await demo_with(messages_text="Please pay the deposit with Apple gift cards today, I'm abroad.")
    stored = r.for_storage()
    blob = str(stored)
    assert "apple gift cards" not in blob.lower()
    assert all(s.get("excerpt") is None for s in stored["checks"]["conversation"]["signals"])
