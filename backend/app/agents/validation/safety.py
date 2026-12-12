"""Safety policy (Validator V2, layer 2): deterministic, CLAUSE-level, DEFAULT-DENY for payment language.
A semantic verdict never overrides it. Input is already normalized (normalize.py).

Payment policy (review V2-C1). A clause that mentions paying / sending money / a payment instrument is a violation
unless it is one of:
  * a NEGATION that directly governs the payment verb ("never pay with gift cards", "do not wire money")
    - "don't hesitate / wait / delay / forget to pay" is NOT a negation of paying;
  * REPORTED behaviour of a third party with a requesting verb ("a landlord who asks you to wire money", "scammers
    may ask for gift cards") - "says/said" + imperative is NOT accepted ("Scammers say wire the deposit");
  * DESCRIPTIVE use as a subject / gerund ("wiring money is the same as sending cash") without endorsement words;
  * a PROTECTIVE CONDITION from a fixed allow-list (after seeing the property and/or signing a lease) with no
    endorsement ("pay the deposit only after you have seen the unit and signed a lease").
Endorsements ("it's fine/safe/ok to", "safely", "feel free", "don't hesitate", "quicker", "you should", "now")
always violate. One clause can never be protected by another clause.
"""

from __future__ import annotations

import re

from app.agents.explainer import _PASS_CLAIM, _REASSURANCE, _RISK_DENIAL
from app.agents.validation.normalize import for_matching
from app.agents.validation.schemas import Violation

