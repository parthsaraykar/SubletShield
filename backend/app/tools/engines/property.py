"""Engine 1 — property verification.

Claim tested: the advertised address corresponds to a real property in public records.
Housing-condition records (RentSmart / code violations) are attached as NEUTRAL evidence and listed
separately: they describe the building's condition, not whether the listing is fraudulent.
A real address does NOT establish that a listing is legitimate (scammers copy real listings).
"""
from __future__ import annotations

from app.providers.base import LookupStatus, PropertyRecordsSource
from app.schemas.checks import PropertyResult
from app.schemas.enums import (
    CheckName,
    CheckStatus,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    Severity,
)
from app.schemas.evidence import RiskIndicator
from app.schemas.listing import ExtractedListing
from app.tools.address import normalize_address, same_location
from app.tools.engines.common import EngineContext, EvidenceBuilder, availability_for_error

TITLE = "Property verification"
_REAL_ADDRESS_LIMITATION = ("A matching public record shows the building exists. It does not show that this "
                            "listing, or the person advertising it, is legitimate — scammers often copy "
                            "real addresses.")
_NON_RESIDENTIAL_HINTS = ("COMMERCIAL", "INDUSTRIAL", "OFFICE", "RETAIL", "PARKING", "VACANT LAND", "GARAGE")


async def run(listing: ExtractedListing, source: PropertyRecordsSource, ctx: EngineContext) -> PropertyResult:
    addr = listing.address
    if addr is None or not (addr.street_number and addr.street_name):
        return PropertyResult(
            status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.MISSING_USER_INPUT, title=TITLE,
            summary="We could not check public property records because no complete street address "
                    "(number and street) was provided.",
            missing_information=["Full street address including number, street and ZIP code"])

    try:
        lookup = await source.lookup(addr)
    except Exception as exc:  # noqa: BLE001 — every failure becomes UNKNOWN, never PASSED
        availability, msg = availability_for_error(exc)
        return PropertyResult(
            status=CheckStatus.UNKNOWN, availability=availability, title=TITLE,
            summary=f"Property records could not be checked. {msg}", error=msg,
            missing_information=["Public property record for this address"])

    ev = EvidenceBuilder(CheckName.PROPERTY, ctx)
    if lookup.status == LookupStatus.NOT_FOUND or lookup.record is None:
        eid = ev.add(ClaimType.PROPERTY_EXISTS, EvidenceStance.CONTRADICTS, EvidenceRelevance.DIRECT,
                     EvidenceQuality.OFFICIAL_RECORD,
                     f"No property record matched '{addr.normalized}'.", lookup.source_name,
                     citation=lookup.citation)
        return PropertyResult(
            status=CheckStatus.WARNING, availability=EvidenceAvailability.SOURCE_NO_MATCH, title=TITLE,
            summary=("We could not find this address in public property records. This can mean the address "
                     "is wrong or invented, but it can also be a formatting mismatch."),
            evidence=ev.items,
            indicators=[RiskIndicator(code="ADDRESS_NOT_IN_RECORDS", severity=Severity.MODERATE,
                                      description="Address not found in public property records.",
                                      evidence_ids=[eid])],
            limitations=["Address matching is best-effort; unusual formats may fail to match."])

    rec = lookup.record
    # Cross-check: the returned record must be the same building (same number + street, ZIP if both known).
    # A mismatched record is treated as "not verified", never as a pass (review LOW finding).
    if not same_location(normalize_address(rec.address, rec.zip_code), addr):
        return PropertyResult(
            status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.SOURCE_NO_MATCH, title=TITLE,
            summary="The records search returned a property that does not exactly match this address, so the "
                    "address could not be verified.",
            missing_information=["An exact match for this address in public property records"],
            limitations=["Address matching is best-effort; unusual formats may fail to match."])
    ev.add(ClaimType.PROPERTY_EXISTS, EvidenceStance.SUPPORTS, EvidenceRelevance.DIRECT,
           EvidenceQuality.OFFICIAL_RECORD,
           f"Public record found: parcel {rec.parcel_id}, {rec.address} ({rec.land_use or 'use not listed'}).",
           lookup.source_name, citation=lookup.citation,
           data={"parcel_id": rec.parcel_id, "land_use": rec.land_use, "residential_units": rec.residential_units})
    for h in lookup.housing_issues:
        ev.add(ClaimType.HOUSING_CONDITION_RECORD, EvidenceStance.NEUTRAL, EvidenceRelevance.DIRECT,
               EvidenceQuality.OFFICIAL_RECORD, f"{h.category}: {h.description} ({h.status or 'status n/a'})",
               h.source_dataset, citation=lookup.citation)

    indicators: list[RiskIndicator] = []
    status = CheckStatus.PASSED
    land_use = (rec.land_use or "").upper()
    if any(hint in land_use for hint in _NON_RESIDENTIAL_HINTS) and "RES" not in land_use:
        eid = ev.add(ClaimType.PROPERTY_USE_CONSISTENT, EvidenceStance.CONTRADICTS, EvidenceRelevance.DIRECT,
                     EvidenceQuality.OFFICIAL_RECORD,
                     f"Record lists land use '{rec.land_use}', which is not residential.", lookup.source_name,
                     citation=lookup.citation)
        indicators.append(RiskIndicator(code="NON_RESIDENTIAL_USE", severity=Severity.MODERATE,
                                        description="Public record shows a non-residential property use.",
                                        evidence_ids=[eid]))
        status = CheckStatus.WARNING

    summary = (f"This address matches a public property record ({rec.land_use or 'use not listed'})."
               if status == CheckStatus.PASSED else
               "This address exists, but the public record does not look like a residential rental.")
    if lookup.housing_issues:
        summary += (f" {len(lookup.housing_issues)} housing-condition record(s) were found; these are shown "
                    "separately and are not scam indicators.")
    return PropertyResult(
        status=status, availability=EvidenceAvailability.AVAILABLE, title=TITLE, summary=summary,
        evidence=ev.items, indicators=indicators, matched_record=rec, housing_issues=list(lookup.housing_issues),
        limitations=[_REAL_ADDRESS_LIMITATION] + ([] if addr.parse_complete else
                                                  ["No ZIP code was given, so a same-named street elsewhere in "
                                                   "Boston cannot be ruled out."]))
