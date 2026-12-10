"""Authoritative consumer-protection guidance used to explain findings.

Phase 1 implementation: a small curated table keyed by signal code (deterministic retrieval).
This is NOT yet semantic RAG. Phase 2 replaces the lookup with pgvector retrieval over
knowledge_chunks (bge-small-en-v1.5, 384-d, exact search) while keeping this module's interface.

Only sources that were actually fetched and verified are cited. The FTC page was verified on
2026-12-10 (title "Rental Listing Scams"; dated June 2026). Strings are paraphrases unless in quotes;
quoted fragments were checked verbatim on 2026-12-10. The FTC page does NOT mention mailing keys or
leases; for those signals we quote only the FTC's general advice and say so (no invented attribution).
"""
from __future__ import annotations

from app.schemas.evidence import Citation

FTC_RENTAL_SCAMS = Citation(
    id="ftc_rental_listing_scams",
    title="Rental Listing Scams",
    publisher="U.S. Federal Trade Commission (consumer.ftc.gov)",
    url="https://consumer.ftc.gov/articles/rental-listing-scams",
    accessed="2026-12-10",
)

GUIDANCE_CITATIONS: dict[str, Citation] = {FTC_RENTAL_SCAMS.id: FTC_RENTAL_SCAMS}

# signal code -> (citation id, plain-English guidance paraphrase)
_GUIDANCE: dict[str, tuple[str, str]] = {
    "IRREVERSIBLE_PAYMENT_METHOD": (FTC_RENTAL_SCAMS.id,
        "The FTC warns that requests to pay by wire transfer, gift card or cryptocurrency are a sign of a "
        "rental scam; that money is hard to get back."),
    "GIFT_CARD_PAYMENT": (FTC_RENTAL_SCAMS.id,
        "The FTC says that if someone insists you can only pay with wire transfers, gift cards or "
        "cryptocurrency, it is a scam."),
    "CRYPTO_PAYMENT": (FTC_RENTAL_SCAMS.id,
        "The FTC warns that requests to pay with cryptocurrency are a sign of a rental scam."),
    "PAYMENT_BEFORE_VIEWING": (FTC_RENTAL_SCAMS.id,
        "The FTC advises: \"If you can, look at the property before you sign or pay.\""),
    "NO_TOUR_OR_OWNER_AWAY": (FTC_RENTAL_SCAMS.id,
        "The FTC notes that scammers often say they are out of the country or otherwise cannot show the "
        "unit in person."),
    "URGENCY_PRESSURE": (FTC_RENTAL_SCAMS.id,
        "The FTC advises: \"If anyone pressures you to make a decision quickly, walk away.\""),
    "SENSITIVE_INFO_EARLY": (FTC_RENTAL_SCAMS.id,
        "The FTC warns that scammers may ask for your Social Security number, a photo of your driver's "
        "license or pay stubs through an application, and may ask for screenshots of your credit score."),
    "BELOW_MARKET_RENT": (FTC_RENTAL_SCAMS.id,
        "The FTC lists rent that is much cheaper than similar places in the area as a possible warning "
        "sign; it is not proof of a scam on its own."),
    "KEYS_BY_MAIL": (FTC_RENTAL_SCAMS.id,
        "An offer to mail keys after payment means paying without seeing the unit. The FTC's general "
        "advice: \"If you can, look at the property before you sign or pay.\""),
    "NO_LEASE": (FTC_RENTAL_SCAMS.id,
        "Paying without a written agreement leaves you with little proof of what was promised. The FTC's "
        "general advice: \"If you can, look at the property before you sign or pay.\""),
    "VERIFY_OWNER": (FTC_RENTAL_SCAMS.id,
        "The FTC suggests private renters search city tax assessment records to learn who owns a "
        "property, then check the landlord's ID matches those records."),
}


def guidance_for(signal_code: str) -> tuple[Citation, str] | None:
    hit = _GUIDANCE.get(signal_code)
    if hit is None:
        return None
    cid, text = hit
    return GUIDANCE_CITATIONS[cid], text