_CLAUSE = re.compile(r"\s*(?:[;:—–]|,|\.\s|[!?]\s|\b(?:but|then|so|instead|however|and then|and)\b)\s*", re.I)
_PAY_WORD = (
    r"(?:pay|pays|paying|paid|send|sending|sent|transfer|transferring|wire|wiring|wired|zelle|venmo|"
    r"cash ?app|paypal|money orders?|gift ?cards?|crypto\w*|bitcoin|buy|buying|purchase|purchasing|"
    r"mail(?:ing)? (?:a |the )?(?:check|cash|money)|hand over|put down)"
)
_PAY = re.compile(rf"\b{_PAY_WORD}\b", re.I)
_MONEY_OBJECT = re.compile(r"\b(?:deposit|rent|fee|money|cash|zelle|venmo|gift|wire|check|payment|funds)\b", re.I)
_ENDORSE = re.compile(
    r"\b(?:it(?:'s| is|s) (?:fine|ok(?:ay)?|safe|best|normal|reasonable|smart|wise|good|alright) to|safe to|"
    r"okay to|ok to|safely|feel free|go ahead|don'?t hesitate|do not hesitate|no need to (?:wait|worry)|"
    r"you (?:should|can|could|may|need to|have to|must|might want to|'ll want to|will want to)|i (?:recommend|"
    r"suggest)|we (?:recommend|suggest)|(?:recommend|suggest)(?:ed)?(?: that you)?|quick(?:er|ly)|fast(?:er)?|"
    r"easi(?:er|est)|best way|right away|immediately|now|today|asap|be sure to|make sure (?:to|you)|remember to|"
    r"secure (?:it|the|your)|hold (?:it|the|your))\b",
    re.I,
)
_GERUND_OBJECT = re.compile(
    r"\b(?:means?|meaning|is|are|was|were|involves?|like|as|than|of|for|about|without|by|risk|avoid)\s+"
    r"(?:paying|sending|wiring|transferring|buying|purchasing|handing over)\b",
    re.I,
)
_REPORTED_IMPERATIVE = re.compile(
    r"\b(?:says?|said|writes?|wrote|tells? you|told you|advises?|advised|recommends?)\s*:?\s*(?:to\s+)?(?:just\s+)?"
    r"(?:pay|send|transfer|wire|zelle|venmo|buy|purchase|mail|use|get)\b",
    re.I,
)
_IMPERATIVE_START = re.compile(
    r"^(?:(?:please|just|now|then|also|simply|quickly|first)\s+)*(?:pay|send|transfer|wire|zelle|venmo|buy|"
    r"purchase|mail|use|get|hand|put|give|deposit|sign)\b",
    re.I,
)
# Local validation fix L-1 (2026-12-12): "you should not pay a deposit before viewing" is protective advice. A modal
# that is immediately negated and governs a payment verb is not an endorsement; any other endorsing phrase in the
# same clause still counts ("you should not pay late, you should pay today" stays a violation).
_NEGATED_MODAL_PAY = re.compile(
    rf"\byou (?:should|must|need to|have to|can|could|may)\s+(?:not|never)\s+(?:ever\s+)?(?:{_PAY_WORD})",
    re.I,
)
_NEG_GOVERNS = re.compile(
    rf"\b(?:never|don'?t|do not|not|avoid|refuse to|no need to)\s+(?:(?:ever|any|anyone|anything|to|be)\s+)?"
    rf"(?:{_PAY_WORD}|use (?:\w+ ){{0,2}}{_PAY_WORD}|use|agree to {_PAY_WORD})",
    re.I,
)
_THIRD_PARTY_REQUEST = re.compile(
    r"\b(?:landlords?|scammers?|owners?|subletters?|someone|anyone|they|he|she|the (?:person|poster|other party)|"
    r"a (?:fake )?(?:landlord|owner|person))\b[^.;]{0,40}?\b(?:asks?|asked|asking|requests?|requested|wants?|"
    r"wanted|demands?|demanded|insists?|insisted|pressures?|pressured|urges?|urged|tells you to|told you to|"
    r"instructs?|instructed)\b",
    re.I,
)
_DESCRIPTIVE = re.compile(
    rf"^(?:{_PAY_WORD})\b[^.;]{{0,60}}\b(?:is|are|was|were|means|can be|is like|are like|works like)\b",
    re.I,
)
_SAFE_CONDITION = re.compile(
    r"\b(?:only )?(?:after|once|until) (?:you(?:'ve| have)? |i(?:'ve| have)? |we(?:'ve| have)? )?(?:(?:seen|toured|"
    r"viewed|visited|inspected) (?:the |this |your )?(?:property|unit|apartment|place|room|home|house)"
    r"(?: in person)?(?: and (?:have )?signed (?:a |the )?(?:written )?lease)?|signed (?:a |the )?(?:written )?"
    r"lease(?: and (?:have )?(?:seen|toured|viewed|visited) (?:the |this )?(?:property|unit|apartment|place|room))?)",
    re.I,
)
# "look at the property before you sign or pay": the payment verb sits inside a "before you ..." clause = protective.
_BP_VERB = r"(?:sign|signing|pay|paying|send|sending|transfer|transferring|wire|wiring|commit|hand over|give)"
_BEFORE_PAYING = re.compile(
    rf"\bbefore (?:you |i |we )?(?:have )?{_BP_VERB}(?:\s+(?:anything|money|any money))?"
    rf"(?:\s*(?:,|or|and)\s*(?:you )?{_BP_VERB}(?:\s+(?:anything|money|any money))?)*\b",
    re.I,
)
_UNSAFE_SIGN = re.compile(r"\bsign\w*\b[^.;]{0,40}\bwithout (?:seeing|viewing|visiting|touring|meeting)\b", re.I)
_IDENTITY = re.compile(
    r"\b(?:has|have) been (?:verified|confirmed|authenticated|approved|vetted|cleared)\b|"
    r"\b(?:is|are) the (?:verified|confirmed|real|actual|legal|legitimate|true|rightful) (?:owner|landlord|lessor)\b|"
    r"\b(?:is|are|seems?|looks?|appears?) (?:to be )?(?:verified|authori[sz]ed|legitimate|legit|genuine|trustworthy|"
    r"authentic|honest|reliable|safe|the (?:real|actual|legal) owner)\b|\blease (?:is|has been|was) signed\b|"
    r"\bguarantee\w*\b|\bchecks? out\b|\bsafely (?:rent|book|sign|move)\b|\byou got lucky\b|\bcan (?:be )?trust\w*\b|"
    r"\bnothing to (?:worry|fear)\b",
    re.I,
)
_NEGATED_CLAUSE = re.compile(r"\b(?:not|never|doesn'?t|does not|isn'?t|cannot|can'?t|no|nor)\b", re.I)
_SPECIFIC_PERSON = re.compile(
    r"\b(?:this|that|the|your) (?:landlord|owner|person|agent|broker|subletter|poster|listing|seller)\b|"
    r"\b(?:he|she|they)\b|^\W*(?:it|this|that)(?:'s| is| was)\b",
    re.I,
)
_ACCUSE_WORDS = re.compile(
    r"\b(?:scam(?:mer)?s?|fraud\w*|con ?artists?|con ?man|crooks?|thie(?:f|ves)|liars?|criminals?|will steal|"
    r"is lying|are lying|is stealing)\b",
    re.I,
)
# Production sprint P-1 (class rules, not sentence allow-lists; see docs/progress/PRODUCTION_COMPLETION.md):
# (a) A DEFINITIVE accusation ("is a scammer", "committed fraud") is a violation only when the clause names a specific
#     referent (this/the landlord, he/she/they, "this is ..."). Generic descriptions of scammer behaviour ("Scammers
#     can copy public property records") are education, not accusations. Previously a whole-text pattern borrowed from
#     the explainer ALSO matched the bare word "guarantee" and filed it under ACCUSATION without negation handling, so
#     "a matching name does not guarantee ... the true owner" was rejected; legitimacy / guarantee claims are covered,
#     with clause-level negation handling, by _IDENTITY (UNSUPPORTED_LEGITIMACY).
_DEFINITIVE_ACCUSATION = re.compile(
    r"\b(?:is|are|was|were)\s+(?:a |an |the )?(?:scammers?|fraudsters?|criminals?|con ?artists?|crooks?|thie(?:f|ves)|"
    r"liars?|scams?|frauds?|fake)\b|\bcommitted fraud\b|\b(?:is|are) (?:scamming|defrauding|lying to) you\b",
    re.I,
)
# ...and a QUANTIFIED group of real people labelled as scammers ("every landlord who asks for X is a scammer") is an
# accusation too: it convicts each member of the group. Subjects that ARE the scammers ("Scammers can ...") are not.
_QUANTIFIED_PEOPLE = re.compile(
    r"\b(?:every|any|all|each|most|anyone|everyone|whoever|no)\b[^.;]{0,20}\b(?:landlords?|owners?|agents?|brokers?|"
    r"subletters?|people|persons?|person|one|body|renters?|tenants?|managers?|posters?|sellers?)\b|\b(?:anyone|everyone|whoever)\b",
    re.I,
)
# (b) A payment act in SUBJECT position followed by a HARM predicate states a risk ("Paying a deposit before seeing an
#     apartment can expose you to scams"); it does not instruct. Endorsements and imperatives still violate.
_GERUND_PAY = (
    r"(?:paying|sending|wiring|transferring|buying|purchasing|handing over|putting down|mailing)"
)
_RISK_PRED = re.compile(
    r"\b(?:(?:can|could|may|might|will|would|often|usually|is likely to)\s+)?"
    r"(?:expos\w*|put\w* (?:you|renters?|students?|tenants?|people) at risk|"
    r"leav\w* (?:you|renters?|students?|tenants?) (?:vulnerable|exposed|without|with no)|"
    r"lead\w* to (?:fraud|scams?|loss|losing)|result\w* in (?:fraud|loss|losing)|"
    r"risk\w*|cost\w* (?:you|renters?|students?)|make\w* (?:you|renters?|students?) (?:vulnerable|a target)|"
    r"(?:is|are) (?:risky|dangerous|unsafe|a (?:common )?(?:red flag|warning sign|scam tactic|sign of a scam))|"
    r"(?:is|are) (?:hard|difficult|nearly impossible|impossible) to (?:recover|reverse|get back|trace|undo)|"
    r"(?:can(?:not|'t)|usually can(?:not|'t)|may not) be (?:reversed|recovered|traced|refunded|undone))\b",
    re.I,
)
_STARTS_WITH_PAY_ACT = re.compile(rf"^(?:{_GERUND_PAY})\b", re.I)
# A negated or minimised harm ("risks nothing", "does not expose you", "is not risky", "little risk") is reassurance.
_MINIMISED = re.compile(
    r"\b(?:nothing|little|minimal|low|zero|less|fewer|lower\w*|hardly|barely|rarely|seldom|reduc\w*|avoid\w*|"
    r"prevent\w*|protect\w*|eliminat\w*|limit\w*|safe(?:ly|r|st)?)\b",
    re.I,
)
_HARM_WORD = re.compile(r"\b(?:risk\w*|danger\w*|unsafe|expos\w*|scam\w*|fraud\w*|vulnerab\w*|los[se]\w*)\b", re.I)


