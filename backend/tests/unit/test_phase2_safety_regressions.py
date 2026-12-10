"""Phase 2.0 regressions reproducing the independent external review's counterexamples
(docs/review/PHASE_01_EXTERNAL_CODE_REVIEW.md). Written BEFORE the corrections; they failed on edf1522."""
import pytest

from app.agents.pipeline import ProviderSet, run_analysis
from app.providers.base import LookupStatus, PropertyLookup, SourceNotConfigured
from app.providers.live import UnconfiguredImageSource, UnconfiguredRentSource
from app.schemas.checks import PropertyRecord
from app.schemas.enums import AnalysisMode, CheckStatus, RiskVerdict
from app.schemas.listing import ListingInput
from app.tools.address import normalize_address


class MatchingLiveProperty:
    """Simulates a future live provider returning a matching, real-looking (non-fixture) record."""

    name = "test:simulated-live-property"

    async def lookup(self, address):
        rec = PropertyRecord(parcel_id="0000000001", address="10 EXAMPLE ST", zip_code="02115",
                             land_use="RESIDENTIAL 2-3 FAMILY", owner_name="SAMPLE JORDAN",
                             source_dataset="simulated assessment")
        return PropertyLookup(status=LookupStatus.FOUND, record=rec, source_name="simulated")


def simulated_live() -> ProviderSet:
    return ProviderSet(mode=AnalysisMode.LIVE, property_source=MatchingLiveProperty(),
                       rent_source=UnconfiguredRentSource(), image_source=UnconfiguredImageSource())


CARD_CODES = "Please send me the codes on the back of the card before I can reserve the apartment for you."


async def test_external_review_false_reassurance_scenario():
    listing = ListingInput(address="10 Example St, Boston, MA 02115", landlord_name="Jordan Sample",
                           claimed_role="OWNER", messages_text=CARD_CODES, landlord_contacted=True,
                           verification_steps={"owner_confirmed_independently": True})
    r = await run_analysis(listing, simulated_live(), demo_scenario=None, engine_timeout_s=2)
    assert r.verdict != RiskVerdict.CHECKS_PASSED
    assert r.checks.landlord.status != CheckStatus.PASSED  # user attestation is not independent verification
    assert r.checks.conversation.status == CheckStatus.HIGH_RISK  # card-code request detected
    assert r.checks.landlord.user_reported_verification.owner_confirmed_independently is True  # preserved


async def test_rules_alone_never_establish_conversation_passed():
    listing = ListingInput(messages_text="Hi! The apartment is available in September. Happy to show it Saturday at "
                                         "11am and we sign a standard lease at the viewing.")
    r = await run_analysis(listing, simulated_live(), demo_scenario=None, engine_timeout_s=2)
    assert r.checks.conversation.status == CheckStatus.UNKNOWN
    assert "no known warning patterns were detected" in r.checks.conversation.summary.lower()


async def test_student_question_is_not_attributed_to_landlord():
    text = "Student: Can I pay with gift cards?\nLandlord: Absolutely not, please come view the property first."
    r = await run_analysis(ListingInput(messages_text=text), simulated_live(), demo_scenario=None, engine_timeout_s=2)
    assert r.verdict != RiskVerdict.LIKELY_SCAM
    assert not any(i.direct_scam_indicator for i in r.checks.conversation.indicators)
    turns = r.checks.conversation.turns
    assert [t.speaker for t in turns] == ["STUDENT", "LANDLORD"]


async def test_unlabelled_text_with_unknown_speaker_gets_no_direct_indicator():
    r = await run_analysis(ListingInput(messages_text="Can I pay with gift cards? Absolutely not, come view it first."),
                           simulated_live(), demo_scenario=None, engine_timeout_s=2)
    assert r.verdict != RiskVerdict.LIKELY_SCAM


@pytest.mark.parametrize("raw,street,municipality,geography", [
    ("25 Boston Street, Boston, MA 02127", "BOSTON ST", "BOSTON", "BOSTON"),
    ("12 Beacon Hill Avenue, Boston MA 02108", "BEACON HILL AV", "BOSTON", "BOSTON"),
    ("100 Cambridge Street, Cambridge MA 02141", "CAMBRIDGE ST", "CAMBRIDGE", "OUTSIDE_BOSTON"),
    ("100 Cambridge Street, Boston MA 02114", "CAMBRIDGE ST", "BOSTON", "BOSTON"),
    ("10 Allston Street, Allston, MA 02134", "ALLSTON ST", "BOSTON", "BOSTON"),
])
def test_address_parser_keeps_place_names_in_street(raw, street, municipality, geography):
    a = normalize_address(raw)
    assert a.street_name == street and a.municipality == municipality and a.geography == geography


def test_conflicting_zip_is_flagged():
    a = normalize_address("249 Commonwealth Ave, Boston, MA 02116", zip_code="02115")
    assert a.zip_conflict is True and a.geography == "AMBIGUOUS"


def test_unsupported_geography_is_not_looked_up():
    assert normalize_address("1 Main St, Somerville, MA 02143").geography == "OUTSIDE_BOSTON"


async def test_property_engine_reports_unsupported_geography():
    listing = ListingInput(address="100 Cambridge Street, Cambridge MA 02141")
    r = await run_analysis(listing, simulated_live(), demo_scenario=None, engine_timeout_s=2)
    assert r.checks.property.status == CheckStatus.UNKNOWN
    assert r.checks.property.availability.value == "UNSUPPORTED_GEOGRAPHY"


_ = SourceNotConfigured  # imported for parity with provider failure semantics


def test_five_digit_house_number_is_not_a_zip():
    a = normalize_address("99999 Commonwealth Ave, Boston, MA 02116")
    assert (a.street_number, a.street_name, a.zip_code) == ("99999", "COMMONWEALTH AV", "02116")
