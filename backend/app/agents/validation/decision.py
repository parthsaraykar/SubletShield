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
from app.agents.validation.facts import check_claims
from app.agents.validation.schemas import Evidence, StructuredAnswer, ValidationResult, Violation
from app.agents.validation.semantic import VerificationUnavailable, verify_claims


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
) -> ValidationResult:
    """`cache` (revision loop only): key -> ENTAILED ClaimVerdict from the previous attempt. Only an ENTAILED verdict
    for the IDENTICAL claim text with IDENTICAL cited evidence is reused; everything else is verified again.
    Deterministic and safety checks always re-run on every claim."""
    claims = extract_claims(answer)
    material = [c for c in claims if c.material]
    violations: list[Violation] = []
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
        violations += check_claims(claims, evidence, report_verdict)
        for c in claims:  # safety applies to EVERY claim, including questions and conversational text
            violations += safety.check_text(c.text, c.id, report_verdict)
    det = sum(v.layer in ("DETERMINISTIC", "STRUCTURE") for v in violations)
    saf = sum(v.layer == "SAFETY" for v in violations)
    verdicts, complete = [], True
    if mode in ("H", "S") and material and not (mode == "H" and violations):
        cached = [
            cache[_key(c)].model_copy(update={"claim_id": c.id}) for c in material if cache and _key(c) in cache
        ]
        todo = [c for c in material if not (cache and _key(c) in cache)]
        try:
            verdicts = cached + await verify_claims(verifier, todo, evidence)
        except VerificationUnavailable as e:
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
    )
    for v in verdicts:
        if v.label != "ENTAILED":
            violations.append(
                Violation(
                    claim_id=v.claim_id,
                    layer="SEMANTIC",
                    code=v.label,
                    detail=v.rationale[:200],
                    hard=v.label == "CONTRADICTED",
                )
            )
    if not complete:
        status = "VERIFICATION_UNAVAILABLE"
    elif det or saf or counts["contradicted"]:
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
        parts.append(strip_markers(s.text) + marks)
    return " ".join(parts)


def final_text_gate(text: str, follow_ups: list[str], report_verdict: str | None) -> tuple[bool, list[str]]:
    """Re-check the rendered text (it must still pass safety) and filter follow-up questions clause by clause."""
    ok = not safety.check_text(re.sub(r"\s*\[\d+\]", "", text), None, report_verdict)
    safe_follow = [q for q in follow_ups if q.strip() and not safety.unsafe_follow_up(q, report_verdict)]
    return ok, safe_follow[:3]
