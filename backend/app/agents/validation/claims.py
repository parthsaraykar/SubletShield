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
    r"\b(?:the|this|that|your|his|her|their)\s+(?:landlord|owner|apartment|unit|room|listing|property|building|"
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


def is_listing_specific(text: str) -> bool:
    """An assertion about a particular landlord/listing ("The apartment comes with a pool", "The landlord has been
    verified", "The deposit amount is $12") rather than general guidance ("If a landlord asks...")."""
    m = ASSERTIVE.search(text)
    if not m:
        return False
    head = text[: m.start()]
    return bool(SPECIFIC_REF.search(head) and not GENERIC_HEAD.search(head) and not NORMATIVE.search(text))


def extract_claims(answer: StructuredAnswer) -> list[Claim]:
    claims: list[Claim] = []
    for seg in answer.segments:
        for k, sentence in enumerate(split_sentences(seg.text) or [strip_markers(seg.text)], start=1):
            feats = features(sentence)
            is_question = sentence.rstrip().endswith("?")
            conversational = bool(CONVERSATIONAL.search(sentence)) and len(sentence.split()) <= 12
            exempt = (
                (seg.claim_type == "QUESTION" and is_question)
                or (seg.claim_type == "CONVERSATIONAL" and conversational)
            ) and not ({"NUMERIC", "LEGAL", "PAYMENT", "LISTING_SPECIFIC"} & set(feats))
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