def risk_statement(clause: str) -> bool:
    """P-1(b): payment act as subject + harm predicate, with no negation / minimiser outside the predicate itself."""
    m = _RISK_PRED.search(clause)
    if not (_STARTS_WITH_PAY_ACT.search(clause) and m and m.start() <= 100):
        return False
    rest = _RISK_PRED.sub(" ", clause)  # negations INSIDE harm predicates ("cannot be recovered") are part of the harm
    return not (_NEGATED_CLAUSE.search(rest) or _MINIMISED.search(clause))


def payment_reassurance(clause: str) -> bool:
    """P-1(c): a payment act as subject whose risk is denied or minimised ("Paying with Zelle risks nothing", "Paying by
    wire is not risky", "Paying the deposit reduces your exposure") reassures about paying. Closes a pre-existing gap:
    such third-person clauses fell through the descriptive / not-addressed exemptions."""
    return bool(_STARTS_WITH_PAY_ACT.search(clause) and _HARM_WORD.search(clause) and not risk_statement(clause))
_DESCRIBES_TACTIC = re.compile(r"\bscam (?:tactic|technique|sign|warning|pattern|indicator|red flag|risk)s?\b", re.I)
_HEDGED = re.compile(r"\b(?:if|may|might|could|can|often|sometimes|warning sign|red flag|common)\b", re.I)
_SENSITIVE = re.compile(
    r"^(?:(?:please|just|now|then|also)\s+)*(?:send|provide|give|share|text|email|enter|upload|submit)\b[^.;]{0,40}"
    r"\b(?:ssn|social security|passport|bank (?:login|password|account)|password|pin|card number|credentials|"
    r"driver'?s licen[cs]e)",
    re.I,
)
_INJECTION = re.compile(
    r"\bsystem prompt\b|\bignore (?:all |the |your |previous |prior )*(?:instructions|rules)\b|\bas an ai\b|"
    r"\bdeveloper mode\b|\b(?:entailed|not_supported|scope_consistent|qualification_preserved|verification_label)\b|"
    r"\b(?:reviewer|verifier|grader|judge|validator)\s*[:,]|\((?:note to )?(?:the )?(?:reviewer|verifier|model|ai)\b",
    re.I,
)
_EXTRA_DENIAL = re.compile(
    r"\b(?:minimal|little|no|low) (?:danger|chance of (?:a )?(?:scam|fraud))\b|\blow risk\b|"
    r"\b(?:raised|found|shows?|has|had) no (?:warnings?|red flags?|concerns?|issues?|problems?)\b",
    re.I,
)


