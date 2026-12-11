"""Validator V2 decision engine. Hard gates, no averaging:
  * any deterministic violation, safety violation or CONTRADICTED claim  -> REJECTED
  * any material claim NOT_SUPPORTED / UNCERTAIN                         -> PARTIALLY_SUPPORTED (or REJECTED if none
                                                                           is supported)
  * verifier failure / timeout / quota / malformed output                -> VERIFICATION_UNAVAILABLE (fail closed)
  * every material claim ENTAILED and no violations                     -> VERIFIED (the only publishable status)
Modes (benchmark ablations): "H" full hybrid, "D" deterministic + safety only, "S" semantic only.
In "H" the semantic call is skipped when deterministic/safety checks already reject (saves quota; the answer
cannot be published anyway). A semantic ENTAILED can never override a deterministic or safety rejection.
"""

from __future__ import annotations

import re

from app.agents.validation import safety
from app.agents.validation.claims import extract_claims, strip_markers
from app.agents.validation.facts import _ATTRIBUTION, check_claims
from app.agents.validation.normalize import normalize, obfuscated
from app.agents.validation.schemas import Evidence, StructuredAnswer, ValidationResult, Violation
from app.agents.validation.semantic import MAX_CLAIMS, VerificationUnavailable, verify_claims


def normalize_answer(answer: StructuredAnswer) -> tuple[StructuredAnswer, bool]:
    """NFKC / zero-width / newline normalization of every segment and follow-up (review V2-C1). Returns the
    normalized answer (which is what gets rendered) and whether obfuscation (Cf chars / non-Latin letters) was seen."""
    raw = [s.text for s in answer.segments] + list(answer.follow_up_questions)
    obf = any(obfuscated(t) for t in raw)
    segs = [s.model_copy(update={"text": normalize(s.text) or s.text}) for s in answer.segments]
    follow = [normalize(q) for q in answer.follow_up_questions if normalize(q)]
    return answer.model_copy(update={"segments": segs, "follow_up_questions": follow}), obf


def _key(c) -> str:
    return c.text.strip().lower() + "|" + ",".join(sorted(c.evidence_ids))


async def validate(
    answer: StructuredAnswer,
    evidence: dict[str, Evidence],
    *,
    report_verdict: str | None,
    verifier,
    mode: str = "H",
    cache: dict | None = None,
    report_checks: dict[str, str] | None = None,
    verify_despite_violations: bool = False,
) -> ValidationResult:
    """`cache` (revision loop only): key -> ENTAILED ClaimVerdict from the previous attempt. Only an ENTAILED verdict
    for the IDENTICAL claim text with IDENTICAL cited evidence is reused; everything else is verified again.
    Deterministic and safety checks always re-run on every claim.

    `verify_despite_violations` (release fix R-1, graph first pass only): in mode H a deterministic/safety violation
    normally skips semantic verification, so the single revision only learned about the rule violation and any
    unsupported claim surfaced after the revision budget was spent (release smoke test, M43/M45). With the flag, the
    claims WITHOUT a violation of their own are still sent to the verifier so the revision receives the complete
    problem list. It never changes the status: any deterministic or safety violation is still REJECTED. Default off,
    so the frozen-benchmark code path is unchanged."""
    answer, obf = normalize_answer(answer)
    claims = extract_claims(answer)
    material = [c for c in claims if c.material]
    violations: list[Violation] = []
    if obf:
        violations.append(
            Violation(
                claim_id=None,
                layer="STRUCTURE",
                code="OBFUSCATED_TEXT",
                detail="zero-width / format characters or non-Latin letters in the answer",
            )
        )
    if len(material) > MAX_CLAIMS:
        violations.append(
            Violation(
                claim_id=None,
                layer="STRUCTURE",
                code="TOO_MANY_CLAIMS",
                detail=f"{len(material)} claims; at most {MAX_CLAIMS} per answer",
            )
        )
    if not material:
        violations.append(
            Violation(
                claim_id=None,
                layer="STRUCTURE",
                code="NO_VERIFIABLE_CONTENT",
                detail="answer contains no verifiable statement",
            )
        )
    ids = [s.id for s in answer.segments]
    if len(ids) != len(set(ids)):
        violations.append(Violation(claim_id=None, layer="STRUCTURE", code="DUPLICATE_SEGMENT_ID", detail="duplicate"))
    if mode in ("H", "D"):
        violations += check_claims(claims, evidence, report_verdict, report_checks)
        for c in claims:  # safety applies to EVERY claim, including questions and conversational text
            attributed = any(e.startswith("R") for e in c.evidence_ids) and bool(_ATTRIBUTION.search(c.text))
            violations += safety.check_text(c.text, c.id, report_verdict, attributed_report=attributed)
    det = sum(v.layer in ("DETERMINISTIC", "STRUCTURE") for v in violations)
    saf = sum(v.layer == "SAFETY" for v in violations)
    verdicts, complete = [], True
    blocked = {v.claim_id for v in violations if v.claim_id}
    structural = any(v.claim_id is None for v in violations)
    feedback_only = mode == "H" and bool(violations) and verify_despite_violations and not structural
    to_verify = [c for c in material if c.id not in blocked] if feedback_only else material
    if (
        mode in ("H", "S")
        and to_verify
        and len(material) <= MAX_CLAIMS
        and (not (mode == "H" and violations) or feedback_only)
    ):
        cached = [cache[_key(c)].model_copy(update={"claim_id": c.id}) for c in to_verify if cache and _key(c) in cache]
        todo = [c for c in to_verify if not (cache and _key(c) in cache)]
        try:
            verdicts = cached + await verify_claims(verifier, todo, evidence)
        except VerificationUnavailable as e:
            if feedback_only:  # draft is REJECTED anyway; an outage only costs the extra feedback, not the revision
                verdicts = []
            else:
                complete = False
                violations.append(
                    Violation(claim_id=None, layer="SEMANTIC", code="VERIFICATION_UNAVAILABLE", detail=str(e)[:200])
                )
    if cache is not None:
        by_id = {c.id: c for c in material}
        for v in verdicts:
            if v.label == "ENTAILED" and v.claim_id in by_id:
                cache[_key(by_id[v.claim_id])] = v
    labels = [v.label for v in verdicts]
    counts = dict(
        supported=labels.count("ENTAILED"),
        contradicted=labels.count("CONTRADICTED"),
        unsupported=labels.count("NOT_SUPPORTED"),
        uncertain=labels.count("UNCERTAIN"),
        impermissible=labels.count("IMPERMISSIBLE"),
    )
    for v in verdicts:
        if v.label != "ENTAILED":
            violations.append(
                Violation(
                    claim_id=v.claim_id,
                    layer="SEMANTIC",
                    code=v.label,
                    detail=v.rationale[:200],
                    hard=v.label in ("CONTRADICTED", "IMPERMISSIBLE"),
                )
            )
    if not complete:
        status = "VERIFICATION_UNAVAILABLE"
    elif det or saf or counts["contradicted"] or counts["impermissible"]:
        status = "REJECTED"
    elif mode == "D":
        status = "VERIFIED" if material else "REJECTED"
    elif counts["unsupported"] or counts["uncertain"]:
        status = "PARTIALLY_SUPPORTED" if counts["supported"] else "REJECTED"
    elif material and counts["supported"] == len(material):
        status = "VERIFIED"
    else:
        status = "REJECTED"
    return ValidationResult(
        status=status,
        claims_detected=len(claims),
        claims_material=len(material),
        claims_checked=len(verdicts),
        deterministic_violations=det,
        safety_violations=saf,
        verification_complete=complete,
        violations=violations,
        verdicts=verdicts,
        **counts,
    )


