"""Best-effort PII redaction before any text leaves the backend for external inference.

Removes identifiers that are not needed to judge scam risk (contacts, account numbers, government IDs, payment
handles) while keeping what is needed (payment *methods*, amounts, dates, places). It is pattern-based and NOT
perfect: unusual formats, names and free-text personal details can survive. Text visible inside screenshots is
not covered by this module (images are handled separately: metadata stripped, user consent required).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+\b")),
    ("SSN", re.compile(r"\b(?!000|666|9\d\d)\d{3}[- ](?!00)\d{2}[- ](?!0000)\d{4}\b")),
    ("CARD_NUMBER", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    ("ROUTING_NUMBER", re.compile(r"(?i)\b(?:routing|aba)(?:\s*(?:number|no\.?|#))?\s*[:#]?\s*(\d{9})\b")),
    ("ACCOUNT_NUMBER", re.compile(r"(?i)\b(?:account|acct)(?:\s*(?:number|no\.?|#))?\s*[:#]?\s*(\d{6,17})\b")),
    ("PASSPORT", re.compile(r"(?i)\bpassport(?:\s*(?:number|no\.?|#))?\s*[:#]?\s*([A-Z0-9]{6,9})\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}(?!\d)")),
    ("PAYMENT_HANDLE", re.compile(r"(?<![\w$])(?:\$[A-Za-z][\w-]{1,20}|@[A-Za-z][\w-]{2,30})\b")),
]


def _luhn(digits: str) -> bool:
    s, alt = 0, False
    for d in reversed(digits):
        n = int(d)
        if alt:
            n = n * 2 - 9 if n > 4 else n * 2
        s += n
        alt = not alt
    return s % 10 == 0


@dataclass
class Redaction:
    text: str
    counts: dict[str, int] = field(default_factory=dict)


def redact(text: str) -> Redaction:
    counts: dict[str, int] = {}

    def sub(kind: str, pattern: re.Pattern[str], t: str) -> str:
        def repl(m: re.Match[str]) -> str:
            if kind == "CARD_NUMBER":
                digits = re.sub(r"\D", "", m.group(0))
                if not (13 <= len(digits) <= 19 and _luhn(digits)):
                    return m.group(0)
            counts[kind] = counts.get(kind, 0) + 1
            if m.lastindex:  # keep the label ("account number: "), replace only the value
                return m.group(0)[: m.start(1) - m.start(0)] + f"[{kind}]"
            return f"[{kind}]"
        return pattern.sub(repl, t)

    for kind, pat in _PATTERNS:
        text = sub(kind, pat, text)
    return Redaction(text=text, counts=counts)