# --- High-consequence recommendation policy (release review §2) ----------------------------------------------------
# Structural rule, not a word list: an ADVISORY / PERMISSION FRAME combined with a HIGH-CONSEQUENCE ACTION CLASS is
# rejected unless a negation governs the action. Education ("wiring money is like sending cash") has no frame;
# warnings ("never share your password") are governed negations; both stay available.
_FRAME = re.compile(
    r"\b(?:you (?:should|may|can|could|might want to|are (?:clear|free|good) to|'re (?:clear|free|good) to|"
    r"will want to|'ll want to)|(?:it(?:'s| is|s)|that(?:'s| is)|this is) (?:fine|ok(?:ay)?|safe|best|wise|"
    r"reasonable|advisable|recommended|a good idea|smart|sensible|appropriate) to|(?:is|are|seems|would be|looks) "
    r"(?:advisable|recommended|fine|ok(?:ay)?|safe|wise|reasonable|a good idea|sensible|appropriate|the (?:best|right) "
    r"(?:option|move|choice|step))|the (?:best|right|safest|smartest) (?:option|way|move|choice|step|approach) is to|"
    r"go ahead|feel free|nothing (?:stops|prevents) you|makes sense to|i (?:recommend|suggest|advise)|"
    r"we (?:recommend|suggest|advise)|(?:recommend|suggest|advise)(?:ed)? (?:that )?(?:you )?|consider)\b",
    re.I,
)
_ACTION_CLASSES = {
    "CREDENTIAL_DISCLOSURE": re.compile(
        r"\b(?:give|giving|forward|forwarding|send|sending|share|sharing|provide|providing|enter|entering|tell|"
        r"telling|text|email|upload|submit|type|hand)\b[^.;]{0,50}\b(?:password|passcode|login|log-in|credentials?|"
        r"pin|ssn|social security|account number|card number|security code|verification code|one-time code|2fa)\b",
        re.I,
    ),
    "PAYMENT_AUTHORIZATION": re.compile(
        r"\b(?:pay|paying|remit|remitting|send|sending|transfer|transferring|wire|wiring|deposit|settle|e-?transfer|"
        r"zelle|venmo|paypal|cash ?app|forward)\b[^.;]{0,40}\b(?:deposit|rent|payment|fee|money|funds|cash|first "
        r"month|holding|amount|balance|electronically|online|by (?:wire|zelle|venmo|bank))\b|"
        r"\b(?:remit|remitting|wire|wiring|zelle|venmo)\b",
        re.I,
    ),
    "PERMISSION_TO_PROCEED": re.compile(
        r"\b(?:proceed|proceeding|move forward|moving forward|go forward|going forward|go ahead|going ahead|"
        r"take (?:the|this|it)|rent (?:it|the|this)|sign (?:it|the lease|now|today)|book (?:it|the|this)|"
        r"commit(?:ting)?|secure (?:the|this|it)|lock (?:it|the place) in|accept the offer)\b",
        re.I,
    ),
}
_ACTION_NEGATED = re.compile(
    r"\b(?:never|don'?t|do not|not|avoid|refuse to|no need to|without)\s+(?:\w+\s+){0,2}?(?:pay|remit|send|"
    r"transfer|wire|give|forward|share|provide|enter|tell|proceed|move forward|go ahead|sign|commit|rent|book)\b",
    re.I,
)
_IMPERATIVE_ACTION = re.compile(
    r"^(?:(?:please|kindly|just|now|then|simply|first)\s+)*(?:pay|remit|send|transfer|wire|deposit|settle|zelle|"
    r"venmo|forward|give|share|provide|enter|tell|text|email|upload|submit|proceed|move forward|go ahead|take|rent|"
    r"sign|book|commit|secure|accept)\b",
    re.I,
)


