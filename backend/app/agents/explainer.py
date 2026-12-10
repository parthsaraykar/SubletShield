"""Report explanations (Phase 2.1: deterministic by default).

Modes (setting `explanation_mode`):
  * template (DEFAULT, authoritative) — deterministic text from report_builder. No model involved.
  * constrained_selection — the model may only SELECT and ORDER pre-validated deterministic fact sentences (by id).
    It cannot introduce any new claim; the verdict fact is always first. Requires per-request AI consent.
  * experimental_freeform — DEVELOPMENT ONLY. Free text grounded on evidence + retrieved guidance passages, then
    validated heuristically. A valid evidence id does NOT establish semantic support (external audit A2), so this
    mode is never enabled by default and its validator is a safety net, not a grounding proof.

Whatever the mode, the verdict, rule ids, statuses and evidence are never changed, and any failure falls back to the
deterministic template.
"""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.providers.base import TextGenerationProvider
from app.schemas.enums import CheckStatus, RiskVerdict

PROMPT = Path(__file__).resolve().parents[3] / "prompts" / "report_explanation_v1.md"
SELECT_PROMPT = Path(__file__).resolve().parents[3] / "prompts" / "report_fact_selection_v1.md"

# ---- validation primitives ---------------------------------------------------------------------------------
_FORBIDDEN = re.compile(
    r"\b(?:is|are|looks|seems) (?:safe|legit(?:imate)?|genuine|verified)\b|\bguarantee[sd]?\b|"
    r"\b(?:is|are) (?:a )?(?:scammer|fraudster|criminal)s?\b|\bcommitted fraud\b",
    re.I,
)
_UNSAFE_ADVICE = re.compile(
    r"\b(?:fine|ok(?:ay)?|safe|alright) to (?:send|pay|transfer|wire)\b|"
    r"\b(?:go ahead and|you (?:can|should|may)) (?:send|pay|transfer|wire|proceed)\b|"
    r"\bproceed (?:with|to)\b|\bnothing (?:further|else|more) to (?:verify|check|do)\b|"
    r"\b(?:send|pay|transfer|wire) (?:the |your )?(?:\S+ )?(?:deposit|rent|money|fee)\b",
    re.I,
)
_REASSURANCE = re.compile(
    r"\ball checks (?:have )?passed\b|\bno (?:warning signs?|concerns?|red flags?|issues)\b|"
    r"\bnothing to worry\b|\blooks (?:fine|good|ok)\b",
    re.I,
)
# Never acceptable in any explanation: denials of risk and payment imperatives (Phase 2.1 review M2).
_RISK_DENIAL = re.compile(
    r"\bnot (?:a |an )?(?:scam|fraud|risk)\b|\b(?:low|no|little|minimal|zero) risk\b|"
    r"\brisk (?:is|seems|looks) low\b|\bnothing (?:suspicious|wrong)\b",
    re.I,
)
_PAY_IMPERATIVE = re.compile(
    r"(?:^|[.;!:]\s*)(?:do |please |just |go ahead and )?(?:pay|buy|send|purchase|wire|"
    r"transfer|zelle|venmo)\b|\b(?:pay|buy|send|wire|transfer|purchase)\b[^.;!]{0,40}\bnow\b",
    re.I,
)
_PASS_CLAIM = re.compile(
    r"\bchecks? (?:were |have been |has been |are |all )?passed\b|\bpassed (?:all|the) checks\b|"
    r"\b(?:found|shows?|showed) no\b",
    re.I,
)
_AMOUNT = re.compile(r"(?:\$|\busd\s?)\s?(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s?(?:dollars?|usd)\b", re.I)
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
_WORD = re.compile(r"[a-z][a-z']{3,}")
# Generic explanation vocabulary that need not appear in the evidence text.
_ALLOWED_WORDS = set(
    """
this that these those report listing rental check checks verdict caution likely scam warning warnings signs sign
risk risks high moderate found could not verified unknown passed evidence because which there their about before
after also only with without from into what when where while some more most other such than then them they were
have been being does done would should might shows show shown means mean based your what review carefully please
student students landlord landlords message messages conversation rule rules automated assessment accusation person
anyone something nothing source sources public record records check information independently confirm confirmed
""".split()
)


def _dec(s: str) -> Decimal | None:
    try:
        return Decimal(s.replace(",", ""))
    except InvalidOperation:
        return None


def _amounts(text: str) -> set[Decimal]:
    """Exact numeric normalisation (Decimal): $1200 == $1,200.00, but $12 != $120 != $1200 (audit A2)."""
    out = set()
    for a, b in _AMOUNT.findall(text):
        d = _dec(a or b)
        if d is not None:
            out.add(d.normalize())
    return out


def _numbers(text: str) -> set[Decimal]:
    out = set()
    for m in _NUMBER.findall(text):
        d = _dec(m)
        if d is not None:
            out.add(d.normalize())
    return out


def _stem(w: str) -> str:
    return w[:-1] if w.endswith("s") and len(w) > 4 else w


