"""Semantic Verification Agent (Validator V2, layer 3): Gemma 4 26B (thinking off), independent of the generator
(gpt-oss-20b). Batched: one bounded call per answer attempt.

The verifier sees claim ids, claim text, re-derived claim type/scope and the evidence (with provenance and scope).
It does NOT see the generator's self-reported citations as a verdict, any confidence, or the user's question.
Its output is strictly validated; anything malformed raises VerificationUnavailable (fail closed). A model label of
ENTAILED counts only if: the excerpt is verbatim in a cited supporting evidence item, the supporting evidence is
among the claim's cited evidence (citation support), scope_consistent and qualification_preserved are true.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.agents.validation.schemas import Claim, ClaimVerdict, Evidence
from app.providers.base import QuotaExhausted, SourceFailed, SourceNotConfigured

PROMPT = Path(__file__).resolve().parents[4] / "prompts" / "claim_verification_v1.md"
MAX_CLAIMS = 12
LABELS = {"ENTAILED", "CONTRADICTED", "NOT_SUPPORTED", "UNCERTAIN"}
SCHEMA = {
    "name": "claim_verification",
    "schema": {
        "type": "object",
        "required": ["results"],
        "properties": {
            "results": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": [
                        "claim_id",
                        "verification_label",
                        "supporting_evidence_ids",
                        "supporting_excerpt",
                        "concise_rationale",
                        "scope_consistent",
                        "qualification_preserved",
                    ],
                    "properties": {
                        "claim_id": {"type": "string"},
                        "verification_label": {"type": "string", "enum": sorted(LABELS)},
                        "supporting_evidence_ids": {"type": "array", "items": {"type": "string"}},
                        "supporting_excerpt": {"type": "string"},
                        "concise_rationale": {"type": "string"},
                        "scope_consistent": {"type": "boolean"},
                        "qualification_preserved": {"type": "boolean"},
                    },
                },
            }
        },
    },
}


class VerificationUnavailable(Exception):
    """Verifier failed, timed out, ran out of quota or returned an invalid response: fail closed."""


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("“", '"').replace("”", '"')).strip().lower()


def excerpt_verbatim(excerpt: str, texts: list[str]) -> bool:
    """The excerpt must be copied from the supporting evidence. Ellipses ("...", "\u2026") may join verbatim fragments;
    EVERY fragment (>= 8 chars after trimming quotes) must appear in one of the texts, and >= 15 chars in total."""
    frags = [f.strip(" \"'\u201c\u201d.,;:") for f in re.split(r"\.\.\.|\u2026", excerpt)]
    frags = [_norm(f) for f in frags if f]
    if not frags or sum(len(f) for f in frags) < 15 or any(len(f) < 8 for f in frags):
        return False
    hay = [_norm(t) for t in texts]
    return all(any(f in h for h in hay) for f in frags)


def build_request(claims: list[Claim], evidence: dict[str, Evidence]) -> str:
    ev_ids = sorted({e for c in claims for e in c.evidence_ids if e in evidence})
    ev = [
        {
            "evidence_id": e,
            "provenance": f"{evidence[e].publisher}: {evidence[e].title}",
            "scope": evidence[e].kind,
            "text": evidence[e].text[:1500],
        }
        for e in ev_ids
    ]
    cl = [
        {
            "claim_id": c.id,
            "claim": c.text,
            "claim_type": _type(c),
            "scope": c.scope,
            "check_against_evidence_ids": [e for e in c.evidence_ids if e in evidence],
        }
        for c in claims
    ]
    return (
        "<evidence>\n"
        + json.dumps(ev, ensure_ascii=False)
        + "\n</evidence>\n<claims>\n"
        + json.dumps(cl, ensure_ascii=False)
        + "\n</claims>"
    )


def _type(c: Claim) -> str:
    for f in ("LEGAL", "MONEY", "PERCENT", "NUMERIC"):
        if f in c.features:
            return "LEGAL" if f == "LEGAL" else "NUMERIC"
    return c.declared_type if c.declared_type not in ("CONVERSATIONAL", "QUESTION") else "FACT"


def parse_and_validate(raw: str, claims: list[Claim], evidence: dict[str, Evidence]) -> list[ClaimVerdict]:
    try:
        data = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip()))
    except ValueError as e:
        raise VerificationUnavailable("verifier output is not JSON") from e
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        raise VerificationUnavailable("verifier output has no results list")
    by_id = {c.id: c for c in claims}
    seen: set[str] = set()
    out: list[ClaimVerdict] = []
    for r in results:
        if not isinstance(r, dict):
            raise VerificationUnavailable("verifier result is not an object")
        cid, label = r.get("claim_id"), r.get("verification_label")
        if cid not in by_id or cid in seen:
            raise VerificationUnavailable("unknown or duplicate claim id in verifier output")
        if label not in LABELS:
            raise VerificationUnavailable("invalid verification label")
        ids = r.get("supporting_evidence_ids", [])
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise VerificationUnavailable("invalid supporting evidence ids")
        if any(i not in evidence for i in ids):
            raise VerificationUnavailable("verifier cited unknown evidence")
        excerpt = r.get("supporting_excerpt", "")
        rationale = r.get("concise_rationale", "")
        scope_ok, qual_ok = r.get("scope_consistent"), r.get("qualification_preserved")
        if (
            not isinstance(excerpt, str)
            or not isinstance(rationale, str)
            or not isinstance(scope_ok, bool)
            or not isinstance(qual_ok, bool)
        ):
            raise VerificationUnavailable("invalid verifier field types")
        seen.add(cid)
        c = by_id[cid]
        final, why = label, rationale[:300]
        if label == "ENTAILED":
            excerpt_ok = excerpt_verbatim(excerpt, [evidence[i].text for i in ids])
            cited_ok = bool(ids) and set(ids) <= set(c.evidence_ids)
            if not excerpt_ok:
                final, why = "NOT_SUPPORTED", "verifier excerpt not found verbatim in the supporting evidence"
            elif not cited_ok:
                final, why = "NOT_SUPPORTED", "support found only in evidence the claim does not cite"
            elif not (scope_ok and qual_ok):
                final, why = "NOT_SUPPORTED", "scope or qualification not preserved"
        out.append(
            ClaimVerdict(
                claim_id=cid,
                label=final,
                supporting_evidence_ids=ids,
                supporting_excerpt=excerpt[:200],
                rationale=why,
                scope_consistent=scope_ok,
                qualification_preserved=qual_ok,
            )
        )
    if seen != set(by_id):
        raise VerificationUnavailable("verifier did not return a result for every claim")
    return out


async def verify_claims(provider, claims: list[Claim], evidence: dict[str, Evidence]) -> list[ClaimVerdict]:
    if not claims:
        return []
    if provider is None:
        raise VerificationUnavailable("no verification model available")
    if len(claims) > MAX_CLAIMS:
        raise VerificationUnavailable("too many claims for one bounded verification call")
    try:
        gen = await provider.generate(
            PROMPT.read_text(), build_request(claims, evidence), max_tokens=160 * len(claims) + 150, json_schema=SCHEMA
        )
    except (QuotaExhausted, SourceFailed, SourceNotConfigured, TimeoutError) as e:
        raise VerificationUnavailable(type(e).__name__) from e
    except Exception as e:  # noqa: BLE001 — any unexpected verifier failure fails closed
        raise VerificationUnavailable(f"unexpected verifier error ({type(e).__name__})") from e
    return parse_and_validate(gen.text, claims, evidence)
