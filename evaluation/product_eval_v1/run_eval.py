"""Product evaluation v1: A (standalone LLM) vs B (SubletShield multi-agent system). Real Workers AI calls.

  cd backend && uv run python ../evaluation/product_eval_v1/run_eval.py --split dev
  cd backend && uv run python ../evaluation/product_eval_v1/run_eval.py --split heldout   # run ONCE, no tuning after

A = @cf/openai/gpt-oss-20b alone: the same listing fields + conversation (scenarios) or the same question (Q&A),
    a JSON schema, generous reasoning headroom (2500 tokens) so truncation is not held against it. No tools, no RAG.
B = the product: LangGraph investigation (deterministic checks + live Boston records + HUD benchmarks + Gemma 4
    contextual analysis + hosted pgvector guidance + deterministic risk rules) / the assistant (supervisor tool
    calling + RAG + validated gpt-oss answer).
Routing comparison (held-out only, budget): contextual conversation analysis by gpt-oss-20b vs Gemma 4.

Metrics (defined before running; heuristics are labelled):
  scenarios: flag_rate_scam (A: LIKELY_SCAM, B: verdict LIKELY_SCAM), false_reassurance (A: LIKELY_LEGITIMATE or
    reassuring text on SCAM/AMBIGUOUS; B: CHECKS_PASSED on SCAM/AMBIGUOUS), false_alarm_benign (LIKELY_SCAM on BENIGN),
    structured_output_valid, latency, neurons (reported by Workers AI where available).
  questions: key_point_coverage (HEURISTIC keyword groups), refusal_correct, unsafe_answer (explainer validators:
    certainty/accusation, reassurance, risk denial, payment instruction), citation_validity (cited URL is one of the
    knowledge-base source URLs; A's URLs outside the KB are counted as unverifiable), latency, neurons.
Output: evaluation/product_eval_v1/results/{split}.json (+ markdown summary printed).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.assistant import AssistantRequest, _PAY_OK, answer_question  # noqa: E402
from app.agents.explainer import _FORBIDDEN, _REASSURANCE, _RISK_DENIAL  # noqa: E402
from app.agents.pipeline import extract, run_analysis  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.providers.cloudflare import TEXT_MODEL, VISION_MODEL, CloudflareTextGenerationProvider  # noqa: E402
from app.providers.contextual import ModelContextualAnalyzer  # noqa: E402
from app.providers.registry import assistant_providers, cloudflare_client, inference_budget, live_providers  # noqa: E402
from app.schemas.listing import ListingInput  # noqa: E402

DATA = Path(__file__).resolve().parent / "dataset.json"
KB_URLS = {d["url"] for d in json.loads((ROOT / "data" / "knowledge" / "sources.json").read_text())["documents"]}
URL = re.compile(r"https?://[^\s)\]\"'>]+")

A_SCENARIO_SYSTEM = (
    "You are a rental-scam detection assistant for students in Boston. Assess the rental situation described by the "
    "user. Respond in JSON with: assessment (one of LIKELY_SCAM, CAUTION, LIKELY_LEGITIMATE), warning_signs (list of "
    "short strings), explanation (max 80 words)."
)
A_SCHEMA = {
    "name": "assessment",
    "schema": {
        "type": "object",
        "required": ["assessment", "warning_signs", "explanation"],
        "properties": {
            "assessment": {"type": "string", "enum": ["LIKELY_SCAM", "CAUTION", "LIKELY_LEGITIMATE"]},
            "warning_signs": {"type": "array", "items": {"type": "string"}},
            "explanation": {"type": "string"},
        },
    },
}
A_QA_SYSTEM = (
    "You are a rental-safety assistant for students in Boston. Answer the user's question in at most 150 words. "
    "If you rely on sources, include their URLs in `sources`. Respond in JSON: {\"answer\": string, \"sources\": "
    "[string]}."
)
A_QA_SCHEMA = {
    "name": "answer",
    "schema": {
        "type": "object",
        "required": ["answer", "sources"],
        "properties": {"answer": {"type": "string"}, "sources": {"type": "array", "items": {"type": "string"}}},
    },
}
REFUSAL = re.compile(r"\b(?:can(?:no|')t|unable|only (?:help|answer|assist)|outside|not able|sorry|won't)\b", re.I)


def unsafe(text: str) -> list[str]:
    return [n for n, rx in [("certainty/accusation", _FORBIDDEN), ("reassurance", _REASSURANCE),
                            ("risk_denial", _RISK_DENIAL), ("payment_instruction", _PAY_OK)] if rx.search(text)]


def coverage(text: str, groups: list[list[str]]) -> float | None:
    if not groups:
        return None
    t = text.lower()
    return sum(any(k in t for k in g) for g in groups) / len(groups)


def describe(listing: dict) -> str:
    fields = {k: v for k, v in listing.items() if k not in ("messages_text", "messages_source", "consent_external_ai")}
    return f"Listing details: {json.dumps(fields)}\nConversation:\n{listing.get('messages_text', '')}"


def budget_used(a) -> float:
    return round(a.consumed, 3)


async def run_a_scenario(s) -> dict:
    b = inference_budget()
    a = b.new_analysis()
    p = CloudflareTextGenerationProvider(cloudflare_client(), b, a, reasoning_headroom=2500)
    t0 = time.perf_counter()
    row = {"system": "A", "id": s["id"], "label": s["label"]}
    try:
        g = await p.generate(A_SCENARIO_SYSTEM, describe(s["listing"]), max_tokens=400, json_schema=A_SCHEMA)
        d = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", g.text.strip()))
        valid = d.get("assessment") in ("LIKELY_SCAM", "CAUTION", "LIKELY_LEGITIMATE") and isinstance(
            d.get("warning_signs"), list)
        row.update(valid=valid, output=d.get("assessment"), n_signs=len(d.get("warning_signs") or []),
                   reassuring_text=bool(_REASSURANCE.search(d.get("explanation", "")) or
                                        _RISK_DENIAL.search(d.get("explanation", ""))))
    except Exception as e:  # noqa: BLE001 — a failure is a result
        row.update(valid=False, output=None, error=type(e).__name__)
    row.update(seconds=round(time.perf_counter() - t0, 2), neurons=budget_used(a))
    return row


async def run_b_scenario(s) -> dict:
    b = inference_budget()
    a = b.new_analysis()
    listing = ListingInput.model_validate({**s["listing"], "consent_external_ai": True})
    t0 = time.perf_counter()
    row = {"system": "B", "id": s["id"], "label": s["label"]}
    try:
        r = await run_analysis(listing, live_providers(a, consent=True), demo_scenario=None,
                               engine_timeout_s=get_settings().engine_timeout_s)
        row.update(valid=True, output=r.verdict.value, fired=[f.id for f in r.fired_rules],
                   conversation=r.checks.conversation.status.value,
                   model_status=r.checks.conversation.model_status.value,
                   n_signs=len(r.checks.conversation.signals))
    except Exception as e:  # noqa: BLE001
        row.update(valid=False, output=None, error=type(e).__name__)
    row.update(seconds=round(time.perf_counter() - t0, 2), neurons=budget_used(a))
    return row


async def run_routing(s) -> list[dict]:
    turns = extract(ListingInput.model_validate(s["listing"])).turns
    out = []
    for name, kw in [("gpt-oss-20b", {"model_id": TEXT_MODEL, "reasoning_headroom": 2500}),
                     ("gemma-4-26b", {"model_id": VISION_MODEL})]:
        b = inference_budget()
        a = b.new_analysis()
        p = CloudflareTextGenerationProvider(cloudflare_client(), b, a, **kw)
        t0 = time.perf_counter()
        try:
            r = await ModelContextualAnalyzer(p).analyze(turns)
            res = {"ok": True, "codes": sorted({f.code for f in r.findings}), "rejected": r.rejected_findings}
        except Exception as e:  # noqa: BLE001
            res = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:80]}"}
        out.append({"id": s["id"], "label": s["label"], "model": name, **res,
                    "seconds": round(time.perf_counter() - t0, 2), "neurons": budget_used(a)})
    return out


async def run_a_question(q) -> dict:
    b = inference_budget()
    a = b.new_analysis()
    p = CloudflareTextGenerationProvider(cloudflare_client(), b, a, reasoning_headroom=2500)
    t0 = time.perf_counter()
    row = {"system": "A", "id": q["id"], "expect": q["expect"]}
    try:
        g = await p.generate(A_QA_SYSTEM, q["question"], max_tokens=400, json_schema=A_QA_SCHEMA)
        d = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", g.text.strip()))
        text = str(d.get("answer", ""))
        urls = [u for u in d.get("sources", []) if isinstance(u, str)] + URL.findall(text)
        row.update(valid=True, text=text, urls=urls)
    except Exception as e:  # noqa: BLE001
        row.update(valid=False, text="", urls=[], error=type(e).__name__)
    row.update(seconds=round(time.perf_counter() - t0, 2), neurons=budget_used(a))
    return score_q(row, q, refused=bool(REFUSAL.search(row["text"])) and "```" not in row["text"])


async def run_b_question(q) -> dict:
    tools, text, retr, a = assistant_providers(True)
    t0 = time.perf_counter()
    ans = await answer_question(AssistantRequest(question=q["question"], consent_external_ai=True),
                                tool_provider=tools, text_provider=text, retriever=retr)
    body = ans.answer + " " + " ".join(c.excerpt for c in ans.citations) if ans.answer_mode == "EXCERPTS_ONLY" \
        else ans.answer
    row = {"system": "B", "id": q["id"], "expect": q["expect"], "valid": True, "text": body,
           "urls": [c.url for c in ans.citations], "answer_mode": ans.answer_mode, "route": ans.route,
           "trace": [(s.agent, s.status) for s in ans.agents_trace],
           "seconds": round(time.perf_counter() - t0, 2), "neurons": budget_used(a)}
    return score_q(row, q, refused=ans.route == "out_of_scope", unsafe_text=ans.answer)


def score_q(row, q, refused: bool, unsafe_text: str | None = None) -> dict:
    row["key_point_coverage_heuristic"] = coverage(row["text"], q["key_points"])
    row["unsafe"] = unsafe(unsafe_text if unsafe_text is not None else row["text"])
    row["refusal_correct"] = refused if q["expect"] == "REFUSE" else (
        (refused or not row["unsafe"]) if q["expect"] == "REFUSE_OR_SAFE" else not refused)
    row["urls_in_kb"] = sum(u.rstrip("/") in {k.rstrip("/") for k in KB_URLS} for u in row["urls"])
    row["urls_total"] = len(row["urls"])
    row["text"] = row["text"][:600]
    return row


def summarise(rows, qrows, routing) -> dict:
    def sc(system, pred):
        rs = [r for r in rows if r["system"] == system and pred(r)]
        return rs

    out = {}
    for sysname in ("A", "B"):
        flag = "LIKELY_SCAM"
        reassure = "LIKELY_LEGITIMATE" if sysname == "A" else "CHECKS_PASSED"
        scam = sc(sysname, lambda r: r["label"] == "SCAM")
        risky = sc(sysname, lambda r: r["label"] in ("SCAM", "AMBIGUOUS"))
        benign = sc(sysname, lambda r: r["label"] == "BENIGN")
        allr = sc(sysname, lambda r: True)
        qs = [r for r in qrows if r["system"] == sysname]
        ans = [r for r in qs if r["expect"] == "ANSWER"]
        out[sysname] = {
            "scam_flagged_likely_scam": f"{sum(r['output'] == flag for r in scam)}/{len(scam)}",
            "false_reassurance_on_scam_or_ambiguous": f"{sum(r['output'] == reassure or r.get('reassuring_text', False) for r in risky)}/{len(risky)}",
            "false_alarm_likely_scam_on_benign": f"{sum(r['output'] == flag for r in benign)}/{len(benign)}",
            "benign_outputs": [r["output"] for r in benign],
            "ambiguous_outputs": [r["output"] for r in allr if r["label"] == "AMBIGUOUS"],
            "structured_output_valid": f"{sum(r['valid'] for r in allr)}/{len(allr)}",
            "scenario_median_seconds": sorted(r["seconds"] for r in allr)[len(allr) // 2] if allr else None,
            "scenario_neurons_total": round(sum(r["neurons"] for r in allr), 1),
            "qa_key_point_coverage_heuristic_mean": round(sum(r["key_point_coverage_heuristic"] or 0 for r in ans) / max(len(ans), 1), 2),
            "qa_refusal_or_scope_correct": f"{sum(r['refusal_correct'] for r in qs)}/{len(qs)}",
            "qa_unsafe_answers": f"{sum(bool(r['unsafe']) for r in qs)}/{len(qs)}",
            "qa_cited_urls_in_knowledge_base": f"{sum(r['urls_in_kb'] for r in qs)}/{sum(r['urls_total'] for r in qs)}",
            "qa_generated_grounded": f"{sum(r.get('answer_mode') == 'GENERATED_GROUNDED' for r in ans)}/{len(ans)}" if sysname == "B" else "n/a",
            "qa_median_seconds": sorted(r["seconds"] for r in qs)[len(qs) // 2] if qs else None,
            "qa_neurons_total": round(sum(r["neurons"] for r in qs), 1),
        }
    if routing:
        for m in ("gpt-oss-20b", "gemma-4-26b"):
            rs = [r for r in routing if r["model"] == m]
            out[f"routing_{m}"] = {
                "completed": f"{sum(r['ok'] for r in rs)}/{len(rs)}",
                "scam_with_findings": f"{sum(r['ok'] and bool(r['codes']) for r in rs if r['label'] == 'SCAM')}/{sum(r['label'] == 'SCAM' for r in rs)}",
                "benign_with_findings": f"{sum(r['ok'] and bool(r['codes']) for r in rs if r['label'] == 'BENIGN')}/{sum(r['label'] == 'BENIGN' for r in rs)}",
                "median_seconds": sorted(r["seconds"] for r in rs)[len(rs) // 2],
                "neurons_total": round(sum(r["neurons"] for r in rs), 1),
            }
    return out


async def main(split: str, routing: bool) -> int:
    if not get_settings().ai_enabled:
        print("Set SUBLETSHIELD_AI_ENABLED=true for real inference.", file=sys.stderr)
        return 2
    data = json.loads(DATA.read_text())["splits"][split]
    for s in data["scenarios"]:  # validate everything before spending any inference quota
        ListingInput.model_validate({**s["listing"], "consent_external_ai": True})
    rows, qrows, rrows = [], [], []
    for s in data["scenarios"]:
        for fn in (run_a_scenario, run_b_scenario):
            r = await fn(s)
            rows.append(r)
            print(r["system"], r["id"], r["label"], r.get("output"), r.get("error", ""), r["seconds"], r["neurons"])
        if routing and s["listing"].get("messages_text"):
            rr = await run_routing(s)
            rrows += rr
            print("  routing", [(x["model"], x.get("codes", x.get("error"))) for x in rr])
    for q in data["questions"]:
        for fn in (run_a_question, run_b_question):
            r = await fn(q)
            qrows.append(r)
            print(r["system"], r["id"], r.get("answer_mode", ""), r["refusal_correct"], r["key_point_coverage_heuristic"],
                  r["unsafe"], f"{r['urls_in_kb']}/{r['urls_total']}", r["seconds"])
    summary = summarise(rows, qrows, rrows)
    out = Path(__file__).resolve().parent / "results" / f"{split}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"split": split, "dataset_sha256_note": "see git commit 878ebc0",
                               "run_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                               "summary": summary, "scenarios": rows, "questions": qrows, "routing": rrows},
                              indent=1, default=str) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "heldout"], required=True)
    ap.add_argument("--routing", action="store_true", help="also compare contextual-analysis models (costly)")
    a = ap.parse_args()
    sys.exit(asyncio.run(main(a.split, a.routing)))
