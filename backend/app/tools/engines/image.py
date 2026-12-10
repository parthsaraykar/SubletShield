"""Engine 4 — image verification.

Claim tested: the listing photos are not reused elsewhere with a different address.
  * Only an INTERNET-scale reverse image search with no conflicting matches can establish PASSED.
  * A local perceptual-duplicate search (our own corpus only) is INDIRECT: no local match says little.
  * Search unavailable / not configured / requires unapproved billing -> UNKNOWN.
  * NOT_APPLICABLE only when the user states the listing has no photos.
We never scrape or bypass website restrictions to search images.
"""
from __future__ import annotations

from app.providers.base import ImageSearchSource, ImageSearchStatus
from app.schemas.checks import ImageResult
from app.schemas.enums import (
    CheckName,
    CheckStatus,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    ImageSearchScope,
    Severity,
)
from app.schemas.evidence import RiskIndicator
from app.schemas.listing import ExtractedListing
from app.tools.engines.common import EngineContext, EvidenceBuilder, availability_for_error

TITLE = "Photo reuse check"
_SCOPE_LIMITATION = ("Reverse image search only finds photos that search engines have indexed; photos that "
                     "are not found may still be copied. Not finding a match does not show the photos are authentic.")


async def run(listing: ExtractedListing, source: ImageSearchSource, ctx: EngineContext,
              images: list[bytes] | None = None) -> ImageResult:
    if listing.listing_has_photos is False:
        return ImageResult(status=CheckStatus.NOT_APPLICABLE,
                           availability=EvidenceAvailability.DECLARED_NOT_APPLICABLE, title=TITLE,
                           summary="You indicated the listing has no photos, so there was nothing to check.",
                           limitations=["Listings without photos deserve extra care: ask for a live video "
                                        "tour or an in-person viewing."])
    try:
        result = await source.search(images or [], listing.address)
    except Exception as exc:  # noqa: BLE001
        availability, msg = availability_for_error(exc)
        return ImageResult(status=CheckStatus.UNKNOWN, availability=availability, title=TITLE,
                           summary=f"Photos could not be checked for reuse. {msg}", error=msg,
                           missing_information=["Reverse image search of the listing photos"],
                           limitations=["You can manually run a reverse image search on the listing photos "
                                        "to see if they appear with a different address."])

    ev = EvidenceBuilder(CheckName.IMAGE, ctx)
    internet = result.scope == ImageSearchScope.INTERNET_REVERSE_SEARCH
    conflicting = [m for m in result.matches if m.conflicting_address]
    indicators: list[RiskIndicator] = []
    limitations = [_SCOPE_LIMITATION] if internet else [
        "Only a local duplicate check was run; it cannot see photos elsewhere on the internet."]

    if conflicting:
        eid = ev.add(ClaimType.IMAGES_NOT_REUSED_ELSEWHERE, EvidenceStance.CONTRADICTS, EvidenceRelevance.DIRECT,
                     EvidenceQuality.SEARCH_SERVICE,
                     f"{len(conflicting)} matching photo(s) found on pages associated with a different address.",
                     result.source_name, citation=result.citation,
                     data={"conflicting_addresses": [m.associated_address for m in conflicting][:5]})
        indicators.append(RiskIndicator(
            code="PHOTOS_AT_OTHER_ADDRESS", severity=Severity.HIGH, evidence_ids=[eid], basis=["image_search"],
            description="Listing photos appear elsewhere with a different address — a common sign of a "
                        "copied listing."))
        status, availability = CheckStatus.HIGH_RISK, EvidenceAvailability.AVAILABLE
        summary = "Some listing photos appear online with a different address. The listing may be copied."
    elif internet:
        ev.add(ClaimType.IMAGES_NOT_REUSED_ELSEWHERE, EvidenceStance.SUPPORTS, EvidenceRelevance.DIRECT,
               EvidenceQuality.SEARCH_SERVICE,
               (f"Reverse image search of {result.images_checked} photo(s) found no pages with a conflicting "
                "address." + (f" {len(result.matches)} match(es) were for the same address."
                              if result.status == ImageSearchStatus.MATCHES else "")),
               result.source_name, citation=result.citation)
        status, availability = CheckStatus.PASSED, EvidenceAvailability.AVAILABLE
        summary = "We did not find these photos listed elsewhere with a different address."
    else:
        ev.add(ClaimType.IMAGES_NOT_REUSED_ELSEWHERE, EvidenceStance.NEUTRAL, EvidenceRelevance.INDIRECT,
               EvidenceQuality.SEARCH_SERVICE, "No duplicates found in the local photo corpus.",
               result.source_name, citation=result.citation)
        status, availability = CheckStatus.UNKNOWN, EvidenceAvailability.PARTIAL
        summary = "Only a limited local check was possible; internet-wide photo reuse was not checked."

    return ImageResult(status=status, availability=availability, title=TITLE, summary=summary, evidence=ev.items,
                       indicators=indicators, limitations=limitations, search_scope=result.scope,
                       images_checked=result.images_checked, matches=list(result.matches))
