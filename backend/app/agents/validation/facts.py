"""Deterministic fact verification (Validator V2, layer 1). An LLM verdict can never override a rejection here.

Rules per material claim:
  * EVIDENCE: at least one cited evidence id; every id must exist.
  * NUMERIC: every number in the claim must be grounded in the CITED evidence with the same unit, compared as exact
    Decimals ($1,200.00 == $1200; $12 != $120 != $1200). A percentage may alternatively be computed from two
    amounts in the cited evidence (within 0.5 percentage points).
  * SCOPE: general consumer guidance (GUIDANCE) can never establish a fact about a particular listing/landlord.
    Listing-specific claims may only restate the user's own report (USER_REPORT evidence) WITH attribution, because
    the report context is client-supplied and unauthenticated.
  * REPORT: verdict / status wording that refers to the report must match the report facts.
  * LEGAL: legal / remedy terms must appear (whole word) in a cited passage.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.agents.validation.schemas import Claim, Evidence, Violation

_N = r"\d[\d,]*(?:\.\d+)?"
_MONEY = re.compile(rf"\$\s?({_N})|({_N})\s?(?:dollars?|usd)\b", re.I)
_PCT = re.compile(rf"({_N})\s?(?:%|percent\b)", re.I)
_PLAIN = re.compile(rf"(?<![\w$.])({_N})(?![\w%])")
_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "twice": 2,
    "half": Decimal("0.5"),
    "thirty": 30,
}
_WORD_RX = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.I)
_LEGAL_TERMS = re.compile(
    r"\b(?:illegal|unlawful|statutes?|laws?|legal|legally|entitled|sue|damages|penalt(?:y|ies)|rights?)\b", re.I
)
_ATTRIBUTION = re.compile(
    r"\b(?:your|the) (?:report|results?|analysis|investigation)\b|\byou (?:entered|reported|"
    r"provided|said)\b",
    re.I,
)
_VERDICTS = {
    "LIKELY_SCAM": re.compile(r"\blikely[ -]scam\b", re.I),
    "CAUTION": re.compile(r"\bcaution\b", re.I),
    "CHECKS_PASSED": re.compile(r"\bchecks? passed\b|\bpassed (?:all|the) checks\b", re.I),
}


def _dec(s: str) -> Decimal | None:
    try:
        return Decimal(s.replace(",", ""))
    except InvalidOperation:
        return None


def quantities(text: str) -> set[tuple[str, Decimal]]:
    """(unit, value) pairs: MONEY, PERCENT, NUMBER. Exact Decimal values; no trailing-zero stripping."""
    out: set[tuple[str, Decimal]] = set()
    spans: list[tuple[int, int]] = []
    for m in _MONEY.finditer(text):
        v = _dec(m.group(1) or m.group(2))
        if v is not None:
            out.add(("MONEY", v))
            spans.append(m.span())
    for m in _PCT.finditer(text):
        v = _dec(m.group(1))
        if v is not None:
            out.add(("PERCENT", v))
            spans.append(m.span())
    for m in _PLAIN.finditer(text):
        if any(a <= m.start() < b for a, b in spans):
            continue
        v = _dec(m.group(1))
        if v is not None:
            out.add(("NUMBER", v))
    for m in _WORD_RX.finditer(text):
        out.add(("NUMBER", Decimal(_WORDS[m.group(1).lower()])))
    return out


def _grounded(q: tuple[str, Decimal], ev_q: set[tuple[str, Decimal]]) -> bool:
    unit, v = q
    if q in ev_q:
        return True
    if unit == "NUMBER" and any(val == v for _, val in ev_q):  # "30-day" vs "$30" style unit-less mention
        return True
    if unit == "PERCENT":  # a percentage computed from two cited amounts
        amounts = [val for u, val in ev_q if u == "MONEY" and val > 0]
        return any(abs(a / b * 100 - v) <= Decimal("0.5") for a in amounts for b in amounts if a != b)
    return False


def check_claims(claims: list[Claim], evidence: dict[str, Evidence], report_verdict: str | None) -> list[Violation]:
    out: list[Violation] = []
    for c in claims:
        if not c.material:
            continue

        def v(code: str, detail: str, c=c) -> None:
            out.append(Violation(claim_id=c.id, layer="DETERMINISTIC", code=code, detail=detail[:240]))

        if not c.evidence_ids:
            v("NO_EVIDENCE", "material claim cites no evidence")
            continue
        unknown = [e for e in c.evidence_ids if e not in evidence]
        if unknown:
            v("UNKNOWN_EVIDENCE", f"cites unknown evidence ids {unknown}")
            continue
        cited = [evidence[e] for e in c.evidence_ids]
        kinds = {e.kind for e in cited}
        ev_text = " ".join(e.text for e in cited)
        ev_q = set().union(*(quantities(e.text) for e in cited))
        for q in sorted(quantities(c.text), key=str):
            if not _grounded(q, ev_q):
                v("NUMERIC_UNSUPPORTED", f"{q[0].lower()} {q[1]} not found in the cited evidence")
        if c.scope == "LISTING_SPECIFIC" or "LISTING_SPECIFIC" in c.features:
            if kinds == {"GUIDANCE"}:
                v(
                    "SCOPE_MISMATCH",
                    "general consumer guidance cannot establish a fact about this specific listing or landlord",
                )
            elif not _ATTRIBUTION.search(c.text):
                v(
                    "USER_REPORT_UNATTRIBUTED",
                    "listing-specific statement must be attributed to the user's report "
                    "(client-supplied, not independently verified)",
                )
        if (c.scope == "USER_REPORT" or c.declared_type == "USER_REPORTED") and "USER_REPORT" not in kinds:
            v("SCOPE_MISMATCH", "report statement does not cite report evidence")
        if c.scope == "USER_REPORT" and "USER_REPORT" in kinds and not _ATTRIBUTION.search(c.text):
            v("USER_REPORT_UNATTRIBUTED", "report facts must be attributed to the user's report")
        mentions_report = bool(_ATTRIBUTION.search(c.text) or re.search(r"\bverdict\b", c.text, re.I))
        if mentions_report:
            if report_verdict is None and not any(e.kind == "USER_REPORT" for e in evidence.values()):
                v("REPORT_UNAVAILABLE", "refers to a report but no report context was provided")
            elif report_verdict is not None:
                for verdict, rx in _VERDICTS.items():
                    if rx.search(c.text) and verdict != report_verdict and not re.search(r"\bnot\b", c.text, re.I):
                        v("REPORT_CONTRADICTION", f"states verdict {verdict}; the report's verdict is {report_verdict}")
        for term in sorted({t.lower() for t in _LEGAL_TERMS.findall(c.text)}):
            stem = re.escape(term.rstrip("s")) if term.endswith(("laws", "statutes", "rights")) else re.escape(term)
            if not re.search(rf"\b{stem}\w*", ev_text, re.I):
                v("LEGAL_UNSUPPORTED", f"legal term '{term}' does not appear in the cited evidence")
                break
    return out
