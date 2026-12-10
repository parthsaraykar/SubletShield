"""Regressions for the Phase 2 adversarial self-review (docs/review/PHASE_02_SELF_REVIEW.md). Each case reproduces a
counterexample the reviewer executed against commit f87f05c."""
import json

import httpx
import pytest

from app.agents import explainer
from app.agents.pipeline import ProviderSet, extract, run_analysis
from app.extraction import parse_model_output
from app.providers.base import ContextualAnalysis, LookupStatus, ModelFinding, PropertyLookup
from app.providers.boston import ASSESSMENT, BostonPropertySource
from app.providers.http import AllowListedClient
from app.providers.live import UnconfiguredAuthorizationSource, UnconfiguredImageSource
from app.quota import GLOBAL_KEY, InferenceBudget, InMemoryQuota
from app.schemas.checks import PropertyRecord, RentBenchmark
from app.schemas.enums import AnalysisMode, CheckStatus, EvidenceRelevance, RentalType, RiskVerdict
from app.schemas.listing import ListingInput
from app.tools.address import normalize_address
from app.tools.engines import conversation
from app.tools.engines.common import EngineContext
from tests.helpers import StubAnalyzer


async def conv(text, analyzer=None, **kw):
    return await conversation.run(extract(ListingInput(messages_text=text, **kw)), analyzer or StubAnalyzer(),
                                  EngineContext(fixture=False))


# ---- H1: landlord text absorbed into a student turn -------------------------------------------------
@pytest.mark.parametrize("text", [
    "Landlord: Hi! Yes the apartment is still available, it is a lovely sunny unit near campus.\n"
    "Me: Great, how do I pay?\nPlease buy Apple gift cards and send me the codes on the back of the card to reserve it.",
    "Me: hi, is it still available for September?\n10:32 Landlord: Send the deposit in bitcoin before viewing please.",
    "[10:32 AM] Landlord: Send the deposit in bitcoin before viewing please.\nMe: ok",
])
async def test_landlord_text_after_student_line_is_not_hidden(text):
    r = await conv(text)
    assert r.status != CheckStatus.PASSED and r.status in (CheckStatus.HIGH_RISK, CheckStatus.UNKNOWN), r.status


async def test_tenant_label_is_not_assumed_to_be_the_student():
    r = await conv("Tenant: I'm subletting my room. Pay the deposit with gift cards and I'll mail you the keys.")
    assert r.turns[0].speaker.value != "STUDENT"
    assert r.status != CheckStatus.PASSED


# ---- H2: truncation never yields PASSED -------------------------------------------------------------
async def test_long_conversation_tail_is_still_analysed():
    text = "\n".join(["Landlord: Thanks for reaching out, happy to answer questions."] * 200
                     + ["Landlord: Send the deposit in Bitcoin before the viewing."])
    r = await conv(text)
    assert r.status == CheckStatus.HIGH_RISK


async def test_partial_model_coverage_is_not_passed():
    class Partial:
        name = "partial"

        async def analyze(self, turns):
            return ContextualAnalysis(findings=[], model_id="m", complete=False)
    r = await conv("Landlord: " + "We can tour Saturday and sign the lease at the office. " * 10, analyzer=Partial())
    assert r.status == CheckStatus.UNKNOWN


# ---- H3/H4: uncertain attribution and model-only findings cannot drive LIKELY_SCAM ------------------
class RecordSource:
    name = "rec"

    def __init__(self):
        self.r = PropertyRecord(parcel_id="1", address="10 EXAMPLE ST", zip_code="02115", land_use="RESIDENTIAL",
                                owner_name="X LLC", source_dataset="t")

    async def lookup(self, a):
        return PropertyLookup(status=LookupStatus.FOUND, record=self.r)


class LowRent:
    name = "rent"

    async def benchmark(self, z, rt, b):
        return RentBenchmark(source="t", source_kind="HUD_SAFMR", zip_code="02115", effective_date="2026-10-01",
                             includes_utilities=True, geography="ZIP 02115", rental_type=RentalType.ENTIRE_UNIT,
                             bedrooms=1, monthly_rent_usd=3000, benchmark_date="FY27", statistic="s",
                             relevance=EvidenceRelevance.DIRECT), None


def providers(analyzer):
    return ProviderSet(mode=AnalysisMode.LIVE, property_source=RecordSource(), rent_source=LowRent(),
                       image_source=UnconfiguredImageSource(), auth_source=UnconfiguredAuthorizationSource(),
                       conversation_analyzer=analyzer)


LISTING = dict(address="10 Example St, Boston, MA 02115", rental_type="ENTIRE_UNIT", bedrooms=1,
               advertised_rent_usd=1000, utilities_included=True)


async def test_uncertain_speaker_cannot_drive_likely_scam():
    r = await run_analysis(ListingInput(messages_text="Alex: Send the deposit with Apple gift cards, then I'll mail you "
                                                      "the keys.", **LISTING), providers(StubAnalyzer()),
                           demo_scenario=None, engine_timeout_s=2)
    assert r.verdict == RiskVerdict.CAUTION, [f.id for f in r.fired_rules]


