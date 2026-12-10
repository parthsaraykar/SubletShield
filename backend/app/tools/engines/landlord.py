"""Engine 2 — landlord authorization consistency.

Claim tested (primary): the person renting out the unit is authorized to do so, as confirmed through
an independent channel. Public records can only show *consistency*:
  * A matching owner name does NOT prove identity or authorization — scammers copy owner names from
    public records. A name match alone therefore never yields PASSED.
  * A mismatch does NOT prove fraud — tenants, subletters, brokers and managers legitimately differ
    from the record owner, and owners often hold property through LLCs or trusts.
Phase 2.0 (external review): PASSED requires a verification performed by a SubletShield-run
AuthorizationVerificationSource (INDEPENDENT_VERIFICATION evidence) and no contradiction with records. The
user's own verification steps are preserved as USER_ATTESTATION context but never upgraded to verification.
No live verification source exists yet, so in LIVE mode this check is UNKNOWN unless a contradiction is found.
"""
from __future__ import annotations

import re

from app.providers.base import AuthorizationVerificationSource
from app.retrieval.guidance import guidance_for
from app.schemas.checks import LandlordResult, PropertyRecord, PropertyResult
from app.schemas.enums import (
    CheckName,
    CheckStatus,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    LandlordRole,
    NameMatch,
    Severity,
)
from app.schemas.evidence import RiskIndicator
from app.schemas.listing import ExtractedListing
from app.tools.engines.common import EngineContext, EvidenceBuilder

TITLE = "Landlord authorization"
_ENTITY_MARKERS = re.compile(
    r"\b(LLC|L\.L\.C|INC|CORP|CORPORATION|CO|COMPANY|TRUST|TRUSTEE|TRUSTEES|TR|REALTY|PROPERTIES|"
    r"MANAGEMENT|MGMT|PARTNERS|LP|LLP|ASSOCIATES|HOLDINGS|UNIVERSITY|COLLEGE|AUTHORITY|CITY OF|"
    r"COMMONWEALTH OF|CONDOMINIUM|CONDO|ASSOC|ASSOCIATION|FUND|INVESTMENTS|GROUP|BANK)\b")
_STOP = {"MR", "MRS", "MS", "DR", "JR", "SR", "II", "III", "ET", "AL", "ETAL", "AND", "THE", "OF"}
_IDENTITY_LIMITATION = ("SubletShield cannot verify anyone's identity. A name that matches public records "
                        "does not prove the person you are talking to is that owner.")


def _tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[^A-Z]+", name.upper()) if len(t) >= 2 and t not in _STOP}


def compare_names(claimed: str, record_owner: str) -> NameMatch:
    """Conservative name comparison. Record names are often 'LAST FIRST' and may list co-owners."""
    if _ENTITY_MARKERS.search(record_owner.upper()):
        return NameMatch.NOT_COMPARABLE
    c, r = _tokens(claimed), _tokens(record_owner)
    if not c or not r:
        return NameMatch.UNKNOWN
    shared = {t for t in c & r if len(t) >= 3}
    if len(c) >= 2 and c <= r:
        return NameMatch.MATCH
    if shared:
        return NameMatch.PARTIAL
    return NameMatch.MISMATCH


