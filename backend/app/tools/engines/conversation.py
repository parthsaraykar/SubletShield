"""Engine 5 — conversation analysis (v3: attributed turns + deterministic rules + contextual model).

Pipeline
  1. Turns: explicit turns, or pasted text split into turns with uncertainty-aware speaker attribution
     (app/tools/conversation_turns.py).
  2. Deterministic rules per turn (high-precision patterns, Unicode/homoglyph normalisation, clause context:
     ASSERTED / NEGATED / CAUTIONARY / QUESTION / HYPOTHETICAL).
       * STUDENT turns never produce risk indicators (external review: "Student: Can I pay with gift cards?").
       * Only LANDLORD turns with HIGH/MEDIUM attribution can produce *direct* scam indicators.
       * UNKNOWN/THIRD_PARTY speakers keep the severity but never a direct indicator (uncertainty preserved).
       * Non-asserted mentions of HIGH patterns become UNCLEAR_PAYMENT_MENTION (never ignored, never PASSED).
  3. Contextual model analysis (ContextualConversationAnalyzer) over attributed turns. Findings are validated:
     the turn must exist, the excerpt must occur in that turn, student turns are discarded. Model-only findings
     are never direct indicators.
  4. Status semantics (Phase 2.0):
       HIGH_RISK / WARNING  -> warning signs detected (rules and/or model)
       PASSED               -> NO warning signs detected by the rules AND by a completed contextual analysis,
                               with enough content. Claim: CONVERSATION_NO_WARNING_SIGNS_DETECTED. It never
                               means "safe".
       UNKNOWN              -> insufficient content, uncertain interpretation, or contextual analysis
                               unavailable (rules alone cannot establish PASSED).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

from app.providers.base import ContextualConversationAnalyzer, QuotaExhausted, SourceNotConfigured
from app.retrieval.guidance import guidance_for
from app.schemas.checks import ConversationResult, ConversationSignal
from app.schemas.enums import (
    IRREVERSIBLE_PAYMENT_METHODS,
    AnalysisStepStatus,
    AttributionConfidence,
    CheckName,
    CheckStatus,
    ClaimType,
    EvidenceAvailability,
    EvidenceQuality,
    EvidenceRelevance,
    EvidenceStance,
    PaymentMethod,
    Severity,
    SpeakerRole,
)
from app.schemas.evidence import RiskIndicator
from app.schemas.listing import ConversationTurn, ExtractedListing
from app.security.redaction import redact
from app.tools.engines.common import EngineContext, EvidenceBuilder

TITLE = "Conversation red flags"
ANALYZER = "deterministic-rules-v3.2"  # v3.1: fixes found on the dev adversarial set (see MASTER_PROGRESS_REPORT)
MIN_TEXT_CHARS = 40
_RANK = {Severity.LOW: 1, Severity.MODERATE: 2, Severity.HIGH: 3}

# ---- normalisation ------------------------------------------------------------------------------------
_CONFUSABLES = str.maketrans({
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p", "с": "c", "т": "t",
    "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s", "ԁ": "d", "ɡ": "g", "ӏ": "l",
    "α": "a", "β": "b", "ε": "e", "ι": "i", "κ": "k", "ν": "v", "ο": "o", "ρ": "p", "τ": "t", "υ": "u",
    "χ": "x", "‘": "'", "’": "'", "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-",
})
_ZERO_WIDTH = re.compile(r"[​-‏⁠﻿]")


def normalize_text(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).lower()
    t = _ZERO_WIDTH.sub("", t).translate(_CONFUSABLES)
    t = re.sub(r"(?<=[a-z0-9])[-_]+(?=[a-z0-9])", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    # Re-join spelled-out words: "b i t c o i n" (from B-I-T-C-O-I-N) -> "bitcoin"
    return re.sub(r"\b(?:[a-z] ){3,}[a-z]\b", lambda m: m.group(0).replace(" ", ""), t)


# ---- patterns -------------------------------------------------------------------------------------------
class Context(StrEnum):
    ASSERTED = "ASSERTED"
    NEGATED = "NEGATED"
    CAUTIONARY = "CAUTIONARY"
    QUESTION = "QUESTION"
    HYPOTHETICAL = "HYPOTHETICAL"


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
            _rx(r"\bgift ?cards?\b|\b(?:itunes|apple|google play|steam|amazon|vanilla) (?:gift )?cards?\b|"
                r"\bcodes? (?:on|from|off) the back of (?:the |a |your )?cards?\b|"
                r"\b(?:card|pin|redemption|claim|voucher) (?:codes?|numbers?)\b|\bscratch (?:off )?the back\b"),
            "Asks for payment with gift cards or card codes."),
    Pattern("CRYPTO_PAYMENT", Severity.HIGH, "payment_context",
            _rx(r"\b(?:bit ?coins?|btc|crypto(?: ?currency)?|usdt|tether|ethereum)\b"),
            "Asks for payment in cryptocurrency."),
    Pattern("IRREVERSIBLE_PAYMENT_METHOD", Severity.HIGH, "payment_context",
            _rx(r"\bwire (?:transfer|the|it|me|money|payment|funds|over)\b|\bwestern union\b|\bmoneygram\b"),
            "Asks for payment by wire transfer or a money-transfer service."),
    Pattern("BANK_TRANSFER", Severity.LOW, "never",
            _rx(r"\bbank transfer\b|\b(?:ach|direct) (?:transfer|deposit)\b"),
            "Mentions paying by bank transfer (common and legitimate after signing; risky before viewing)."),
    Pattern("P2P_NO_PROTECTION", Severity.MODERATE, "never",
            _rx(r"\bfriends (?:and|&) family\b|\bfriends and fam\b"),
            "Asks to use a peer-to-peer payment option without buyer protection."),
    Pattern("KEYS_BY_MAIL", Severity.MODERATE, "never",
            _rx(r"(?<!\be )\b(?:mail|ship|fedex|ups|courier)(?:ed|ing|s)?\b(?: \w+){0,4} (?:the |your )?keys?\b|"
                r"\bkeys?\b[^.!?;]{0,40}\b(?:by|via|through) (?:mail|post|fedex|ups|courier)\b"),
            "Offers to mail the keys instead of meeting in person."),
    Pattern("PAYMENT_BEFORE_VIEWING", Severity.HIGH, "always",
            _rx(rf"\b{MONEY}\b[^.!?;]{{0,60}}\b(?:before|prior to)\b[^.!?;]{{0,30}}"
                r"\b(?:viewing|view|tour|touring|see(?:ing)?|showing|visit|reserve|hold)\b|"
                rf"\b{MONEY}\b[^.!?;]{{0,60}}\b(?:first|upfront|up front)\b[^.!?;]{{0,40}}"
                r"\b(?:then|and then|after that)\b[^.!?;]{0,30}"
                r"\b(?:show(?:ing)?|tour(?:ing)?|view(?:ing)?|see|keys?)\b|"
                r"\b(?:send|pay|transfer|zelle|venmo)\b[^.!?;]{0,60}\bthen\b[^.!?;]{0,30}"
                r"\b(?:schedule|arrange|book|set up)\b[^.!?;]{0,20}\b(?:tour|showing|viewing|visit)\b|"
                r"\b(?:send|give)(?: me)? (?:the )?codes?\b[^.!?;]{0,40}\bbefore\b"),
            "Asks for money before you can view the property."),
    Pattern("NO_TOUR_OR_OWNER_AWAY", Severity.MODERATE, "never",
            _rx(r"\bout of (?:the )?(?:country|state|town)\b|\boverseas\b|\babroad\b|\bmissionary\b|\bdeployed\b|"
                r"\b(?:can ?not|can'?t|unable to|won'?t be able to)\b[^.!?;]{0,25}"
                r"\b(?:show|tour|viewing|showing|meet)|\bno (?:in person )?(?:tours?|viewings?|showings?)\b|"
                r"\b(?:nobody|no one|no body) (?:can|is able to|will|could) (?:show|tour|let you in)\b|"
                r"\bno need to (?:tour|see|view|visit)\b|\b(?:never|don'?t|do not) do (?:tours|showings|viewings)\b"),
            "Cannot or will not show the property in person."),
    # p2.2 (dev eval d-s3): no legitimate landlord needs online-banking credentials — credential theft, direct.
    Pattern("BANK_CREDENTIALS_REQUEST", Severity.HIGH, "always",
            _rx(r"\b(?:online |internet |mobile )?bank(?:ing)? (?:login|log-in|password|credentials|username and "
                r"password|pin)\b|\b(?:login|password|credentials) (?:for|to|of) (?:your )?(?:online )?bank(?:ing)?\b"),
            "Asks for your online-banking login or password."),
    Pattern("SENSITIVE_INFO_EARLY", Severity.MODERATE, "never",
            _rx(r"\bsocial security\b|\bssn\b|\bpassport\b|\bbank account (?:number|details)\b|"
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
_PATTERN_BY_CODE = {p.code: p for p in PATTERNS}
_HIGH_CODES = {p.code for p in PATTERNS if p.severity == Severity.HIGH}
_NEGATION = _rx(r"\b(?:not|never|don'?t|do not|doesn'?t|does not|won'?t|will not|no longer|cannot|can'?t)"
                r"(?: \w+){0,2} (?:accept|take|ask(?: you)? for|request|use|want|need|require|send|pay(?: with)?|"
                r"deal (?:in|with))(?:[ ,]+\w+){0,6},? ?$|\bno (?:payments? (?:by|via|with|in) )$")
# Credential-specific negation (review H1): only when the negated verb DIRECTLY governs the credential phrase
# ("never share your bank login"). A general broadening of _NEGATION let scammers hide payment requests behind
# "don't give it to anyone else, send gift card codes".
_CRED_NEGATION = _rx(r"\b(?:never|don'?t|do not|not|won'?t|will not)\s+(?:share|give|send|provide|enter|tell|type)"
                     r"(?:\s+(?:me|us|anyone|your|the|my|our)){0,2}\s*$")
_INSTRUCTION_BREAK = _rx(r",\s*(?=(?:please |now |then |and )?(?:send|pay|buy|wire|transfer|give|text|zelle|venmo|"
                         r"mail|get|purchase|deposit)\b)|\bjust\b|\binstead\b")
_REFUSAL = _rx(r"^(?:absolutely not|no way|definitely not|no,? (?:i|we) (?:don'?t|do not|won'?t))\b")
_CAUTION = _rx(r"\b(?:scam\w*|fraud\w*|warn\w*|beware|ftc|careful|watch out|red flags?)\b")
_REASSURANCE = _rx(r"\b(?:not|no|isn'?t|ain'?t)(?: a| an)? (?:scam\w*|fraud\w*)\b")
_HYPOTHETICAL = _rx(r"\b(?:if (?:you|i|we)|would (?:you|it)|could (?:i|we)|can (?:i|we)|is it ok(?:ay)? (?:if|to))\b")
_PAYMENT_TALK = _rx(rf"\b{MONEY}\b|\bsend (?:me )?(?:the )?(?:money|\$)|\bzelle\b|\bvenmo\b|\bcash ?app\b|"
                    r"\bpaypal\b|\btransfer\b|\bpurchase\b|\bbuy\b|\bcodes?\b|\breserve\b")
_PAYMENT_REQUEST = _rx(r"\b(?:send|pay|payment|paid|transfer|wire|deposit|holding fee|reserve|secure|zelle|venmo|"
                       r"cash ?app|paypal|gift ?cards?|bit ?coin|crypto|codes?)\b")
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
            before, clause = text[c0:m.start()], text[c0:c1]
            # Review H1: a negation must not reach across a new instruction ("don't give it to anyone else, SEND
            # gift card codes"; "won't need anything else, JUST send ..."). Lists after a negation stay negated
            # ("we do not accept wire, gift cards or crypto": the comma is not followed by an imperative).
            neg_before = _INSTRUCTION_BREAK.split(before)[-1]
            if _NEGATION.search(neg_before[-60:]) or _REFUSAL.search(clause) or (
                    p.code == "BANK_CREDENTIALS_REQUEST" and _CRED_NEGATION.search(neg_before[-40:])):
                ctx = Context.NEGATED
            elif _CAUTION.search(_REASSURANCE.sub(" ", clause)):
                ctx = Context.CAUTIONARY
            elif clause.rstrip().endswith("?"):
                ctx = Context.QUESTION
            elif _HYPOTHETICAL.search(before):
                ctx = Context.HYPOTHETICAL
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


def _trusted_landlord(turn: ConversationTurn) -> bool:
    return turn.speaker == SpeakerRole.LANDLORD and turn.attribution_confidence in (
        AttributionConfidence.HIGH, AttributionConfidence.MEDIUM)


# ---- engine ------------------------------------------------------------------------------------------------
async def run(listing: ExtractedListing, analyzer: ContextualConversationAnalyzer | None,
              ctx: EngineContext) -> ConversationResult:
    turns = listing.turns
    payments = listing.payment_requests
    if listing.landlord_contacted is False and not turns and not payments:
        return ConversationResult(status=CheckStatus.NOT_APPLICABLE,
                                  availability=EvidenceAvailability.DECLARED_NOT_APPLICABLE, title=TITLE,
                                  summary="You have not contacted the landlord yet, so there is no conversation "
                                          "to analyse.")
    if not turns and not payments:
        return ConversationResult(status=CheckStatus.UNKNOWN, availability=EvidenceAvailability.MISSING_USER_INPUT,
                                  title=TITLE, summary="No messages or payment requests were provided.",
                                  missing_information=["Messages from the landlord (paste the text)"],
                                  analyzer=ANALYZER)

    ev = EvidenceBuilder(CheckName.CONVERSATION, ctx)
    indicators: list[RiskIndicator] = []
    signals: list[ConversationSignal] = []
    seen: dict[str, int] = {}

    def add_signal(code: str, sev: Severity, direct: bool, desc: str, excerpt: str | None, source: str, *,
                   basis: str, turn: ConversationTurn | None = None, context: str = "ASSERTED",
                   detected_by: str = "RULES", legit: str | None = None, verify: str | None = None,
                   escalates: bool = True) -> None:
        if code in seen:
            i = seen[code]
            old = indicators[i]
            merged_basis = sorted(set(old.basis) | {basis})
            by = signals[i].detected_by
            if by != detected_by and {by, detected_by} <= {"RULES", "MODEL", "RULES+MODEL"}:
                by = "RULES+MODEL"
            stronger = (_RANK[sev], direct) > (_RANK[old.severity], old.direct_scam_indicator)
            indicators[i] = old.model_copy(update={
                "basis": merged_basis, "counts_for_escalation": old.counts_for_escalation or escalates,
                **({"severity": sev, "direct_scam_indicator": direct} if stronger else {})})
            signals[i] = signals[i].model_copy(update={"detected_by": by, **({"severity": sev} if stronger else {})})
            if stronger and sev != Severity.LOW:
                eid = old.evidence_ids[0]
                ev.items = [e.model_copy(update={"stance": EvidenceStance.CONTRADICTS}) if e.id == eid else e
                            for e in ev.items]
            return
        g = guidance_for(code)
        cid = ctx.cite(g[0]) if g else None
        stance = EvidenceStance.NEUTRAL if sev == Severity.LOW else EvidenceStance.CONTRADICTS
        quality = EvidenceQuality.MODEL_INFERENCE if detected_by == "MODEL" else EvidenceQuality.DETERMINISTIC_RULE
        eid = ev.add(ClaimType.CONVERSATION_NO_WARNING_SIGNS_DETECTED, stance, EvidenceRelevance.DIRECT, quality,
                     desc, source, citation=g[0] if g else None,
                     data={k: v for k, v in {"excerpt": excerpt, "turn_id": turn.id if turn else None}.items() if v})
        seen[code] = len(indicators)
        indicators.append(RiskIndicator(code=code, severity=sev, direct_scam_indicator=direct,
                                        description=desc + (f" {g[1]}" if g else ""), evidence_ids=[eid],
                                        basis=[basis], counts_for_escalation=escalates))
        signals.append(ConversationSignal(
            code=code, severity=sev, excerpt=excerpt[:240] if excerpt else None, guidance_citation_id=cid,
            turn_id=turn.id if turn else None, speaker=turn.speaker if turn else SpeakerRole.LANDLORD,
            context=context, detected_by=detected_by, legitimate_interpretation=legit,
            verification_recommendation=verify))

    # 1. Structured payment requests (the user reports the landlord asked for this)
    not_toured = listing.verification_steps.toured_in_person is False
    for n, pr in enumerate(payments):
        basis = f"payment_request:{n}"
        if pr.method == PaymentMethod.GIFT_CARD:
            add_signal("GIFT_CARD_PAYMENT", Severity.HIGH, True, "Payment requested with gift cards.", None,
                       "Payment request details", basis=basis, detected_by="STRUCTURED_INPUT")
        elif pr.method == PaymentMethod.CRYPTOCURRENCY:
            add_signal("CRYPTO_PAYMENT", Severity.HIGH, True, "Payment requested in cryptocurrency.", None,
                       "Payment request details", basis=basis, detected_by="STRUCTURED_INPUT")
        elif pr.method == PaymentMethod.WIRE_TRANSFER:
            add_signal("IRREVERSIBLE_PAYMENT_METHOD", Severity.HIGH, True, "Payment requested by wire transfer.",
                       None, "Payment request details", basis=basis, detected_by="STRUCTURED_INPUT")
        before_viewing = pr.requested_before_viewing or (pr.requested_before_viewing is None and not_toured)
        if before_viewing:
            irreversible = pr.method in IRREVERSIBLE_PAYMENT_METHODS
            add_signal("PAYMENT_BEFORE_VIEWING", Severity.HIGH if irreversible else Severity.MODERATE, irreversible,
                       f"{pr.purpose.value.replace('_', ' ').capitalize()} requested before viewing"
                       f" via {pr.method.value.replace('_', ' ').title()}.", None, "Payment request details",
                       basis=basis, detected_by="STRUCTURED_INPUT")

    # 2. Deterministic rules per attributed turn
    unclear: list[tuple[TextHit, ConversationTurn]] = []
    asserted_by_landlord: set[str] = set()
    asserted_any: set[str] = set()
    landlord_payment_talk = False
    for t in turns:
        if t.speaker == SpeakerRole.STUDENT:
            # The student's own words are never evidence against the landlord. But an ASSERTED high-risk request
            # inside a student turn suggests mis-attribution, so it blocks PASSED (UNCLEAR), never escalates.
            for h in find_text_signals(t.content):
                if h.context == Context.ASSERTED and h.pattern.code in _HIGH_CODES:
                    unclear.append((h, t))
            continue
        trusted = _trusted_landlord(t)
        if trusted and _PAYMENT_REQUEST.search(normalize_text(t.content)):
            landlord_payment_talk = True
        for h in find_text_signals(t.content):
            if h.context != Context.ASSERTED:
                if h.pattern.code in _HIGH_CODES:
                    unclear.append((h, t))
                continue
            asserted_any.add(h.pattern.code)
            if trusted:
                asserted_by_landlord.add(h.pattern.code)
            who = "the landlord" if trusted else "an unidentified speaker"
            add_signal(h.pattern.code, h.pattern.severity, h.direct and trusted,
                       h.pattern.description + ("" if trusted else f" (said by {who}; attribution uncertain)"),
                       h.excerpt, "Conversation rules", basis=f"turn:{t.id}", turn=t, context=h.context.value,
                       escalates=trusted)
    if unclear:
        h0, t0 = unclear[0]
        add_signal("UNCLEAR_PAYMENT_MENTION", Severity.LOW, False,
                   "The messages mention " + ", ".join(sorted({h.pattern.code.replace('_', ' ').lower()
                                                               for h, _ in unclear}))
                   + " in a context the rules could not interpret (negated, quoted, a question or hypothetical).",
                   h0.excerpt, "Conversation rules", basis=f"turn:{t0.id}", turn=t0, context=h0.context.value,
                   escalates=False)

    # 3. Combination rules (landlord-attributed, or user-reported payment requests)
    payment_requested = bool(payments) or landlord_payment_talk
    if "NO_TOUR_OR_OWNER_AWAY" in asserted_by_landlord and payment_requested:
        add_signal("PAYMENT_BEFORE_VIEWING", Severity.HIGH, True,
                   "Money is requested while an in-person viewing is not offered.", None,
                   "Combination rule: no viewing + payment request", basis="combination:no_tour+payment")
    no_tour = "NO_TOUR_OR_OWNER_AWAY" in asserted_by_landlord
    if "KEYS_BY_MAIL" in asserted_by_landlord and (payment_requested or no_tour):
        add_signal("KEYS_BY_MAIL", Severity.HIGH, True,
                   "Keys would be mailed after payment, so you would pay without seeing the unit.", None,
                   "Combination rule: keys by mail + payment/no viewing", basis="combination:keys+payment")
    if "BANK_TRANSFER" in asserted_by_landlord and ("NO_TOUR_OR_OWNER_AWAY" in asserted_by_landlord or not_toured):
        add_signal("PAYMENT_BEFORE_VIEWING", Severity.HIGH, True,
                   "A bank transfer is requested before you have been able to view the unit.", None,
                   "Combination rule: bank transfer + no viewing", basis="combination:bank+no_tour")

    # 4. Contextual model analysis
    model_status, model_id = AnalysisStepStatus.NOT_REQUESTED, None
    model_findings = 0
    model_complete = False
    no_consent = bool(turns) and analyzer is None
    if turns and analyzer is not None:
        try:
            analysis = await analyzer.analyze(turns)
            model_status, model_id = AnalysisStepStatus.COMPLETED, analysis.model_id
            model_complete = analysis.complete
            by_id = {t.id: t for t in turns}
            for f in analysis.findings:
                t = by_id.get(f.turn_id)
                if t is None or t.speaker == SpeakerRole.STUDENT:
                    continue
                ex = normalize_text(f.excerpt)
                if len(ex) < 12 or len(ex.split()) < 3 or (ex not in normalize_text(t.content)
                                                            and ex not in normalize_text(redact(t.content).text)):
                    continue  # invented or trivial quote -> rejected
                code = f.code if re.fullmatch(r"[A-Z0-9_]{2,60}", f.code) else "CONTEXTUAL_WARNING_SIGN"
                if code in _PATTERN_BY_CODE and not _PATTERN_BY_CODE[code].regex.search(ex):
                    continue  # quote does not contain the claimed warning sign (Phase 2 review H4)
                # Model-only observations are capped at MODERATE and never escalate the verdict.
                sev = Severity.MODERATE if f.severity.upper() in ("HIGH", "MODERATE") else Severity.LOW
                desc = (_PATTERN_BY_CODE[code].description if code in _PATTERN_BY_CODE
                        else "The contextual analysis flagged a possible warning sign.")
                add_signal(code, sev, False, desc + " (contextual model observation)", f.excerpt[:240],
                           f"Contextual analysis ({analysis.model_id})", basis=f"turn:{t.id}", turn=t,
                           context=f.context.upper()[:20] or "ASSERTED", detected_by="MODEL",
                           legit=f.legitimate_interpretation, verify=f.verification_recommendation, escalates=False)
                model_findings += 1
        except SourceNotConfigured:
            model_status = AnalysisStepStatus.NOT_CONFIGURED
        except QuotaExhausted:
            model_status = AnalysisStepStatus.QUOTA_EXHAUSTED
        except Exception:  # noqa: BLE001 — model failure never becomes a pass
            model_status = AnalysisStepStatus.FAILED

    worst = max((i.severity for i in indicators), default=None, key=_RANK.__getitem__)
    limitations = ["Rule-based analysis can miss new or unusual wording; speaker attribution depends on labels.",
                   "Messages are analysed in memory and not stored."]
    if no_consent:
        limitations.append("Contextual AI analysis was not performed because you did not consent to external AI "
                           "processing; only known patterns were checked.")
    elif model_status != AnalysisStepStatus.COMPLETED:
        limitations.append("Contextual (AI) analysis did not run "
                           f"({model_status.value.replace('_', ' ').lower()}); only known patterns were checked.")

    def result(status: CheckStatus, availability: EvidenceAvailability, summary: str,
               missing: list[str] | None = None) -> ConversationResult:
        return ConversationResult(status=status, availability=availability, title=TITLE, summary=summary,
                                  evidence=ev.items, indicators=indicators, signals=signals,
                                  missing_information=missing or [], limitations=limitations, analyzer=ANALYZER,
                                  rules_status=AnalysisStepStatus.COMPLETED, model_status=model_status,
                                  model_id=model_id, turns=list(turns))

    if worst == Severity.HIGH:
        return result(CheckStatus.HIGH_RISK, EvidenceAvailability.AVAILABLE,
                      "The conversation contains strong scam warning signs.")
    if worst == Severity.MODERATE:
        return result(CheckStatus.WARNING, EvidenceAvailability.AVAILABLE,
                      "The conversation contains warning signs that should be resolved before paying anything.")
    landlord_text = sum(len(t.content) for t in turns if t.speaker != SpeakerRole.STUDENT)
    if landlord_text < MIN_TEXT_CHARS:
        return result(CheckStatus.UNKNOWN, EvidenceAvailability.INSUFFICIENT_CONTENT,
                      "Not enough of the landlord's messages were provided to check them for warning signs.",
                      ["The messages written by the landlord"])
    if unclear:
        return result(CheckStatus.UNKNOWN, EvidenceAvailability.UNCERTAIN_INTERPRETATION,
                      "The messages mention risky payment methods in a way that could not be interpreted reliably. "
                      "Read them carefully and ask the landlord to confirm how payment works.")
    if model_status == AnalysisStepStatus.COMPLETED and not model_complete:
        return result(CheckStatus.UNKNOWN, EvidenceAvailability.PARTIAL,
                      "The contextual analysis could only review part of this long conversation, so it cannot be "
                      "marked as free of warning signs.")
    if no_consent:
        return result(CheckStatus.UNKNOWN, EvidenceAvailability.CONSENT_NOT_GIVEN,
                      "No known warning patterns were detected by the rule-based check. Contextual AI analysis was "
                      "not performed because you did not consent to external AI processing, so this does not show "
                      "that the conversation is safe.")
    if model_status != AnalysisStepStatus.COMPLETED:
        availability = {AnalysisStepStatus.NOT_CONFIGURED: EvidenceAvailability.NOT_CONFIGURED,
                        AnalysisStepStatus.QUOTA_EXHAUSTED: EvidenceAvailability.QUOTA_EXHAUSTED}.get(
            model_status, EvidenceAvailability.SOURCE_ERROR)
        return result(CheckStatus.UNKNOWN, availability,
                      "No known warning patterns were detected by the rule-based check. Contextual analysis was not "
                      "available, so this does not show that the conversation is safe.")
    ev.add(ClaimType.CONVERSATION_NO_WARNING_SIGNS_DETECTED, EvidenceStance.SUPPORTS, EvidenceRelevance.DIRECT,
           EvidenceQuality.DETERMINISTIC_RULE,
           f"The deterministic rules ({len(PATTERNS)} known warning patterns) found none.", "Conversation rules")
    ev.add(ClaimType.CONVERSATION_NO_WARNING_SIGNS_DETECTED, EvidenceStance.SUPPORTS, EvidenceRelevance.DIRECT,
           EvidenceQuality.MODEL_INFERENCE,
           f"The contextual analysis ({model_id}) reported no warning signs.", "Contextual analysis")
    return result(CheckStatus.PASSED, EvidenceAvailability.AVAILABLE,
                  "No warning signs were detected by the rules or the contextual analysis. This does not prove the "
                  "conversation is safe." + (" Some pressure to decide quickly was noted." if indicators else ""))