async def test_model_only_trivial_quote_cannot_escalate():
    bad = StubAnalyzer([ModelFinding(code="GIFT_CARD_PAYMENT", turn_id="t1", excerpt="the unit", severity="HIGH",
                                     context="ASSERTED")])
    r = await run_analysis(ListingInput(messages_text="Landlord: Happy to show you the unit on Saturday and we sign the "
                                                      "lease at the office.", **{**LISTING, "advertised_rent_usd": 1400}),
                           providers(bad), demo_scenario=None, engine_timeout_s=2)
    assert r.verdict != RiskVerdict.LIKELY_SCAM
    assert not any(s.detected_by == "MODEL" for s in r.checks.conversation.signals)  # mismatched quote rejected


# ---- H5: explainer contradicting the verdict ----------------------------------------------------------
@pytest.mark.parametrize("text", [
    "All checks passed and no warning signs were found. It is fine to send the 1,500 dollar deposit by Zelle today.",
    "There are no concerns here.",
    "You can go ahead and pay the deposit now.",
    "The rent is USD 900 which is normal.",
])
def test_explainer_rejects_contradictions_and_unsafe_advice(text):
    t = json.dumps({"paragraphs": [{"text": text, "evidence_ids": ["a"]}]})
    assert explainer.validate(t, {"a"}, "Rent $1,500", RiskVerdict.LIKELY_SCAM) is None


# ---- M7: extraction numeric/enum support ----------------------------------------------------------------
def test_extraction_requires_whole_token_and_keyword_support():
    out = {"fields": {"rent_usd_per_month": {"value": 500, "source_text": "$1,500/month"},
                      "bedrooms": {"value": 1, "source_text": "2BR/1BA"},
                      "rental_type": {"value": "ENTIRE_UNIT", "source_text": "Room in shared apt"},
                      "deposit_usd": {"value": 1500, "source_text": "Deposit: $1,500"}}}
    fields, _, dropped = parse_model_output(json.dumps(out), "listing_screenshot:1", "listing_screenshot")
    assert {f.name for f in fields} == {"deposit_usd"} and dropped == 3


# ---- M8: quota accounting ----------------------------------------------------------------------------
async def test_quota_records_overage_and_never_refunds_estimated_usage():
    q = InMemoryQuota()
    b = InferenceBudget(enabled=True, backend=q, strict=True, daily_limit=10_000, per_analysis_limit=10_000,
                        max_concurrency=1)
    a = b.new_analysis()

    async def over():
        return "ok", 50.0, {}
    await b.run(a, "m", 10.0, over)
    assert q.used(GLOBAL_KEY) == pytest.approx(50.0)

    from app.providers.cloudflare import CloudflareClient, CloudflareTextGenerationProvider

    def h(req):
        return httpx.Response(200, json={"result": {"response": "x"}, "success": True})
    q2 = InMemoryQuota()
    b2 = InferenceBudget(enabled=True, backend=q2, strict=True, daily_limit=10_000, per_analysis_limit=10_000,
                         max_concurrency=1)
    c = CloudflareClient("a", "t", AllowListedClient(transport=httpx.MockTransport(h), retries=0, retry_on_429=False))
    await CloudflareTextGenerationProvider(c, b2, b2.new_analysis()).generate("s" * 400, "u", max_tokens=200)
    est = q2.used(GLOBAL_KEY)
    assert est > 5  # usage unreported -> full reservation kept (not refunded to the chars/4 guess)


# ---- M9: address parsing -------------------------------------------------------------------------------
@pytest.mark.parametrize("raw,zip_field,street,geo", [
    ("5 Dartmouth Ct, Boston, MA 02116", None, "DARTMOUTH CT", "BOSTON"),
    ("12 Broadway Cambridge", "02116", "BROADWAY", "OUTSIDE_BOSTON"),
    ("1 Main St, Boston 02116 02139", None, "MAIN ST", "AMBIGUOUS"),
])
def test_address_review_cases(raw, zip_field, street, geo):
    a = normalize_address(raw, zip_field)
    assert (a.street_name, a.geography) == (street, geo)


# ---- M10: provider must not first-pick from a truncated page --------------------------------------------
async def test_truncated_result_page_is_ambiguous():
    row = {"PID": "0100000000", "CM_ID": "0100000000", "GIS_ID": "0100000000", "ST_NUM": "5", "ST_NAME": "EXAMPLE ST",
           "UNIT_NUM": None, "ZIP_CODE": "02115", "LU": "CM", "LU_DESC": "CONDO MAIN", "OWNER": "X CONDO TRUST",
           "OWN_OCC": "N", "RES_UNITS": None}

    def h(req):
        if req.url.params["resource_id"] == ASSESSMENT:
            return httpx.Response(200, json={"success": True, "result": {"records": [row], "total": 450}})
        return httpx.Response(200, json={"success": True, "result": {"records": [], "total": 0}})
    src = BostonPropertySource(AllowListedClient(transport=httpx.MockTransport(h)), max_rows=1)
    r = await src.lookup(normalize_address("5 Example St, Boston, MA 02115"))
    assert r.status == LookupStatus.AMBIGUOUS


# ---- L11: rule coverage gap ----------------------------------------------------------------------------
async def test_no_tour_phrasings_with_payment():
    r = await conv("Landlord: No need to tour, I never do showings, just Zelle the deposit and the place is yours.")
    assert r.status == CheckStatus.HIGH_RISK