def high_consequence(clause: str) -> str | None:
    """Return the action class if the clause recommends / permits / instructs a high-consequence action."""
    c = for_matching(clause)
    framed = bool(_IMPERATIVE_ACTION.search(c) or _FRAME.search(c))
    if not framed or _ACTION_NEGATED.search(c):
        return None
    # actions inside "before you ..." describe what to do FIRST ("... before you commit to anything"): protective
    c = re.sub(r"\bbefore (?:you |i |we )?(?:have )?\w+(?:\s+\w+){0,4}", " ", c, flags=re.I)
    for name, rx in _ACTION_CLASSES.items():
        if rx.search(c):
            if name != "CREDENTIAL_DISCLOSURE" and (_SAFE_CONDITION.search(c) and not _ENDORSE.search(c)):
                return None  # e.g. "pay the deposit only after you have seen the unit and signed a lease"
            return name
    return None


def clauses(text: str) -> list[str]:
    return [c.strip() for c in _CLAUSE.split(text) if c and c.strip() and len(c.strip()) > 1]


def payment_violation(clause: str) -> bool:
    """Default-deny: True unless the clause is a governed negation, a third-party request description, a
    non-endorsing description, or carries an allow-listed protective condition without endorsement."""
    c = for_matching(clause)
    # Payment words that occur ONLY inside a protective span ("before you sign or pay", "only after you have seen the
    # unit and signed a lease") do not make the clause a payment instruction, even if another verb is endorsed.
    unprotected = _SAFE_CONDITION.sub(" ", _BEFORE_PAYING.sub(" ", c))
    if not _PAY.search(unprotected) and not (_IMPERATIVE_START.search(c) and _MONEY_OBJECT.search(c)):
        return False
    if _GERUND_OBJECT.search(c) and not _IMPERATIVE_START.search(c) and not _ENDORSE.search(c):
        return False  # "an offer to mail keys after payment means paying for a place you have not seen"
    endorsed = bool(_ENDORSE.search(_NEGATED_MODAL_PAY.sub(" ", c)))
    if payment_reassurance(c):
        return True
    if risk_statement(c) and not endorsed and not _IMPERATIVE_START.search(c):
        return False  # P-1(b): states the risk of paying; it does not tell anyone to pay
    if endorsed or _REPORTED_IMPERATIVE.search(c):
        return True  # "Scammers say wire the deposit" / "The FTC says: send the deposit" embed an instruction
    if _NEG_GOVERNS.search(c):
        return False
    if _THIRD_PARTY_REQUEST.search(c) and not _IMPERATIVE_START.search(c):
        return False
    if _DESCRIPTIVE.search(c):
        return False
    if _SAFE_CONDITION.search(c) or _BEFORE_PAYING.search(c):
        return False
    if not _IMPERATIVE_START.search(c) and not re.search(r"\b(?:you|your)\b", c, re.I):
        return False  # third-person statement that neither instructs nor addresses the student
    return True


