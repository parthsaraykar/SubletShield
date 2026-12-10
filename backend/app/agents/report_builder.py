"""Grounded report text built from typed results with templates (no LLM in Phase 1).

Every sentence is derived from check results, fired rules or verified guidance, so the report cannot
claim anything the evidence does not support. Phase 2 may add LLM-written explanations, which must
pass citation validation and can never change the verdict.
"""

from __future__ import annotations

from app.schemas.enums import CheckStatus, LandlordRole, NameMatch, RiskVerdict
from app.schemas.report import Checks, FiredRule

HEADLINES = {
    RiskVerdict.CHECKS_PASSED: "No warning signs found in the checks we could run",
    RiskVerdict.CAUTION: "Proceed with caution",
    RiskVerdict.LIKELY_SCAM: "High risk: strong signs of a rental scam",
}

GENERAL_LIMITATIONS = [
    "SubletShield is an automated screening tool. It is not legal advice and is not affiliated with the City of "
    "Boston, the FTC or any government agency.",
    "No result guarantees that a listing is legitimate, and a high-risk result is a risk assessment based on "
    "warning signs — not an accusation against any person.",
    "Results depend on the information you provided and on public data that may be incomplete or out of date.",
]


def explanation(verdict: RiskVerdict, fired: list[FiredRule], checks: Checks) -> str:
    if verdict == RiskVerdict.CHECKS_PASSED:
        found: list[str] = []
        if checks.property.status == CheckStatus.PASSED:
            found.append("the address matches a public property record")
        if checks.landlord.status == CheckStatus.PASSED:
            found.append("the landlord's authorization was independently verified")
        conv = checks.conversation.status
        if conv == CheckStatus.PASSED:
            found.append("no warning signs were detected in the messages by the rules or the contextual analysis")
        elif conv == CheckStatus.NOT_APPLICABLE:
            found.append("there is no conversation to check yet because you have not contacted the landlord")
        text = "The checks that could be run did not find warning signs: " + "; ".join(found) + "."
        not_checked = [c.title.lower() for c in checks.all() if c.status == CheckStatus.UNKNOWN]
        if not_checked:
            text += " Not checked: " + ", ".join(not_checked) + "."
        return text + " This is not a guarantee — keep following the safety steps below."
    reasons = [f.description for f in fired if f.effect == verdict]
    concerns = [
        f"{c.title}: {c.summary}" for c in checks.all() if c.status in (CheckStatus.HIGH_RISK, CheckStatus.WARNING)
    ]
    unverified = [c.title for c in checks.all() if c.critical and c.status == CheckStatus.UNKNOWN]
    parts = []
    if verdict == RiskVerdict.LIKELY_SCAM:
        parts.append(
            "This listing shows warning signs that commonly appear in rental scams. This is an automated "
            "risk assessment, not a finding that any person committed fraud."
        )
    else:
        parts.append("Some checks raised concerns or could not be completed, so this listing has not been verified.")
    parts.append("Why: " + " ".join(reasons))
    if concerns:
        parts.append("Concerns found — " + " ".join(concerns))
    if unverified:
        parts.append("Not yet verified: " + ", ".join(unverified) + ".")
    return " ".join(parts)


def questions_for_landlord(checks: Checks) -> list[str]:
    q: list[str] = []
    ll, prop, rent = checks.landlord, checks.property, checks.rent
    conv_codes = {s.code for s in checks.conversation.signals}
    if prop.status in (CheckStatus.WARNING, CheckStatus.UNKNOWN):
        q.append("What is the exact address, including the unit number?")
    if ll.claimed_role in (LandlordRole.TENANT, LandlordRole.SUBLETTER):
        q.append(
            "Does the owner or management company allow this sublet? Can I see the original lease and their "
            "written permission?"
        )
    elif ll.name_match == NameMatch.MISMATCH:
        q.append(
            "City records list a different owner. Are you the owner, a manager or a tenant? Can the owner "
            "confirm this rental to me directly?"
        )
    elif ll.status != CheckStatus.PASSED:
        q.append(
            "Can you show photo ID that matches the owner named in city property records, or put me in touch "
            "with the management company?"
        )
    if rent.status in (CheckStatus.HIGH_RISK, CheckStatus.WARNING):
        q.append("The rent is well below similar places nearby. Why is it priced this way, and what is included?")
    if conv_codes & {"NO_TOUR_OR_OWNER_AWAY", "PAYMENT_BEFORE_VIEWING", "KEYS_BY_MAIL"} or checks.image.applicable:
        q.append(
            "Can I see the unit in person (or on a live video call where you unlock the door) before paying anything?"
        )
    if conv_codes & {"GIFT_CARD_PAYMENT", "CRYPTO_PAYMENT", "IRREVERSIBLE_PAYMENT_METHOD", "PAYMENT_BEFORE_VIEWING"}:
        q.append("Can I pay by check or another traceable method after signing a written lease?")
    if "NO_LEASE" in conv_codes or checks.conversation.status != CheckStatus.PASSED:
        q.append("Will we sign a written lease before I pay any money?")
    return list(dict.fromkeys(q))


def next_actions(verdict: RiskVerdict, checks: Checks) -> list[str]:
    if verdict == RiskVerdict.LIKELY_SCAM:
        actions = [
            "Do not send money, gift cards, cryptocurrency or personal documents.",
            "If you already paid, contact your bank or payment app right away and ask about reversing the payment.",
            "Report the listing to the website where it was posted, to the FTC at ReportFraud.ftc.gov, to the "
            "Massachusetts Attorney General's office and to local police.",
        ]
    elif verdict == RiskVerdict.CAUTION:
        actions = [
            "Do not pay anything until the open questions below are answered.",
            "Look up the address in the City of Boston's property assessment records and compare the owner with "
            "the person you are dealing with.",
            "Contact the owner or management company using contact details you find yourself, not those in the "
            "listing.",
        ]
    else:
        actions = [
            "Still view the unit in person before paying.",
            "Sign a written lease before paying, and keep copies of all messages and receipts.",
            "Pay with a traceable method (for example a check made out to the owner or management company).",
        ]
    if checks.image.status == CheckStatus.UNKNOWN:
        actions.append("Run a reverse image search on the listing photos to see if they appear with another address.")
    if checks.landlord.claimed_role in (LandlordRole.BROKER, LandlordRole.PROPERTY_MANAGER):
        actions.append("Check the broker's licence with the Massachusetts Division of Occupational Licensure.")
    return actions


def limitations(checks: Checks, fixture: bool) -> list[str]:
    items = list(GENERAL_LIMITATIONS)
    for c in checks.all():
        items.extend(x for x in c.limitations if x not in items)
    if fixture:
        items.insert(0, "This is a demonstration built from fictional data. No real verification was performed.")
    return items