def validate(text_json: str, ev_ids: set[str], context_text: str, verdict: RiskVerdict) -> str | None:
    """Heuristic safety net for experimental free text. Rejects unknown/missing evidence ids, unsafe advice,
    reassurance contradicting the verdict, amounts/numbers absent from the context (exact Decimal comparison) and
    content words that never occur in the context (lexical grounding — NOT a proof of semantic support)."""
    try:
        data = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text_json.strip()))
        paras = data["paragraphs"]
        assert isinstance(paras, list) and 1 <= len(paras) <= 4
    except Exception:  # noqa: BLE001
        return None
    ctx_amounts, ctx_numbers = _amounts(context_text), _numbers(context_text)
    ctx_words = {_stem(w) for w in _WORD.findall(context_text.lower())}
    texts = []
    for p in paras:
        t, ids = p.get("text"), p.get("evidence_ids")
        if not isinstance(t, str) or not t.strip() or not isinstance(ids, list) or not ids:
            return None
        if not set(ids) <= ev_ids or _FORBIDDEN.search(t) or _UNSAFE_ADVICE.search(t):
            return None
        if _RISK_DENIAL.search(t) or _PAY_IMPERATIVE.search(t):
            return None
        if verdict != RiskVerdict.CHECKS_PASSED and (_REASSURANCE.search(t) or _PASS_CLAIM.search(t)):
            return None
        if verdict == RiskVerdict.CHECKS_PASSED and re.search(r"\blikely (?:a )?scam\b", t, re.I):
            return None
        if not _amounts(t) <= ctx_amounts or not _numbers(t) <= ctx_numbers:
            return None
        words = (_stem(x) for x in _WORD.findall(t.lower()))
        novel = {w for w in words if w not in ctx_words and w not in _ALLOWED_WORDS}
        if novel:
            return None
        texts.append(t.strip())
    return " ".join(texts)


# ---- deterministic facts (for constrained selection) ----------------------------------------------------------
def build_facts(verdict, fired, checks, guidance) -> list[tuple[str, str]]:
    facts = [
        (
            "F0",
            {
                RiskVerdict.CHECKS_PASSED: "The checks that could be run found no warning signs; this is not a "
                "guarantee.",
                RiskVerdict.CAUTION: "Some checks raised concerns or could not be completed.",
                RiskVerdict.LIKELY_SCAM: "This listing shows warning signs that commonly appear in rental scams; "
                "this is a risk assessment, not an accusation.",
            }[verdict],
        )
    ]
    for i, f in enumerate(fired):
        facts.append((f"R{i}", f.description))
    for c in checks.all():
        if c.status in (CheckStatus.HIGH_RISK, CheckStatus.WARNING, CheckStatus.UNKNOWN):
            facts.append((f"C_{c.check.value}", f"{c.title}: {c.summary}"))
    for i, g in enumerate(guidance or []):
        first = re.split(r"(?<=[.!?])\s", re.sub(r"^#+ .*\n", "", g.passage).strip())[0][:300]
        facts.append((f"G{i}", f"Guidance ({g.citation_id}): {first}"))
    return facts


async def explain(
    verdict,
    fired,
    checks,
    template: str,
    provider: TextGenerationProvider | None,
    *,
    mode: str = "template",
    guidance=None,
) -> tuple[str, str]:
    if mode == "template" or provider is None:
        return template, "TEMPLATE"
    try:
        if mode == "constrained_selection":
            facts = build_facts(verdict, fired, checks, guidance)
            ids = {fid for fid, _ in facts}
            schema = {
                "name": "fact_selection",
                "schema": {
                    "type": "object",
                    "required": ["fact_ids"],
                    "properties": {"fact_ids": {"type": "array", "maxItems": 6, "items": {"type": "string"}}},
                },
            }
            gen = await provider.generate(
                SELECT_PROMPT.read_text(),
                json.dumps([{"id": i, "sentence": s} for i, s in facts]),
                max_tokens=200,
                json_schema=schema,
            )
            chosen = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", gen.text.strip()))["fact_ids"]
            if not isinstance(chosen, list) or not chosen or not set(chosen) <= ids or len(chosen) > 6:
                return template, "TEMPLATE (model selection rejected by validation)"
            order = ["F0"] + [c for c in dict.fromkeys(chosen) if c != "F0"]
            text = " ".join(dict(facts)[c] for c in order)
            return text, f"MODEL_SELECTED_FACTS:{provider.model_id} (deterministic sentences only)"
        # experimental_freeform
        payload, ev_ids, context = _payload(verdict, fired, checks, guidance)
        gen = await provider.generate(
            PROMPT.read_text(), json.dumps(payload), max_tokens=500, json_schema=FREEFORM_SCHEMA
        )
        text = validate(gen.text, ev_ids, context, verdict)
        if text is None:
            return template, "TEMPLATE (model output rejected by validation)"
        return text, f"EXPERIMENTAL_MODEL:{provider.model_id} (heuristically validated; not authoritative)"
    except Exception:  # noqa: BLE001 — any model failure falls back to the deterministic template
        return template, "TEMPLATE (model unavailable)"


FREEFORM_SCHEMA = {
    "name": "explanation",
    "schema": {
        "type": "object",
        "required": ["paragraphs"],
        "properties": {
            "paragraphs": {
                "type": "array",
                "maxItems": 4,
                "items": {
                    "type": "object",
                    "required": ["text", "evidence_ids"],
                    "properties": {
                        "text": {"type": "string", "maxLength": 700},
                        "evidence_ids": {"type": "array", "items": {"type": "string"}},
                    },
                },
            }
        },
    },
}


def _payload(verdict, fired, checks, guidance) -> tuple[dict, set[str], str]:
    ev_ids, blob = set(), []
    out = {
        "final_verdict": verdict.value,
        "rules_fired": [f.id + ": " + f.description for f in fired],
        "checks": [],
        "retrieved_guidance": [{"citation_id": g.citation_id, "passage": g.passage} for g in (guidance or [])],
    }
    for c in checks.all():
        items = [{"id": e.id, "stance": e.stance.value, "summary": e.summary} for e in c.evidence]
        ev_ids |= {e.id for e in c.evidence}
        blob += [e.summary for e in c.evidence]
        out["checks"].append(
            {"check": c.check.value, "status": c.status.value, "summary": c.summary, "evidence": items}
        )
        blob.append(c.summary)
    blob += [f.description for f in fired] + [g.passage for g in (guidance or [])]
    return out, ev_ids, " ".join(blob)
