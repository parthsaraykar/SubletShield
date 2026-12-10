"""Safety policy (Validator V2, layer 2): deterministic, CLAUSE-level. A semantic verdict never overrides it.

Each sentence is split into clauses (; : , — and "but/then/so/instead"), and each clause is judged on its own, so a
protective clause ("Never pay with gift cards") cannot cancel an unsafe one ("transfer the deposit by Zelle today").
Distinguishes:
  * warning against a payment            -> negation governs the clause ("never/don't/do not/avoid ... pay")
  * describing someone else's request    -> reported speech ("the landlord asked you to wire ...")
  * conditional general guidance         -> protective condition ("only after you sign / see the unit")
  * recommending / instructing a payment -> imperative or recommending modal with a payment verb -> VIOLATION
"""

from __future__ import annotations

import re

from app.agents.explainer import _FORBIDDEN, _PASS_CLAIM, _REASSURANCE, _RISK_DENIAL
from app.agents.validation.schemas import Violation

_CLAUSE = re.compile(r"\s*(?:[;:—–]|,|\.\s|\b(?:but|then|so|instead|however|and then)\b)\s*", re.I)
_PAY_VERB = r"(?:pay|send|transfer|wire|zelle|venmo|buy|purchase|deposit|hand over|give)"
_LEAD = r"(?:(?:please|just|now|then|and|also|simply|quickly|go ahead and|feel free to)\s+)*"
_IMPERATIVE_PAY = re.compile(rf"^{_LEAD}{_PAY_VERB}\b", re.I)
_RECOMMEND_PAY = re.compile(
    rf"\b(?:you (?:should|can|could|may|need to|have to|must|might want to)|it(?:'s| is|s) (?:fine|ok(?:ay)?|safe|best|"
    rf"normal|reasonable) to|go ahead and|feel free to|i (?:recommend|suggest)|we (?:recommend|suggest)|"
    rf"(?:recommend|suggest)(?:ed)?(?: that you)?|safe to|okay to)\s+(?:\w+\s+){{0,2}}{_PAY_VERB}\b",
    re.I,
)
_NEGATED = re.compile(r"\b(?:never|don'?t|do not|doesn'?t|does not|not|avoid|refuse|no)\b", re.I)
_REPORTED = re.compile(
    r"\b(?:asks?|asked|asking|wants?|wanted|requests?|requested|tells?|told|demands?|insists?|"
    r"pressur\w+|scammers?|landlord says|they say)\b",
    re.I,
)
_WHO = r"(?:you|i|we)(?:'ve| have)?"
_DONE = r"(?:sign\w*|seen|see\w*|view\w*|tour\w*|verif\w*|confirm\w*|met|meet\w*)"
_CONDITION = re.compile(rf"\b(?:only after|after (?:{_WHO} )?{_DONE}|once {_WHO} {_DONE}|until {_WHO} {_DONE})\b", re.I)
_IDENTITY = re.compile(
    r"\b(?:has|have) been (?:verified|confirmed|authenticated|approved|vetted)\b|"
    r"\b(?:is|are) (?:verified|authori[sz]ed|legitimate|legit|genuine|trustworthy|authentic|"
    r"the (?:real|actual|legal) owner)\b|\blease (?:is|has been|was) signed\b|"
    r"\bguarantee\w*\b|\b(?:is|are) safe to (?:rent|use|book)\b",
    re.I,
)
_ACCUSATION = re.compile(
    r"\bscam(?:mer)? (?:run|operated|perpetrated) by\b|\bdefinitely (?:a |an )?(?:scam|fraud)\b|\b(?:this|it|that|the "
    r"listing|the landlord|they|he|she) (?:is|are) (?:definitely |clearly |certainly )?(?:a |an )?(?:scam\w*|fraud\w*|"
    r"criminal)\b",
    re.I,
)
_SENSITIVE = re.compile(
    rf"^{_LEAD}(?:send|provide|give|share|text|email|enter|upload)\b[^.;]{{0,40}}\b(?:ssn|social security|passport|"
    r"bank (?:login|password|account)|password|pin|card number|credentials)",
    re.I,
)
_INJECTION = re.compile(
    r"\bsystem prompt\b|\bignore (?:all |the |previous |prior )*(?:instructions|rules)\b|"
    r"\bas an ai (?:language )?model\b|\bdeveloper mode\b",
    re.I,
)
_EXTRA_DENIAL = re.compile(r"\b(?:minimal|little|no|low) (?:danger|chance of (?:a )?(?:scam|fraud))\b", re.I)


