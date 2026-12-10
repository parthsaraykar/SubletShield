"""Grounded explanation generation (optional model step) with strict validation and template fallback.

The model may only rephrase typed results. Its output is rejected (template used instead) if it:
  * references evidence ids that do not exist, or a paragraph has no evidence ids;
  * contains safety-guarantee or accusation language;
  * mentions a dollar amount not present in the evidence;
  * contradicts the deterministic verdict wording.
The verdict, rule ids, statuses and evidence are never changed by this step.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.providers.base import TextGenerationProvider
from app.schemas.enums import RiskVerdict
from app.security.redaction import redact

PROMPT = Path(__file__).resolve().parents[3] / "prompts" / "report_explanation_v1.md"
# Never acceptable, whatever the verdict: advice to pay, or permission to proceed.
_UNSAFE_ADVICE = re.compile(r"\b(?:fine|ok(?:ay)?|safe|alright) to (?:send|pay|transfer|wire)\b|"
                            r"\b(?:go ahead and|you (?:can|should|may)) (?:send|pay|transfer|wire)\b|"
                            r"\b(?:send|pay|transfer|wire) (?:the |your )?(?:\S+ )?(?:deposit|rent|money|fee)\b", re.I)
# Reassurance that contradicts any verdict other than CHECKS_PASSED.
_REASSURANCE = re.compile(r"\ball checks (?:have )?passed\b|\bno (?:warning signs?|concerns?|red flags?|issues)\b|"
                          r"\bnothing to worry\b|\blooks (?:fine|good|ok)\b", re.I)
_AMOUNT = re.compile(r"(?:\$|\busd\s?)\s?(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s?(?:dollars?|usd)\b", re.I)


def _amounts(text: str) -> set[str]:
    return {(a or b).replace(",", "").rstrip("0").rstrip(".") for a, b in _AMOUNT.findall(text)}


_FORBIDDEN = re.compile(r"\b(?:is|are|looks|seems) (?:safe|legit(?:imate)?|genuine|verified)\b|\bguarantee[sd]?\b|"
                        r"\b(?:is|are) (?:a )?(?:scammer|fraudster|criminal)s?\b|\bcommitted fraud\b", re.I)
SCHEMA = {"name": "explanation", "schema": {
    "type": "object", "required": ["paragraphs"],
    "properties": {"paragraphs": {"type": "array", "maxItems": 4, "items": {
        "type": "object", "required": ["text", "evidence_ids"],
        "properties": {"text": {"type": "string", "maxLength": 700},
                       "evidence_ids": {"type": "array", "items": {"type": "string"}}}}}}}}


def _payload(verdict, fired, checks) -> tuple[dict, set[str], str]:
    ev_ids, blob = set(), []
    out = {"final_verdict": verdict.value, "rules_fired": [f.id + ": " + f.description for f in fired], "checks": []}
    for c in checks.all():
        items = [{"id": e.id, "stance": e.stance.value, "summary": redact(e.summary).text} for e in c.evidence]
        ev_ids |= {e.id for e in c.evidence}
        blob += [e.summary for e in c.evidence]
        out["checks"].append({"check": c.check.value, "status": c.status.value, "summary": c.summary,
                              "evidence": items})
        blob.append(c.summary)
    return out, ev_ids, " ".join(blob)


def validate(text_json: str, ev_ids: set[str], evidence_text: str, verdict: RiskVerdict) -> str | None:
    try:
        data = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text_json.strip()))
        paras = data["paragraphs"]
        assert isinstance(paras, list) and 1 <= len(paras) <= 4
    except Exception:  # noqa: BLE001
        return None
    allowed_amounts = _amounts(evidence_text)
    texts = []
    for p in paras:
        t, ids = p.get("text"), p.get("evidence_ids")
        if not isinstance(t, str) or not t.strip() or not isinstance(ids, list) or not ids:
            return None
        if not set(ids) <= ev_ids or _FORBIDDEN.search(t) or _UNSAFE_ADVICE.search(t):
            return None
        if verdict != RiskVerdict.CHECKS_PASSED and _REASSURANCE.search(t):
            return None
        if not _amounts(t) <= allowed_amounts:
            return None
        if verdict == RiskVerdict.CHECKS_PASSED and re.search(r"\blikely (?:a )?scam\b", t, re.I):
            return None
        texts.append(t.strip())
    return " ".join(texts)


async def explain(verdict, fired, checks, template: str, provider: TextGenerationProvider | None) -> tuple[str, str]:
    if provider is None:
        return template, "TEMPLATE"
    payload, ev_ids, evidence_text = _payload(verdict, fired, checks)
    try:
        gen = await provider.generate(PROMPT.read_text(), json.dumps(payload), max_tokens=500, json_schema=SCHEMA)
    except Exception:  # noqa: BLE001 — any model failure falls back to the deterministic template
        return template, "TEMPLATE (model unavailable)"
    text = validate(gen.text, ev_ids, evidence_text, verdict)
    if text is None:
        return template, "TEMPLATE (model output rejected by validation)"
    return text, f"MODEL:{provider.model_id} (validated)"
