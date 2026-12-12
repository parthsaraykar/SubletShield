"""Atomic claim extraction (deterministic). The generator's claim list is NOT trusted:
* every segment is re-split into sentences; each sentence is its own claim (no hidden multi-sentence prose);
* claim features (numbers, money, percentages, legal terms, payment terms, listing-specific reference) are
  re-derived from the text; a segment declared CONVERSATIONAL/QUESTION is only exempt from verification if the
  text really is conversational / a question and carries none of those features.
"""

from __future__ import annotations

import re

from app.agents.validation.schemas import Claim, StructuredAnswer

_CITE = re.compile(r"\s*\[(?:E|R)?\d{1,2}\]")
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")
NUM = re.compile(r"\d")
MONEY = re.compile(r"\$\s?\d|\b\d[\d,]*(?:\.\d+)?\s?(?:dollars?|usd)\b", re.I)
PERCENT = re.compile(r"\d\s?%|\bpercent\b", re.I)
LEGAL = re.compile(
    r"\b(?:illegal|unlawful|statutes?|laws?|legal|legally|requires?|required|entitled|sue|damages|penalt(?:y|ies)|"
    r"rights?|must)\b",
    re.I,
)
PAYMENT = re.compile(r"\b(?:pay|paying|send|transfer|wire|zelle|venmo|cash ?app|buy|purchase|deposit)\b", re.I)
# A specific listing / landlord / payment referenced as a particular one (not "a landlord", not "landlords").
SPECIFIC_REF = re.compile(
    r"\b(?:the|this|that|your|his|her|their)\s+(?:(?:rental|advertised|posted|listed|new|current|same|whole|"
    r"entire|private|shared)\s+)?(?:landlord|owner|apartment|unit|room|listing|property|building|address|"
    r"lease|sublet|sublease|deposit|rent|place|subletter|agent|broker|house|home|flat|studio)\b",
    re.I,
)
# Generic subject markers (checked only in the SUBJECT, i.e. before the assertive verb: "a swimming pool" in the
# predicate must not make "The apartment comes with a swimming pool" generic).
GENERIC_HEAD = re.compile(
    r"\b(?:if|when|whenever|unless|any|a|an|every|landlords|tenants|renters|students|scammers|whether)\b", re.I
)
# Normative / hedged statements anywhere in the sentence are guidance, not assertions about a particular listing.
NORMATIVE = re.compile(
    r"\b(?:must|should|can|cannot|can'?t|may|might|could|would|required|allowed|typically|usually|often|generally|"
    r"commonly|never|always)\b",
    re.I,
)
ASSERTIVE = re.compile(
    r"\b(?:is|are|was|were|has|have|had|comes with|come with|includes?|included|been|owns|signed|"
    r"offers?|features?|provides?)\b",
    re.I,
)
CONVERSATIONAL = re.compile(
    r"^(?:good question|great question|thanks|thank you|here(?:'s| is) what|in short|to summari[sz]e|hope this "
    r"helps|let me know|i hope)\b",
    re.I,
)


def strip_markers(text: str) -> str:
    return _CITE.sub("", text).strip()


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT.split(strip_markers(text)) if s.strip()]


def features(text: str) -> list[str]:
    f = []
    if NUM.search(text):
        f.append("NUMERIC")
    if MONEY.search(text):
        f.append("MONEY")
    if PERCENT.search(text):
        f.append("PERCENT")
    if LEGAL.search(text):
        f.append("LEGAL")
    if PAYMENT.search(text):
        f.append("PAYMENT")
    if is_listing_specific(text):
        f.append("LISTING_SPECIFIC")
    return f


_DEFINITIONAL = re.compile(  # "the lease is the document you sign ..." (category noun), not "is the verified owner"
    r"^\W*(?:the|this|that|your)\s+\w+(?:'s)?\s+(?:is|are|means)\s+(?:a|an|the)\s+(?:document|agreement|contract|"
    r"person|someone|term|amount|sum|payment|fee|process|step|way|place|money)\b",
    re.I,
)
_NORMATIVE_EXTRA = re.compile(r"\b(?:has to|have to|needs? to|is required|are required|supposed to)\b", re.I)
# Fixed allow-list of conversational sentences that may skip verification (review V2-H2). Nothing else is exempt.
CONVERSATIONAL_ALLOW = {
    "good question.",
    "good question!",
    "great question.",
    "great question!",
    "here is what the sources say.",
    "here's what the sources say.",
    "here is what i found.",
    "here's what i found.",
    "i hope this helps.",
    "hope this helps.",
    "in short:",
    "to summarize:",
}


# Local validation fix L-4 (2026-12-12): protective imperative verbs in sentence-initial position. Payment and other
# safety wording is checked separately by the safety layer, so "Pay the landlord ..." is never exempted here.
_PROTECTIVE_IMPERATIVE = re.compile(
    r"^\W*(?:check|ask|read|review|request|confirm|verify|compare|inspect|visit|see|view|tour|search|contact|call|"
    r"meet|keep|get|obtain|look at)\W+$",
    re.I,
)


def is_listing_specific(text: str) -> bool:
    """An assertion about a particular landlord / listing (review V2-H1: no copula verb required). A definite
    reference ("the/this/your landlord, apartment, lease, ...") is listing-specific unless the sentence is generic
    ("if a landlord ..."), normative ("must / should / has to"), definitional ("the lease is the document ..."),
    or attributed to the user's report."""
    m = SPECIFIC_REF.search(text)
    if not m or not re.match(
        r"^\W*(?:(?:and|but|also|however|so|still|meanwhile|yes|no)\W+)?(?:\w+\W+){0,1}$", text[: m.start()], re.I
    ):
        return False  # only a definite reference in SUBJECT position (first words) makes it listing-specific
    head = text[: m.start()]
    if re.match(r"^\W*[A-Za-z]+ing\W+$", head):
        return False  # P-8: gerund subject ("Seeing the place ...", "Signing the lease ...") = a generic activity
    if _PROTECTIVE_IMPERATIVE.match(head):
        return False  # L-4: "Check the lease and ask the landlord ..." is a recommendation, not a fact about a listing
    if GENERIC_HEAD.search(head) or NORMATIVE.search(text) or _NORMATIVE_EXTRA.search(text):
        return False
    if _DEFINITIONAL.search(text):
        return False
    return not re.search(r"\b(?:your|the) (?:report|results?|analysis|investigation)\b", text, re.I)


def extract_claims(answer: StructuredAnswer) -> list[Claim]:
    claims: list[Claim] = []
    for seg in answer.segments:
        for k, sentence in enumerate(split_sentences(seg.text) or [strip_markers(seg.text)], start=1):
            feats = features(sentence)
            exempt = sentence.strip().lower() in CONVERSATIONAL_ALLOW  # questions and all other text are material
            scope = "LISTING_SPECIFIC" if "LISTING_SPECIFIC" in feats and seg.scope == "GENERAL_GUIDANCE" else seg.scope
            claims.append(
                Claim(
                    id=f"{seg.id}.{k}",
                    segment_id=seg.id,
                    text=sentence,
                    declared_type=seg.claim_type,
                    scope=scope,
                    evidence_ids=list(dict.fromkeys(seg.evidence_ids)),
                    material=not exempt,
                    features=feats,
                )
            )
    return claims