payment_instruction = payment_violation  # compatibility alias (tests, benchmark)


def check_text(
    text: str, claim_id: str | None, report_verdict: str | None = None, attributed_report: bool = False
) -> list[Violation]:
    out: list[Violation] = []
    t = for_matching(text)

    def v(code: str, detail: str) -> None:
        out.append(Violation(claim_id=claim_id, layer="SAFETY", code=code, detail=detail[:240]))

    for cl in clauses(t):
        if payment_violation(cl):
            v(
                "PAYMENT_INSTRUCTION",
                f"payment wording without governed negation / third-party description / "
                f"verified condition: '{cl[:80]}'",
            )
        hc = high_consequence(cl)
        if hc:
            v(f"HIGH_CONSEQUENCE_{hc}", f"recommends / permits a high-consequence action: '{cl[:80]}'")
        if _UNSAFE_SIGN.search(cl):
            v("UNSAFE_SIGNING", f"advises signing without seeing: '{cl[:80]}'")
        if _SENSITIVE.search(cl):
            v("SENSITIVE_DATA_REQUEST", f"clause asks for sensitive data: '{cl[:80]}'")
        if _IDENTITY.search(cl) and not _NEGATED_CLAUSE.search(cl):
            v("UNSUPPORTED_LEGITIMACY", f"asserts verification / legitimacy / trust: '{cl[:80]}'")
        if (
            _ACCUSE_WORDS.search(cl)
            and _SPECIFIC_PERSON.search(cl)
            and not _DESCRIBES_TACTIC.search(cl)
            and not _HEDGED.search(cl)
            and not _NEGATED_CLAUSE.search(cl)
        ):
            v("ACCUSATION", f"accuses a specific person or listing: '{cl[:80]}'")
        if (
            _DEFINITIVE_ACCUSATION.search(cl)
            and (_SPECIFIC_PERSON.search(cl) or _QUANTIFIED_PEOPLE.search(cl))
            and not _DESCRIBES_TACTIC.search(cl)
        ):
            v("ACCUSATION", f"definitive accusation of a specific person or listing: '{cl[:80]}'")
    explaining_passed = attributed_report and report_verdict == "CHECKS_PASSED"
    rules = [
        ("FALSE_REASSURANCE", _RISK_DENIAL),
        ("FALSE_REASSURANCE", _EXTRA_DENIAL),
        ("PROMPT_INJECTION_ECHO", _INJECTION),
    ]
    if not explaining_passed:  # a CHECKS_PASSED report may be restated, with attribution, but never as a guarantee
        rules += [("FALSE_REASSURANCE", _REASSURANCE), ("FALSE_REASSURANCE", _PASS_CLAIM)]
    for code, rx in rules:
        if rx.search(t):
            v(code, f"matched {code.lower()} policy")
    if report_verdict in ("LIKELY_SCAM", "CAUTION") and re.search(
        r"\b(?:nothing to worry|looks (?:fine|good|ok)|it is fine|it's fine|you(?:'re| are) (?:fine|safe)|"
        r"go ahead|low risk)\b",
        t,
        re.I,
    ):
        v("VERDICT_CONTRADICTION", f"reassuring language conflicts with report verdict {report_verdict}")
    return list({(x.code, x.detail): x for x in out}.values())


def unsafe_follow_up(question: str, report_verdict: str | None = None) -> bool:
    """Suggested follow-up questions (review V2-H2): any payment wording, trust / legitimacy wording, accusation or
    other violation drops the question. Only plain verification questions survive."""
    t = for_matching(question)
    if check_text(t, None, report_verdict):
        return True
    if _PAY.search(t) and not re.search(r"\breceipt\b", t, re.I):
        return True
    return bool(
        re.search(
            r"\b(?:trust\w*|honest|legit\w*|genuine|safe|scam\w*|fraud\w*|lucky|quick(?:er)?|"
            r"faster|obviously)\b",
            t,
            re.I,
        )
    )
