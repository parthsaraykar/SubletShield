"""Engine 1 — property verification (v2).

Claim tested: the advertised address corresponds to a real property in Boston public records.
  * Addresses outside Boston, or with ambiguous geography (conflicting ZIPs, shared ZIP without a city), are not
    looked up: UNKNOWN / UNSUPPORTED_GEOGRAPHY or AMBIGUOUS_MATCH. We never silently choose a property.
  * A provider returning several plausible records -> UNKNOWN / AMBIGUOUS_MATCH (no arbitrary first pick).
  * A building-level match proves the building exists; a requested unit that could not be matched is reported.
  * Housing-condition records are NEUTRAL evidence, reported separately, never fraud indicators.
  * A real address does NOT establish that a listing is legitimate.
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


def _unknown(availability: EvidenceAvailability, summary: str, missing: list[str],
             limitations: list[str] | None = None, error: str | None = None, candidates: int = 0) -> PropertyResult:
    return PropertyResult(status=CheckStatus.UNKNOWN, availability=availability, title=TITLE, summary=summary,
                          missing_information=missing, limitations=limitations or [], error=error,
                          candidate_count=candidates)


async def run(listing: ExtractedListing, source: PropertyRecordsSource, ctx: EngineContext) -> PropertyResult:
    addr = listing.address
    if addr is None or not (addr.street_number and addr.street_name):
        return _unknown(EvidenceAvailability.MISSING_USER_INPUT,
                        "We could not check public property records because no complete street address "
                        "(number and street) was provided.",
                        ["Full street address including number, street and ZIP code"])
    if addr.geography == "OUTSIDE_BOSTON":
        return _unknown(EvidenceAvailability.UNSUPPORTED_GEOGRAPHY,
                        f"This address appears to be outside Boston ({addr.municipality or addr.zip_code}). "
                        "SubletShield currently checks City of Boston records only.",
                        ["Property records for this municipality (not supported yet)"],
                        ["Check the local assessor's records for this town yourself."])
    if addr.geography in ("AMBIGUOUS", "UNKNOWN"):
        return _unknown(EvidenceAvailability.AMBIGUOUS_MATCH,
                        "The address is ambiguous, so no property record was selected. " + " ".join(addr.notes),
                        ["A full address with city/neighborhood and a matching ZIP code"])

    try:
        lookup = await source.lookup(addr)
    except Exception as exc:  # noqa: BLE001 — every failure becomes UNKNOWN, never PASSED
        availability, msg = availability_for_error(exc)
        return _unknown(availability, f"Property records could not be checked. {msg}",
                        ["Public property record for this address"], error=msg)

    if lookup.status == LookupStatus.UNSUPPORTED_GEOGRAPHY:
        return _unknown(EvidenceAvailability.UNSUPPORTED_GEOGRAPHY,
                        "The records source does not cover this address.", ["Property record for this address"])
    if lookup.status == LookupStatus.AMBIGUOUS:
        return _unknown(EvidenceAvailability.AMBIGUOUS_MATCH,
                        f"{lookup.candidate_count} different properties match this address, so none was chosen. "
                        "Add the ZIP code or unit number.",
                        ["A more specific address (ZIP code, unit)"], candidates=lookup.candidate_count)

    ev = EvidenceBuilder(CheckName.PROPERTY, ctx)
    if lookup.status == LookupStatus.NOT_FOUND or lookup.record is None:
        eid = ev.add(ClaimType.PROPERTY_EXISTS, EvidenceStance.CONTRADICTS, EvidenceRelevance.DIRECT,
                     EvidenceQuality.OFFICIAL_RECORD,
                     f"No property record matched '{addr.normalized}'.", lookup.source_name,
                     citation=lookup.citation)
        return PropertyResult(
            status=CheckStatus.WARNING, availability=EvidenceAvailability.SOURCE_NO_MATCH, title=TITLE,
            summary=("We could not find this address in Boston property records. This can mean the address is "
                     "wrong or invented, but it can also be a spelling or formatting difference."),
            evidence=ev.items, provenance=lookup.provenance,
            indicators=[RiskIndicator(code="ADDRESS_NOT_IN_RECORDS", severity=Severity.MODERATE,
                                      description="Address not found in public property records.",
                                      evidence_ids=[eid], basis=["record:property_lookup"])],
            limitations=["Address matching is best-effort; unusual formats may fail to match."])

    rec = lookup.record
    if not same_location(normalize_address(rec.address, rec.zip_code), addr):
        return _unknown(EvidenceAvailability.SOURCE_NO_MATCH,
                        "The records search returned a property that does not exactly match this address, so the "
                        "address could not be verified.",
                        ["An exact match for this address in public property records"])

    ev.add(ClaimType.PROPERTY_EXISTS, EvidenceStance.SUPPORTS, EvidenceRelevance.DIRECT,
           EvidenceQuality.OFFICIAL_RECORD,
           f"Public record found: parcel {rec.parcel_id}, {rec.address} ({rec.land_use or 'use not listed'}).",
           lookup.source_name, citation=lookup.citation,
           data={"parcel_id": rec.parcel_id, "land_use": rec.land_use, "residential_units": rec.residential_units,
                 "match_level": lookup.match_level})
    for h in lookup.housing_issues:
        ev.add(ClaimType.HOUSING_CONDITION_RECORD, EvidenceStance.NEUTRAL, EvidenceRelevance.DIRECT,
               EvidenceQuality.OFFICIAL_RECORD, f"{h.category}: {h.description} ({h.status or 'status n/a'})",
               h.source_dataset, citation=lookup.citation)

    indicators: list[RiskIndicator] = []
    status = CheckStatus.PASSED
    land_use = (rec.land_use or "").upper()
    if any(hint in land_use for hint in _NON_RESIDENTIAL_HINTS) and "RES" not in land_use and "APT" not in land_use:
        eid = ev.add(ClaimType.PROPERTY_USE_CONSISTENT, EvidenceStance.CONTRADICTS, EvidenceRelevance.DIRECT,
                     EvidenceQuality.OFFICIAL_RECORD,
                     f"Record lists land use '{rec.land_use}', which is not residential.", lookup.source_name,
                     citation=lookup.citation)
        indicators.append(RiskIndicator(code="NON_RESIDENTIAL_USE", severity=Severity.MODERATE,
                                        description="Public record shows a non-residential property use.",
                                        evidence_ids=[eid], basis=["record:land_use"]))
        status = CheckStatus.WARNING

    summary = (f"This address matches a Boston property record ({rec.land_use or 'use not listed'})."
               if status == CheckStatus.PASSED else
               "This address exists, but the public record does not look like a residential rental.")
    limitations = [_REAL_ADDRESS_LIMITATION]
    if addr.unit and lookup.match_level != "UNIT":
        summary += f" The building matched; unit {addr.unit} itself could not be matched in the records."
        limitations.append("Only the building was matched, not the specific unit.")
    if lookup.housing_issues:
        summary += (f" {len(lookup.housing_issues)} housing-condition record(s) were found; these are shown "
                    "separately and are not scam indicators.")
    limitations += addr.notes
    return PropertyResult(
        status=status, availability=EvidenceAvailability.AVAILABLE, title=TITLE, summary=summary,
        evidence=ev.items, indicators=indicators, matched_record=rec, housing_issues=list(lookup.housing_issues),
        match_level=lookup.match_level if lookup.match_level in ("UNIT", "BUILDING") else "BUILDING",
        candidate_count=max(1, lookup.candidate_count), provenance=lookup.provenance, limitations=limitations)