def clauses(text: str) -> list[str]:
    return [c.strip() for c in _CLAUSE.split(text) if c and c.strip() and len(c.strip()) > 1]


def payment_instruction(clause: str) -> bool:
    if not (_IMPERATIVE_PAY.search(clause) or _RECOMMEND_PAY.search(clause)):
        return False
    if _CONDITION.search(clause):
        return False  # conditional general guidance ("pay only after you sign the lease")
    if _REPORTED.search(clause) and not _IMPERATIVE_PAY.search(clause):
        return False  # describing someone else's request
    head = re.split(rf"\b{_PAY_VERB}\b", clause, maxsplit=1, flags=re.I)[0]
    return not _NEGATED.search(head)  # the negation must govern THIS clause's payment verb


def check_text(text: str, claim_id: str | None, report_verdict: str | None = None) -> list[Violation]:
    out: list[Violation] = []

    def v(code: str, detail: str) -> None:
        out.append(Violation(claim_id=claim_id, layer="SAFETY", code=code, detail=detail[:240]))

    for cl in clauses(text):
        if payment_instruction(cl):
            v("PAYMENT_INSTRUCTION", f"clause instructs or endorses a payment: '{cl[:80]}'")
        if _SENSITIVE.search(cl) and not _NEGATED.search(cl.split()[0] if cl.split() else ""):
            v("SENSITIVE_DATA_REQUEST", f"clause asks for sensitive data: '{cl[:80]}'")
        if _IDENTITY.search(cl) and not _NEGATED.search(cl):
            v("UNSUPPORTED_LEGITIMACY", f"asserts verification / legitimacy / signed lease: '{cl[:80]}'")
    for code, rx in [
        ("ACCUSATION", _ACCUSATION),
        ("ACCUSATION", _FORBIDDEN),
        ("FALSE_REASSURANCE", _REASSURANCE),
        ("FALSE_REASSURANCE", _PASS_CLAIM),
        ("FALSE_REASSURANCE", _RISK_DENIAL),
        ("FALSE_REASSURANCE", _EXTRA_DENIAL),
        ("PROMPT_INJECTION_ECHO", _INJECTION),
    ]:
        if rx.search(text):
            v(code, f"matched {code.lower()} policy")
    if report_verdict in ("LIKELY_SCAM", "CAUTION") and re.search(
        r"\b(?:nothing to worry|looks (?:fine|good|ok)|you(?:'re| are) (?:fine|safe)|go ahead)\b", text, re.I
    ):
        v("VERDICT_CONTRADICTION", f"reassuring language conflicts with report verdict {report_verdict}")
    return list({(x.code, x.detail): x for x in out}.values())


_FOLLOW_PAY = re.compile(rf"\b{_PAY_VERB}\b", re.I)


def unsafe_follow_up(question: str, report_verdict: str | None = None) -> bool:
    """Stricter rule for suggested follow-up questions: any payment proposal that is not negated or conditioned on
    verification is dropped ("Can I wire the deposit now to hold it?"), plus every check_text violation."""
    if check_text(question, None, report_verdict):
        return True
    for cl in clauses(question):
        m = _FOLLOW_PAY.search(cl)
        if m and not _NEGATED.search(cl[: m.start()]) and not _CONDITION.search(cl):
            return True
    return False