async def run(listing: ExtractedListing, prop: PropertyResult, ctx: EngineContext,
              auth_source: AuthorizationVerificationSource | None = None) -> LandlordResult:
    role = listing.claimed_role
    name = listing.landlord_name
    steps = listing.verification_steps
    record: PropertyRecord | None = prop.matched_record
    ev = EvidenceBuilder(CheckName.LANDLORD, ctx)
    indicators: list[RiskIndicator] = []
    missing: list[str] = []
    limitations = [_IDENTITY_LIMITATION]
    name_match = NameMatch.UNKNOWN
    common = dict(title=TITLE, claimed_role=role, user_reported_verification=steps,
                  record_owner_name=record.owner_name if record else None)

    if not name and role == LandlordRole.UNKNOWN and steps.owner_confirmed_independently is None \
            and steps.toured_in_person is None:
        return LandlordResult(
            status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.MISSING_USER_INPUT,
            summary="No landlord name, role or verification steps were provided, so authorization could not be "
                    "assessed.",
            missing_information=["Landlord or agent name", "Their role (owner, broker, manager, tenant, subletter)"],
            limitations=limitations, **common)

    # --- 1. Public ownership consistency (never authorization, never identity) ----------------------
    if record is None or not record.owner_name:
        missing.append("Public ownership record (property lookup did not return an owner)")
    elif role in (LandlordRole.TENANT, LandlordRole.SUBLETTER):
        name_match = NameMatch.NOT_COMPARABLE
        ev.add(ClaimType.ROLE_CONSISTENT_WITH_RECORDS, EvidenceStance.NEUTRAL, EvidenceRelevance.INDIRECT,
               EvidenceQuality.OFFICIAL_RECORD,
               "A tenant or subletter is not expected to be the record owner; the owner's or management "
               "company's consent to sublet should be confirmed separately.", record.source_dataset)
        missing.append("Written confirmation that the owner/management permits this sublet")
    elif role in (LandlordRole.BROKER, LandlordRole.PROPERTY_MANAGER):
        name_match = NameMatch.NOT_COMPARABLE
        missing.append("Broker or property-manager licence/affiliation check (manual: Massachusetts "
                       "Division of Occupational Licensure 'Check a License')")
        limitations.append("Automated licence lookup is not available; the state website blocks automated "
                           "access, so this must be checked manually.")
    elif name:
        name_match = compare_names(name, record.owner_name)
        if name_match == NameMatch.MATCH:
            ev.add(ClaimType.ROLE_CONSISTENT_WITH_RECORDS, EvidenceStance.SUPPORTS, EvidenceRelevance.DIRECT,
                   EvidenceQuality.OFFICIAL_RECORD,
                   "The name given matches the owner in public records. This shows consistency only — it does not "
                   "show that the person you are talking to is that owner.", record.source_dataset)
        elif name_match == NameMatch.MISMATCH and role == LandlordRole.OWNER:
            eid = ev.add(ClaimType.ROLE_CONSISTENT_WITH_RECORDS, EvidenceStance.CONTRADICTS,
                         EvidenceRelevance.DIRECT, EvidenceQuality.OFFICIAL_RECORD,
                         "The person claims to be the owner, but the name does not match the owner in "
                         "public records.", record.source_dataset)
            indicators.append(RiskIndicator(
                code="OWNER_NAME_MISMATCH", severity=Severity.MODERATE, basis=["record:owner_name"],
                description="Claimed owner's name differs from the public ownership record. This is not proof "
                            "of fraud (records can be outdated or list a trust or co-owner), but should be "
                            "explained.", evidence_ids=[eid]))
        elif name_match in (NameMatch.PARTIAL, NameMatch.MISMATCH, NameMatch.NOT_COMPARABLE):
            ev.add(ClaimType.ROLE_CONSISTENT_WITH_RECORDS, EvidenceStance.NEUTRAL, EvidenceRelevance.INDIRECT,
                   EvidenceQuality.OFFICIAL_RECORD,
                   ("The record owner is an organization (e.g. LLC or trust), so a personal name cannot be "
                    "compared directly." if name_match == NameMatch.NOT_COMPARABLE else
                    f"Name comparison with the record owner was inconclusive ({name_match.value.lower()})."),
                   record.source_dataset)
    else:
        missing.append("Landlord or agent name")

    # --- 2. User-reported verification: preserved, never upgraded ---------------------------------
    reported = []
    if steps.owner_confirmed_independently:
        reported.append("confirming the rental with the owner or management using contact details you found "
                         "yourself")
    if steps.toured_in_person:
        reported.append("touring the unit in person")
    if reported:
        ev.add(ClaimType.USER_REPORTED_VERIFICATION, EvidenceStance.NEUTRAL, EvidenceRelevance.CONTEXTUAL,
               EvidenceQuality.USER_ATTESTATION,
               "You reported " + " and ".join(reported) + ". SubletShield has not verified this.",
               "Your answers")

    # --- 3. Independent verification by a SubletShield-run source -------------------------------------
    verified = False
    method = None
    if auth_source is not None:
        try:
            v = await auth_source.verify(name, role.value, record)
            if v.verified:
                verified, method = True, v.method
                ev.add(ClaimType.AUTHORIZATION_INDEPENDENTLY_CONFIRMED, EvidenceStance.SUPPORTS,
                       EvidenceRelevance.DIRECT, EvidenceQuality.INDEPENDENT_VERIFICATION,
                       f"Authorization independently verified: {v.method}.", v.source_name, citation=v.citation)
        except Exception as exc:  # noqa: BLE001 — unavailable verification leaves authorization unverified
            limitations.append(f"Authorization verification was unavailable ({type(exc).__name__}).")
    if not verified:
        missing.append("Independent verification of the landlord's authority to rent the unit (not available "
                       "automatically yet — see the questions below)")

    # --- Status ----------------------------------------------------------------------------------------
    if indicators:
        status = CheckStatus.WARNING
        summary = ("The person says they own the property, but their name does not match public ownership "
                   "records. Ask them to explain and confirm with the owner independently.")
    elif verified:
        status = CheckStatus.PASSED
        summary = (f"Authorization was independently verified ({method}). Identity is still not verified, and "
                   "nothing in the records we checked contradicts the landlord's stated role.")
    else:
        status = CheckStatus.UNKNOWN
        parts = ["SubletShield could not independently verify that this person may rent out the unit."]
        if name_match == NameMatch.MATCH:
            parts.append("The name matches public records, but scammers often copy owner names from public "
                         "records, so this does not confirm who you are dealing with.")
        if reported:
            parts.append("Your own verification steps are noted, but they are your report, not a check we "
                         "performed.")
        summary = " ".join(parts)
    if (g := guidance_for("VERIFY_OWNER")) is not None:
        limitations.append(g[1])
        ctx.cite(g[0])

    availability = (EvidenceAvailability.AVAILABLE if verified else
                    EvidenceAvailability.PARTIAL if ev.items else EvidenceAvailability.MISSING_USER_INPUT)
    return LandlordResult(
        status=status, availability=availability, summary=summary, evidence=ev.items, indicators=indicators,
        missing_information=missing, limitations=limitations, name_match=name_match,
        authorization_independently_verified=verified, authorization_verification_method=method, **common)