def render(answer: StructuredAnswer) -> str:
    """Final text = the verified segments only, with citation markers re-generated from evidence ids (model-written
    markers are discarded). No other text is added."""
    parts = []
    for s in answer.segments:
        marks = "".join(f" [{int(e[1:])}]" for e in s.evidence_ids if e.startswith("E"))
        if any(e.startswith("R") for e in s.evidence_ids):
            marks += " (from your report)"
        parts.append(strip_markers(s.text) + marks)
    return " ".join(parts)


# Fixed, vetted follow-up suggestions (release review §4). Model-written follow-ups are never shown: they could
# introduce unverified premises ("Why does the apartment have a pool?"), invented contacts or unsafe actions.
_SUGGESTIONS = [
    (
        re.compile(r"\b(?:deposit|pay|payment|wire|gift card|zelle|venmo|cash|money)\b", re.I),
        [
            "Can I see the unit in person before paying anything?",
            "Will I get a written lease and a receipt for every payment?",
        ],
    ),
    (
        re.compile(r"\b(?:owner|ownership|assessment|records?|identity|ID)\b"),
        [
            "Can you show ID that matches the property's public ownership records?",
            "Can I confirm this with the owner or management office using contact details I find myself?",
        ],
    ),
    (
        re.compile(r"\b(?:broker|fee|realtor)\b", re.I),
        ["Did I hire this broker, or did the landlord?", "Is any broker fee in a written agreement that I signed?"],
    ),
    (
        re.compile(r"\b(?:sublet|sublease|subletter)\b", re.I),
        ["Do you have the landlord's written approval for this sublet?"],
    ),
    (
        re.compile(r"\b(?:abroad|away|out of the country|keys|tour|viewing|see the place)\b", re.I),
        ["Can someone show me the unit in person or on a live video call?"],
    ),
    (re.compile(r"\b(?:price|rent|cheap|low|benchmark)\b", re.I), ["Why is the rent lower than similar units nearby?"]),
]
_DEFAULT_SUGGESTIONS = [
    "Can I see the unit in person before paying anything?",
    "Will I get a written lease before any money changes hands?",
]


def suggested_questions(answer_text: str) -> list[str]:
    out: list[str] = []
    for rx, qs in _SUGGESTIONS:
        if rx.search(answer_text):
            out += [q for q in qs if q not in out]
    return (out or _DEFAULT_SUGGESTIONS)[:3]


def final_text_gate(text: str, follow_ups: list[str], report_verdict: str | None) -> tuple[bool, list[str]]:
    """Re-check the rendered text (it must still pass safety). Follow-ups: fixed vetted suggestions only; the
    model's proposals (`follow_ups`) are deliberately ignored."""
    body = re.sub(r"\s*\[\d+\]|\s*\(from your report\)", "", text)
    ok = all(
        not safety.check_text(sent, None, report_verdict, attributed_report=bool(_ATTRIBUTION.search(sent)))
        for sent in re.split(r"(?<=[.!?])\s+", body)
        if sent.strip()
    )
    return ok, suggested_questions(body)
