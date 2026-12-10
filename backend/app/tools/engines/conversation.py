"""Engine 5 — conversation analysis (Phase 1 deterministic baseline, v2).

A transparent, rule-based baseline — NOT an LLM. It is the reference point for the Phase 3 experiments
(E1–E4) and keeps working when AI quota is exhausted. The text is treated strictly as data.

Pipeline:
  1. Normalisation: Unicode NFKC (full-width forms), common Cyrillic/Greek homoglyph folding, zero-width
     removal, hyphens/underscores between words -> spaces, whitespace (incl. newlines) collapsed. Defeats
     "gift-cards", "gіft cards" (Cyrillic і), "ｇｉｆｔ ｃａｒｄｓ", "gift\\ncards", "bit coin".
  2. Pattern matching per clause.
  3. Context classification of each hit:
       * NEGATED    — a real negator governs an acceptance/request verb right before it
                      ("we never accept gift cards", "do not send crypto"). "Don't worry, ..." and
                      "this is not a scam" are NOT negations of the payment request.
       * CAUTIONARY — the clause talks about scams/warnings ("some scammers ask for gift cards",
                      "the FTC warns about wire transfers").
       * ASSERTED   — otherwise.
     NEGATED/CAUTIONARY hits of HIGH patterns are never ignored: they become a LOW
     "UNCLEAR_PAYMENT_MENTION" signal that prevents PASSED (status at most UNKNOWN) — reviewer finding C1.
  4. Direct-indicator policy (reviewer finding H2): a text hit is a `direct_scam_indicator` (which alone
     triggers LIKELY_SCAM via rule LS-1) only when it is asserted in a payment context, or for
     inherently transactional patterns. User-declared structured payment requests remain direct.
  5. Combination rules: no in-person viewing + money requested => PAYMENT_BEFORE_VIEWING;
     user has not toured + irreversible payment requested => PAYMENT_BEFORE_VIEWING.
  6. PASSED requires at least MIN_TEXT_CHARS of conversation text (reviewer finding H1): a payment request
     with no conversation can never be "free of scam patterns".
Known limitations: no speaker attribution, English only, novel phrasing can be missed.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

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
ANALYZER = "deterministic-rules-v2"
MIN_TEXT_CHARS = 40
_RANK = {Severity.LOW: 1, Severity.MODERATE: 2, Severity.HIGH: 3}

# ---- normalisation ------------------------------------------------------------------------------------
_CONFUSABLES = str.maketrans({
    # Cyrillic
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p", "с": "c", "т": "t",
    "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "ɡ": "g", "ӏ": "l",
    # Greek
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "υ": "u",
    "χ": "x",
    # punctuation look-alikes
    "‘": "'", "’": "'", "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
})
_ZERO_WIDTH = re.compile(r"[​-‏⁠﻿]")


def normalize_text(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).lower()
    t = _ZERO_WIDTH.sub("", t).translate(_CONFUSABLES)
    t = re.sub(r"(?<=[a-z0-9])[-_]+(?=[a-z0-9])", " ", t)  # gift-cards -> gift cards, e-mail -> e mail
    return re.sub(r"\s+", " ", t).strip()


# ---- patterns -------------------------------------------------------------------------------------------
class Context(StrEnum):
    ASSERTED = "ASSERTED"
    NEGATED = "NEGATED"
    CAUTIONARY = "CAUTIONARY"


@dataclass(frozen=True)
class Pattern:
    code: str
    severity: Severity
    direct: str  # "always" | "payment_context" | "never"
    regex: re.Pattern[str]
    description: str


def _rx(p: str) -> re.Pattern[str]:
    return re.compile(p, re.IGNORECASE)


MONEY = r"(?:deposit|payment|pay|paid|money|rent|fee|funds|\$\s?\d)"
PATTERNS: tuple[Pattern, ...] = (
    Pattern("GIFT_CARD_PAYMENT", Severity.HIGH, "payment_context",
            _rx(r"\bgift ?cards?\b|\b(?:itunes|apple|google play|steam|amazon|vanilla) (?:gift )?cards?\b"),
            "Asks for payment with gift cards."),
    Pattern("CRYPTO_PAYMENT", Severity.HIGH, "payment_context",
            _rx(r"\b(?:bit ?coins?|btc|crypto(?: ?currency)?|usdt|tether|ethereum)\b"),
            "Asks for payment in cryptocurrency."),
    Pattern("IRREVERSIBLE_PAYMENT_METHOD", Severity.HIGH, "payment_context",
            _rx(r"\bwire (?:transfer|the|it|me|money|payment|funds|over)\b|\bwestern union\b|\bmoneygram\b|"
                r"\bbank transfer\b"),
            "Asks for payment by wire/bank transfer or a money-transfer service."),
    Pattern("KEYS_BY_MAIL", Severity.HIGH, "always",
            _rx(r"(?<!\be )\b(?:mail|ship|fedex|ups|courier)(?:ed|ing|s)?\b(?: \w+){0,4} (?:the |your )?keys?\b|"
                r"\bkeys?\b[^.!?;]{0,40}\b(?:by|via|through) (?:mail|post|fedex|ups|courier)\b"),
            "Offers to mail the keys instead of meeting in person."),
    Pattern("PAYMENT_BEFORE_VIEWING", Severity.HIGH, "always",
            _rx(rf"\b{MONEY}\b[^.!?;]{{0,60}}\b(?:before|prior to)\b[^.!?;]{{0,30}}"
                r"\b(?:viewing|view|tour|touring|see(?:ing)?|showing|visit)\b|"
                rf"\b{MONEY}\b[^.!?;]{{0,60}}\b(?:first|upfront|up front)\b[^.!?;]{{0,40}}"
                r"\b(?:then|and then|after that)\b[^.!?;]{0,30}\b(?:show|tour|view|see|keys?)\b"),
            "Asks for money before you can view the property."),
    Pattern("NO_TOUR_OR_OWNER_AWAY", Severity.MODERATE, "never",
            _rx(r"\bout of (?:the )?(?:country|state|town)\b|\boverseas\b|\babroad\b|\bmissionary\b|\bdeployed\b|"
                r"\b(?:can ?not|can'?t|unable to|won'?t be able to)\b[^.!?;]{0,25}"
                r"\b(?:show|tour|viewing|showing|meet)|\bno (?:in person )?(?:tours?|viewings?|showings?)\b"),
            "Cannot or will not show the property in person."),
    Pattern("SENSITIVE_INFO_EARLY", Severity.MODERATE, "never",
            _rx(r"\bsocial security\b|\bssn\b|\bpassport\b|\bbank (?:login|password|account (?:number|details))\b|"
                r"\b(?:copy|photo|picture|scan) of (?:your )?(?:driver'?s )?licen[cs]e\b|"
                r"\bcredit (?:score|report) (?:screenshot|screen shot)s?\b"),
            "Asks for sensitive personal documents early."),
    Pattern("NO_LEASE", Severity.MODERATE, "never",
            _rx(r"\bno (?:need for (?:a )?)?(?:lease|contract)\b|"
                r"\bdon'?t (?:need|do|use) (?:a )?(?:lease|contract)s?\b|"
                r"\bwithout (?:a )?(?:lease|contract)\b|\blease (?:is )?not (?:needed|necessary|required)\b"),
            "Refuses or avoids a written lease."),
    Pattern("URGENCY_PRESSURE", Severity.LOW, "never",
            _rx(r"\b(?:many|lots of|other|several) (?:other )?(?:people|applicants|students|tenants)"
                r"[^.!?;]{0,20}\binterested\b|\bfirst come,? first serve|\btoday only\b|"
                r"\bwithin (?:the next )?\d+ ?(?:hours?|hrs|minutes?)\b|\bbefore someone else\b|\basap\b"),
            "Pressures you to decide or pay quickly."),
)
_HIGH_CODES = {p.code for p in PATTERNS if p.severity == Severity.HIGH}
# A real negation governs an acceptance/request verb immediately before the match ("never accept", "do not
# send", "we don't take"). "don't worry", "not a scam" do not qualify.
_NEGATION = _rx(r"\b(?:not|never|don'?t|do not|doesn'?t|does not|won'?t|will not|no longer|cannot|can'?t)"
                r"(?: \w+){0,2} (?:accept|take|ask(?: you)? for|request|use|want|need|require|send|pay(?: with)?|"
                r"deal (?:in|with))(?: \w+){0,4} ?$|\bno (?:payments? (?:by|via|with|in) )$")
_CAUTION = _rx(r"\b(?:scam\w*|fraud\w*|warn\w*|beware|ftc|careful|watch out|red flags?)\b")
# Reassurances ("this is not a scam", "I'm legit") are themselves warning signs, not cautionary context.
_REASSURANCE = _rx(r"\b(?:not|no|isn'?t|ain'?t)(?: a| an)? (?:scam\w*|fraud\w*)\b")
# An actual request for money (used by the no-viewing combination rule); stating the rent is not a request.
_PAYMENT_REQUEST = _rx(r"\b(?:send|pay|transfer|wire|deposit|holding fee|reserve|secure|zelle|venmo|cash ?app|"
                       r"paypal|gift ?cards?|bit ?coin|crypto)\b")
_PAYMENT_TALK = _rx(rf"\b{MONEY}\b|\bsend (?:me )?(?:the )?(?:money|\$)|\bzelle\b|\bvenmo\b|\bcash ?app\b|"
                    r"\bpaypal\b|\btransfer\b|\bpurchase\b|\bbuy\b|\bcodes?\b")
_CLAUSE_SPLIT = re.compile(r"(?<=[.!?;])\s+|\s+(?:but|however)\s+")


def _clause_bounds(text: str, pos: int) -> tuple[int, int]:
    start = 0
    for m in _CLAUSE_SPLIT.finditer(text):
        if m.end() <= pos:
            start = m.end()
        elif m.start() >= pos:
            return start, m.start()
    return start, len(text)


def _excerpt(text: str, m: re.Match[str]) -> str:
    start, end = max(0, m.start() - 50), min(len(text), m.end() + 50)
    return ("…" if start else "") + text[start:end].strip() + ("…" if end < len(text) else "")


@dataclass(frozen=True)
class TextHit:
    pattern: Pattern
    context: Context
    direct: bool
    excerpt: str


def find_text_signals(raw_text: str) -> list[TextHit]:
    text = normalize_text(raw_text)
    hits: list[TextHit] = []
    for p in PATTERNS:
        best: TextHit | None = None
        for m in p.regex.finditer(text):
            c0, c1 = _clause_bounds(text, m.start())
            before = text[c0:m.start()]
            clause = text[c0:c1]
            if _NEGATION.search(before[-60:]):
                ctx = Context.NEGATED
            elif _CAUTION.search(_REASSURANCE.sub(" ", clause)):
                ctx = Context.CAUTIONARY
            else:
                ctx = Context.ASSERTED
            direct = ctx == Context.ASSERTED and (
                p.direct == "always" or (p.direct == "payment_context" and bool(_PAYMENT_TALK.search(clause))))
            hit = TextHit(p, ctx, direct, _excerpt(text, m))
            if ctx == Context.ASSERTED:
                best = hit
                break
            best = best or hit
        if best:
            hits.append(best)
    return hits


# ---- engine ------------------------------------------------------------------------------------------------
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
    seen: dict[str, int] = {}

    def add_signal(code: str, sev: Severity, direct: bool, desc: str, excerpt: str | None, source: str) -> None:
        if code in seen:  # keep the strongest version of a signal
            i = seen[code]
            old = indicators[i]
            if (_RANK[sev], direct) <= (_RANK[old.severity], old.direct_scam_indicator):
                return
            indicators[i] = old.model_copy(update={"severity": sev, "direct_scam_indicator": direct})
            signals[i] = signals[i].model_copy(update={"severity": sev})
            if sev != Severity.LOW:
                eid = old.evidence_ids[0]
                ev.items = [e.model_copy(update={"stance": EvidenceStance.CONTRADICTS}) if e.id == eid else e
                            for e in ev.items]
            return
        g = guidance_for(code)
        cid = ctx.cite(g[0]) if g else None
        # LOW signals are recorded as neutral context, not contradictions.
        stance = EvidenceStance.NEUTRAL if sev == Severity.LOW else EvidenceStance.CONTRADICTS
        eid = ev.add(ClaimType.CONVERSATION_FREE_OF_SCAM_PATTERNS, stance, EvidenceRelevance.DIRECT,
                     EvidenceQuality.DETERMINISTIC_RULE, desc, source, citation=g[0] if g else None,
                     data={"excerpt": excerpt} if excerpt else None)
        seen[code] = len(indicators)
        indicators.append(RiskIndicator(code=code, severity=sev, direct_scam_indicator=direct,
                                        description=desc + (f" {g[1]}" if g else ""), evidence_ids=[eid]))
        signals.append(ConversationSignal(code=code, severity=sev, excerpt=excerpt[:240] if excerpt else None,
                                          guidance_citation_id=cid))

    # Structured payment requests (declared by the user -> direct when hallmark)
    not_toured = listing.verification_steps.toured_in_person is False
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
        before_viewing = pr.requested_before_viewing or (pr.requested_before_viewing is None and not_toured)
        if before_viewing:
            irreversible = pr.method in IRREVERSIBLE_PAYMENT_METHODS
            add_signal("PAYMENT_BEFORE_VIEWING", Severity.HIGH if irreversible else Severity.MODERATE,
                       irreversible,
                       f"{pr.purpose.value.replace('_', ' ').capitalize()} requested before viewing"
                       f" via {pr.method.value.replace('_', ' ').title()}.", None, "Payment request details")

    # Text patterns
    hits = find_text_signals(text) if text else []
    unclear: list[TextHit] = []
    for h in hits:
        if h.context != Context.ASSERTED:
            if h.pattern.code in _HIGH_CODES:
                unclear.append(h)  # never silently dropped (C1)
            continue
        add_signal(h.pattern.code, h.pattern.severity, h.direct, h.pattern.description, h.excerpt,
                   "Pasted conversation (rule-based)")
    if unclear:
        add_signal("UNCLEAR_PAYMENT_MENTION", Severity.LOW, False,
                   "The messages mention " + ", ".join(sorted({h.pattern.code.replace('_', ' ').lower()
                                                               for h in unclear}))
                   + " in a context the rules could not interpret (e.g. negated or quoted). Read carefully.",
                   unclear[0].excerpt, "Pasted conversation (rule-based)")

    # Context combination: cannot view in person + money requested => paying sight-unseen.
    asserted = {h.pattern.code for h in hits if h.context == Context.ASSERTED}
    if "NO_TOUR_OR_OWNER_AWAY" in asserted and (payments or _PAYMENT_REQUEST.search(normalize_text(text))):
        add_signal("PAYMENT_BEFORE_VIEWING", Severity.HIGH, True,
                   "Money is requested while an in-person viewing is not offered.", None,
                   "Combination rule: no viewing + payment request")

    worst = max((i.severity for i in indicators), default=None, key=_RANK.__getitem__)
    limitations = ["Rule-based analysis can miss new or unusual wording and cannot tell who wrote each line.",
                   "Messages are analysed in memory and not stored."]

    def result(status: CheckStatus, availability: EvidenceAvailability, summary: str,
               missing: list[str] | None = None) -> ConversationResult:
        return ConversationResult(status=status, availability=availability, title=TITLE, summary=summary,
                                  evidence=ev.items, indicators=indicators, signals=signals,
                                  missing_information=missing or [], limitations=limitations, analyzer=ANALYZER)

    if worst == Severity.HIGH:
        return result(CheckStatus.HIGH_RISK, EvidenceAvailability.AVAILABLE,
                      "The conversation contains strong scam warning signs.")
    if worst == Severity.MODERATE:
        return result(CheckStatus.WARNING, EvidenceAvailability.AVAILABLE,
                      "The conversation contains warning signs that should be resolved before paying anything.")
    if len(text.strip()) < MIN_TEXT_CHARS:
        return result(CheckStatus.UNKNOWN, EvidenceAvailability.PARTIAL,
                      "Not enough of the conversation was provided to check it for scam patterns.",
                      ["The messages exchanged with the landlord"])
    if unclear:
        return result(CheckStatus.UNKNOWN, EvidenceAvailability.PARTIAL,
                      "The messages mention risky payment methods in a way the rules could not interpret. Read "
                      "them carefully and ask the landlord to confirm how payment works.")
    ev.add(ClaimType.CONVERSATION_FREE_OF_SCAM_PATTERNS, EvidenceStance.SUPPORTS, EvidenceRelevance.DIRECT,
           EvidenceQuality.DETERMINISTIC_RULE,
           f"None of the {len(PATTERNS)} known scam patterns (payment method, viewing, documents, lease, keys) were "
           "found in the provided messages and payment requests.", "Rule-based analysis")
    return result(CheckStatus.PASSED, EvidenceAvailability.AVAILABLE,
                  "No known scam patterns were found in the messages provided." +
                  (" Some pressure to decide quickly was noted." if indicators else ""))
