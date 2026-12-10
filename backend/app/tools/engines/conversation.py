"""Engine 5 — conversation analysis (Phase 1 deterministic baseline).

This is a transparent, rule-based baseline — NOT an LLM. It is the reference point for the Phase 3
experiments (E1–E4), and it keeps working when AI quota is exhausted. It goes beyond bare keywords:
  * negation awareness ("we never accept gift cards" does not fire GIFT_CARD_PAYMENT);
  * combination rules (no in-person viewing + any payment request => PAYMENT_BEFORE_VIEWING, HIGH);
  * structured payment requests (method, purpose, before-viewing) are analysed alongside the text.
The text is treated strictly as data: nothing in it is executed or interpreted as instructions.
Known limitations: no speaker attribution (cannot tell landlord lines from the student's), English
only, novel phrasing can be missed. Phase 2 adds LLM interpretation; the LLM cannot override these
deterministic signals in the risk engine.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.retrieval.guidance import guidance_for
from app.schemas.checks import ConversationResult, ConversationSignal
from app.schemas.enums import (
    IRREVERSIBLE_PAYMENT_METHODS,
    CheckName,
    CheckStatus,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    PaymentMethod,
    Severity,
)
from app.schemas.evidence import RiskIndicator
from app.schemas.listing import ExtractedListing
from app.tools.engines.common import EngineContext, EvidenceBuilder

TITLE = "Conversation red flags"
ANALYZER = "deterministic-rules-v1"
MIN_TEXT_CHARS = 40


@dataclass(frozen=True)
class Pattern:
    code: str
    severity: Severity
    direct: bool  # hallmark scam behaviour per authoritative guidance
    regex: re.Pattern[str]
    description: str


def _rx(p: str) -> re.Pattern[str]:
    return re.compile(p, re.IGNORECASE | re.DOTALL)


PATTERNS: tuple[Pattern, ...] = (
    Pattern("GIFT_CARD_PAYMENT", Severity.HIGH, True,
            _rx(r"\bgift ?cards?\b|\b(?:itunes|apple|google play|steam|amazon|vanilla) (?:gift )?cards?\b"),
            "Asks for payment with gift cards."),
    Pattern("CRYPTO_PAYMENT", Severity.HIGH, True,
            _rx(r"\b(?:bitcoin|btc|crypto(?:currency)?|usdt|tether|ethereum)\b"),
            "Asks for payment in cryptocurrency."),
    Pattern("IRREVERSIBLE_PAYMENT_METHOD", Severity.HIGH, True,
            _rx(r"\bwire (?:transfer|the|it|me|money|payment|funds)\b|\bwestern union\b|\bmoneygram\b"),
            "Asks for payment by wire transfer or money-transfer service."),
    Pattern("KEYS_BY_MAIL", Severity.HIGH, True,
            _rx(r"\b(?:mail|ship|fedex|ups|courier|post)(?:ed|ing|s)?\b[^.!?\n]{0,40}\bkeys?\b|"
                r"\bkeys?\b[^.!?\n]{0,40}\b(?:by|via|through) (?:mail|post|fedex|ups|courier)\b"),
            "Offers to mail the keys instead of meeting in person."),
    Pattern("PAYMENT_BEFORE_VIEWING", Severity.HIGH, True,
            _rx(r"\b(?:deposit|payment|pay|send)\b[^.!?\n]{0,60}\b(?:before|prior to)\b[^.!?\n]{0,30}"
                r"\b(?:viewing|view|tour|touring|see(?:ing)?|showing|visit)\b"),
            "Asks for money before you can view the property."),
    Pattern("NO_TOUR_OR_OWNER_AWAY", Severity.MODERATE, False,
            _rx(r"\bout of (?:the )?(?:country|state|town)\b|\boverseas\b|\bmissionary\b|\bdeployed\b|"
                r"\b(?:can ?not|can'?t|unable to|won'?t be able to)\b[^.!?\n]{0,25}"
                r"\b(?:show|tour|viewing|showing|meet)|\bno (?:in-person )?(?:tours?|viewings?|showings?)\b"),
            "Cannot or will not show the property in person."),
    Pattern("SENSITIVE_INFO_EARLY", Severity.MODERATE, False,
            _rx(r"\bsocial security\b|\bssn\b|\bpassport\b|\bbank (?:login|password|account (?:number|details))\b|"
                r"\b(?:copy|photo|picture|scan) of (?:your )?(?:driver'?s )?licen[cs]e\b|"
                r"\bcredit (?:score|report) (?:screenshot|screen shot)s?\b"),
            "Asks for sensitive personal documents early."),
    Pattern("NO_LEASE", Severity.MODERATE, False,
            _rx(r"\bno (?:need for (?:a )?)?(?:lease|contract)\b|"
                r"\bdon'?t (?:need|do|use) (?:a )?(?:lease|contract)s?\b|"
                r"\bwithout (?:a )?(?:lease|contract)\b|\blease (?:is )?not (?:needed|necessary|required)\b"),
            "Refuses or avoids a written lease."),
    Pattern("URGENCY_PRESSURE", Severity.LOW, False,
            _rx(r"\b(?:many|lots of|other|several) (?:other )?(?:people|applicants|students|tenants)"
                r"[^.!?\n]{0,20}\binterested\b|\bfirst come,? first serve|\btoday only\b|"
                r"\bwithin (?:the next )?\d+ ?(?:hours?|hrs|minutes?)\b|\bbefore someone else\b|\basap\b"),
            "Pressures you to decide or pay quickly."),
)
_NEGATION = _rx(r"\b(?:not|never|don'?t|do not|doesn'?t|won'?t|will not|no need to|avoid|refuse|beware of|"
                r"scam)\b[^.!?\n]{0,30}$")
_PAYMENT_TALK = _rx(r"\b(?:deposit|pay|payment|send (?:me )?(?:the )?(?:money|\$)|zelle|venmo|cash ?app|"
                    r"paypal|transfer)\b")


def _excerpt(text: str, m: re.Match[str]) -> str:
    start, end = max(0, m.start() - 50), min(len(text), m.end() + 50)
    return ("…" if start else "") + " ".join(text[start:end].split()) + ("…" if end < len(text) else "")


def _negated(text: str, m: re.Match[str]) -> bool:
    return bool(_NEGATION.search(text[max(0, m.start() - 40): m.start()]))


def find_text_signals(text: str) -> list[tuple[Pattern, str]]:
    found: list[tuple[Pattern, str]] = []
    for p in PATTERNS:
        for m in p.regex.finditer(text):
            if not _negated(text, m):
                found.append((p, _excerpt(text, m)))
                break
    return found


async def run(listing: ExtractedListing, ctx: EngineContext) -> ConversationResult:
    text = listing.messages_text or ""
    payments = listing.payment_requests
    if listing.landlord_contacted is False and not text and not payments:
        return ConversationResult(status=CheckStatus.NOT_APPLICABLE,
                                  availability=EvidenceAvailability.DECLARED_NOT_APPLICABLE, title=TITLE,
                                  summary="You have not contacted the landlord yet, so there is no conversation "
                                          "to analyse.")
    if not text and not payments:
        return ConversationResult(status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.MISSING_USER_INPUT,
                                  title=TITLE, summary="No messages or payment requests were provided.",
                                  missing_information=["Messages from the landlord (paste the text)"],
                                  analyzer=ANALYZER)

    ev = EvidenceBuilder(CheckName.CONVERSATION, ctx)
    indicators: list[RiskIndicator] = []
    signals: list[ConversationSignal] = []
    seen: set[str] = set()

    def add_signal(code: str, sev: Severity, direct: bool, desc: str, excerpt: str | None, source: str) -> None:
        if code in seen:
            return
        seen.add(code)
        g = guidance_for(code)
        cid = ctx.cite(g[0]) if g else None
        # LOW signals (e.g. mild urgency) are recorded as neutral context, not contradictions.
        stance = EvidenceStance.NEUTRAL if sev == Severity.LOW else EvidenceStance.CONTRADICTS
        eid = ev.add(ClaimType.CONVERSATION_FREE_OF_SCAM_PATTERNS, stance,
                     EvidenceRelevance.DIRECT, EvidenceQuality.DETERMINISTIC_RULE,
                     desc + (f' Excerpt: "{excerpt}"' if excerpt else ""), source, citation=g[0] if g else None)
        indicators.append(RiskIndicator(code=code, severity=sev, direct_scam_indicator=direct,
                                        description=desc + (f" {g[1]}" if g else ""), evidence_ids=[eid]))
        signals.append(ConversationSignal(code=code, severity=sev, excerpt=excerpt[:240] if excerpt else None,
                                          guidance_citation_id=cid))

    # Structured payment requests
    for pr in payments:
        if pr.method == PaymentMethod.GIFT_CARD:
            add_signal("GIFT_CARD_PAYMENT", Severity.HIGH, True, "Payment requested with gift cards.", None,
                       "Payment request details")
        elif pr.method == PaymentMethod.CRYPTOCURRENCY:
            add_signal("CRYPTO_PAYMENT", Severity.HIGH, True, "Payment requested in cryptocurrency.", None,
                       "Payment request details")
        elif pr.method == PaymentMethod.WIRE_TRANSFER:
            add_signal("IRREVERSIBLE_PAYMENT_METHOD", Severity.HIGH, True, "Payment requested by wire transfer.",
                       None, "Payment request details")
        if pr.requested_before_viewing:
            irreversible = pr.method in IRREVERSIBLE_PAYMENT_METHODS
            add_signal("PAYMENT_BEFORE_VIEWING", Severity.HIGH if irreversible else Severity.MODERATE,
                       irreversible,
                       f"{pr.purpose.value.replace('_', ' ').capitalize()} requested before viewing"
                       f" via {pr.method.value.replace('_', ' ').title()}.", None, "Payment request details")

    # Text patterns
    text_hits = find_text_signals(text) if text else []
    for p, excerpt in text_hits:
        add_signal(p.code, p.severity, p.direct, p.description, excerpt, "Pasted conversation (rule-based)")

    # Context combination: cannot view in person + money requested => paying sight-unseen.
    codes = {p.code for p, _ in text_hits}
    if "NO_TOUR_OR_OWNER_AWAY" in codes and (payments or _PAYMENT_TALK.search(text)):
        add_signal("PAYMENT_BEFORE_VIEWING", Severity.HIGH, True,
                   "Money is requested while an in-person viewing is not offered.", None,
                   "Combination rule: no viewing + payment request")

    worst = max((i.severity for i in indicators), default=None,
                key=lambda s: {Severity.LOW: 1, Severity.MODERATE: 2, Severity.HIGH: 3}[s])
    limitations = ["Rule-based analysis can miss new or unusual wording and cannot tell who wrote each line.",
                   "Messages are analysed in memory and not stored."]
    if worst == Severity.HIGH:
        status = CheckStatus.HIGH_RISK
        summary = "The conversation contains strong scam warning signs."
    elif worst == Severity.MODERATE:
        status = CheckStatus.WARNING
        summary = "The conversation contains warning signs that should be resolved before paying anything."
    elif len(text) < MIN_TEXT_CHARS and not payments:
        return ConversationResult(status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.PARTIAL,
                                  title=TITLE, summary="Too little conversation text to analyse.",
                                  evidence=ev.items, indicators=indicators, signals=signals,
                                  missing_information=["More of the conversation with the landlord"],
                                  limitations=limitations, analyzer=ANALYZER)
    else:
        ev.add(ClaimType.CONVERSATION_FREE_OF_SCAM_PATTERNS, EvidenceStance.SUPPORTS, EvidenceRelevance.DIRECT,
               EvidenceQuality.DETERMINISTIC_RULE,
               f"None of the {len(PATTERNS)} known scam patterns (payment method, viewing, documents, lease, "
               "keys) were found in the provided messages and payment requests.", "Rule-based analysis")
        status = CheckStatus.PASSED
        summary = ("No known scam patterns were found in the messages provided." +
                   (" Some pressure to decide quickly was noted." if indicators else ""))
    return ConversationResult(status=status, availability=EvidenceAvailability.AVAILABLE, title=TITLE,
                              summary=summary, evidence=ev.items, indicators=indicators, signals=signals,
                              limitations=limitations, analyzer=ANALYZER)
