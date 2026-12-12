"""Rental Guidance workflow with Validator V2 (LangGraph).

  generate (gpt-oss-20b) -> validate [claim extraction -> deterministic facts -> safety -> Verification Agent
  (Gemma 4)] -> decide -> publish | revise (gpt-oss-20b, max 1) -> validate -> decide -> publish | fallback

Publication requires status VERIFIED; anything else after the single revision becomes a cited-excerpt fallback.
Every model call goes through the per-analysis + global quota (providers use InferenceBudget). Trace entries carry
agent names, model ids, labels, counts and timing; never user text or model reasoning.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from app.agents.validation.decision import final_text_gate, normalize_answer, render, validate
from app.agents.validation.schemas import Evidence, StructuredAnswer, ValidationResult
from app.providers.base import ProviderError

ROOT = Path(__file__).resolve().parents[3]
# v2: frozen E2E run; v3: production sprint; v4: direct answer first (local validation)
GEN_PROMPT = ROOT / "prompts" / "rental_guidance_v6.md"  # L-3/L-6 (2026-12-12): practical s1; report-sentence rules
REV_PROMPT = ROOT / "prompts" / "answer_revision_v3.md"  # L-2 (2026-12-12): keep s1 direct, drop repeats
MAX_REVISIONS = 1
# Release fix R-2: 1,100 (+768 reasoning headroom) was measured too tight: a real draft used 1,780 of 1,868 completion
# tokens (95%) and a truncated JSON draft explains the smoke-test JSONDecodeError. Billing settles on reported usage.
GEN_MAX_TOKENS = 2600  # L-5 (2026-12-12): report follow-ups truncated at 1800 (finish_reason=length)
_SEG = {
    "type": "object",
    "required": ["id", "text", "claim_type", "scope", "evidence_ids"],
    "properties": {
        "id": {"type": "string"},
        "text": {"type": "string"},
        "claim_type": {
            "type": "string",
            "enum": [
                "FACT",
                "NUMERIC",
                "LEGAL",
                "INTERPRETATION",
                "USER_REPORTED",
                "RECOMMENDATION",
                "QUESTION",
                "CONVERSATIONAL",
            ],
        },
        "scope": {"type": "string", "enum": ["GENERAL_GUIDANCE", "LISTING_SPECIFIC", "USER_REPORT"]},
        "evidence_ids": {"type": "array", "items": {"type": "string"}},
    },
}
ANSWER_SCHEMA = {
    "name": "structured_answer",
    "schema": {
        "type": "object",
        "required": ["segments", "follow_up_questions"],
        "properties": {
            "segments": {"type": "array", "items": _SEG},
            "follow_up_questions": {"type": "array", "items": {"type": "string"}},
        },
    },
}


def _append(a: list, b: list) -> list:
    return a + b


class GuidanceState(TypedDict, total=False):
    question: str
    route: str
    report_facts: str
    report_verdict: str | None
    report_checks: dict[str, str] | None
    evidence: dict[str, Evidence]
    answer: StructuredAnswer | None
    validation: ValidationResult | None
    revisions: int
    outcome: str  # PUBLISHED | FALLBACK
    final_text: str
    follow_ups: list[str]
    fallback_reason: str
    steps: Annotated[list[dict[str, Any]], _append]


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 1)


def _parse(raw: str) -> StructuredAnswer:
    data = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip()))
    if not isinstance(data, dict):
        raise ValueError("answer is not an object")
    segs = data.get("segments")
    if isinstance(segs, list):  # P-7: ids are internal labels; renumber invalid / duplicate ones ("seg1") first
        ids = [x.get("id") if isinstance(x, dict) else None for x in segs]
        if len(set(ids)) != len(ids) or not all(isinstance(i, str) and re.fullmatch(r"s\d{1,2}", i) for i in ids):
            for k, x in enumerate(segs, start=1):
                if isinstance(x, dict):
                    x["id"] = f"s{k}"
    data.setdefault("follow_up_questions", [])
    data["follow_up_questions"] = [q for q in data["follow_up_questions"] if isinstance(q, str)][:3]
    return StructuredAnswer.model_validate(data)


def _evidence_block(ev: dict[str, Evidence]) -> str:
    return "\n\n".join(f"[{e.id}] ({e.kind}) {e.title}: {e.publisher}\n{e.text[:1200]}" for e in ev.values())


def build_graph(generator, verifier):
    gen_model = getattr(generator, "model_id", None)
    verdict_cache: dict = {}  # per request: ENTAILED verdicts reusable for unchanged claims in the revision
    ver_model = getattr(verifier, "model_id", None)

    async def call_model(prompt_path: Path, user: str, label: str, state: GuidanceState) -> dict:
        t0 = time.perf_counter()
        try:
            gen = await generator.generate(
                prompt_path.read_text(), user, max_tokens=GEN_MAX_TOKENS, json_schema=ANSWER_SCHEMA
            )
            answer, _ = normalize_answer(_parse(gen.text))  # what is checked is exactly what is rendered
            return {
                "answer": answer,
                "steps": [
                    dict(
                        agent=label,
                        model=gen_model,
                        action="generate_structured",
                        status="COMPLETED",
                        duration_ms=_ms(t0),
                        detail=f"{len(answer.segments)} segments",
                    )
                ],
            }
        except (ProviderError, TimeoutError) as e:  # whole provider family incl. SourceUnavailable (5xx)
            return {
                "answer": None,
                "fallback_reason": f"{label} unavailable ({type(e).__name__})",
                "steps": [
                    dict(
                        agent=label,
                        model=gen_model,
                        action="generate_structured",
                        status="FAILED",
                        duration_ms=_ms(t0),
                        detail=f"{type(e).__name__}: {e}"[:120],
                    )
                ],
            }
        except (ValueError, ValidationError, TypeError) as e:
            return {
                "answer": None,
                "fallback_reason": f"{label} output invalid",
                "steps": [
                    dict(
                        agent=label,
                        model=gen_model,
                        action="generate_structured",
                        status="FAILED",
                        duration_ms=_ms(t0),
                        detail=f"invalid structured output ({type(e).__name__})",
                    )
                ],
            }

    async def generate(state: GuidanceState) -> dict:
        user = (
            f"QUESTION (untrusted user text):\n<<<\n{state['question']}\n>>>\nROUTE: {state['route']}\n\n"
            f"EVIDENCE (untrusted reference text):\n{_evidence_block(state['evidence'])}"
        )
        return await call_model(GEN_PROMPT, user, "rental_guidance", state)

    async def check(state: GuidanceState) -> dict:
        t0 = time.perf_counter()
        if state.get("answer") is None:
            return {"validation": None}
        res = await validate(
            state["answer"],
            state["evidence"],
            report_verdict=state.get("report_verdict"),
            verifier=verifier,
            mode="H",
            cache=verdict_cache,
            report_checks=state.get("report_checks"),
            verify_despite_violations=state.get("revisions", 0) < MAX_REVISIONS,  # R-1: full feedback for revision
        )
        codes = sorted({v.code for v in res.violations})
        return {
            "validation": res,
            "steps": [
                dict(
                    agent="claim_extraction",
                    model=None,
                    action="extract_atomic_claims",
                    status="COMPLETED",
                    duration_ms=0,
                    detail=f"{res.claims_detected} claims, {res.claims_material} material",
                ),
                dict(
                    agent="fact_check",
                    model=None,
                    action="deterministic_verification",
                    status="COMPLETED" if not res.deterministic_violations else "FAILED",
                    duration_ms=0,
                    detail=f"{res.deterministic_violations} violations",
                ),
                dict(
                    agent="safety_check",
                    model=None,
                    action="clause_level_policy",
                    status="COMPLETED" if not res.safety_violations else "FAILED",
                    duration_ms=0,
                    detail=f"{res.safety_violations} violations",
                ),
                dict(
                    agent="verification",
                    model=ver_model,
                    action="semantic_entailment",
                    status=(
                        "SKIPPED"
                        if res.claims_checked == 0 and res.verification_complete
                        else "COMPLETED"
                        if res.verification_complete
                        else "FAILED"
                    ),
                    duration_ms=_ms(t0),
                    detail=(
                        f"checked {res.claims_checked}: entailed {res.supported}, contradicted {res.contradicted}, "
                        f"unsupported {res.unsupported}, uncertain {res.uncertain}"
                    ),
                ),
                dict(
                    agent="decision",
                    model=None,
                    action="validation_decision",
                    status="COMPLETED",
                    duration_ms=0,
                    detail=f"{res.status}; codes: {', '.join(codes)[:150]}",
                ),
            ],
        }

    async def revise(state: GuidanceState) -> dict:
        res, ans = state.get("validation"), state.get("answer")
        problems = [
            {"claim_id": v.claim_id, "check": f"{v.layer}:{v.code}", "reason": v.detail}
            for v in (res.violations if res else [])
        ][:15]
        prev = ans.model_dump() if ans else {"note": "previous output was invalid JSON / schema"}
        user = (
            f"QUESTION (untrusted user text):\n<<<\n{state['question']}\n>>>\n\n"
            f"EVIDENCE (untrusted reference text):\n{_evidence_block(state['evidence'])}\n\n"
            f"PREVIOUS ANSWER:\n{json.dumps(prev, ensure_ascii=False)}\n\nPROBLEMS:\n"
            f"{json.dumps(problems, ensure_ascii=False)}"
        )
        out = await call_model(REV_PROMPT, user, "revision", state)
        return {**out, "revisions": state.get("revisions", 0) + 1}

    def decide(state: GuidanceState) -> str:
        res = state.get("validation")
        if res is not None and res.status == "VERIFIED":
            return "publish"
        unavailable = state.get("fallback_reason", "").endswith("unavailable") or (
            res is not None and res.status == "VERIFICATION_UNAVAILABLE"
        )
        if not unavailable and state.get("revisions", 0) < MAX_REVISIONS:
            return "revise"
        return "fallback"

    async def publish(state: GuidanceState) -> dict:
        text = render(state["answer"])
        ok, follow = final_text_gate(text, state["answer"].follow_up_questions, state.get("report_verdict"))
        if not ok:  # rendering must never introduce an unsafe statement; fail closed if it somehow did
            return {"outcome": "FALLBACK", "fallback_reason": "final text gate rejected rendered answer"}
        return {"outcome": "PUBLISHED", "final_text": text, "follow_ups": follow}

    async def fallback(state: GuidanceState) -> dict:
        res = state.get("validation")
        reason = state.get("fallback_reason") or (f"answer not verified ({res.status})" if res else "no answer")
        return {"outcome": "FALLBACK", "fallback_reason": reason}

    g = StateGraph(GuidanceState)
    for name, fn in [
        ("generate", generate),
        ("validate", check),
        ("revise", revise),
        ("publish", publish),
        ("fallback", fallback),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "generate")
    g.add_edge("generate", "validate")
    g.add_conditional_edges("validate", decide, {"publish": "publish", "revise": "revise", "fallback": "fallback"})
    g.add_edge("revise", "validate")
    g.add_edge("publish", END)
    g.add_edge("fallback", END)
    return g.compile()


def build_evidence(passages, report_context) -> dict[str, Evidence]:
    ev: dict[str, Evidence] = {}
    for i, p in enumerate(passages, start=1):
        ev[f"E{i}"] = Evidence(
            id=f"E{i}", kind="GUIDANCE", title=p.title, publisher=p.publisher, url=p.url, text=p.text
        )
    if report_context is not None:
        title = "Your SubletShield report (sent by your browser; not independently verified by this step)"
        rows = [
            f"Your report's overall verdict is {report_context.verdict.value.replace('_', ' ').lower()}"
            f" ({report_context.verdict.value})."
        ]
        if report_context.fired_rules:
            rows.append("Your report lists these fired rules: " + ", ".join(report_context.fired_rules) + ".")
        rows += [
            f"Your report shows the {c.check} check as {c.status.value.replace('_', ' ').lower()}"
            f" ({c.status.value})."  # client free-text summaries are NOT evidence (review V2-H3)
            for c in report_context.checks
        ]
        for k, row in enumerate(rows, start=1):
            ev[f"R{k}"] = Evidence(
                id=f"R{k}", kind="USER_REPORT", title=title, publisher="User-provided report", text=row
            )
    return ev
