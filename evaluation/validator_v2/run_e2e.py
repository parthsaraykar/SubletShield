"""End-to-end REAL assistant runs with Validator V2 (supervisor -> retrieval -> generation -> verification ->
revision -> publish/fallback). Measures publication rate, revision success, fallback rate, latency and inference.

  cd backend && SUBLETSHIELD_AI_ENABLED=true uv run python ../evaluation/validator_v2/run_e2e.py

Questions: the 8 rental questions of product_eval_v1 (dev + held-out). Using them here measures the new pipeline's
behaviour and cost; nothing is tuned on the outcome. Output: evaluation/validator_v2/results/e2e.json
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.assistant import AssistantRequest, answer_question  # noqa: E402
from app.providers.registry import assistant_providers, assistant_verifier  # noqa: E402


async def main(limit: int | None = None, tag: str = "") -> int:
    data = json.loads((ROOT / "evaluation" / "product_eval_v1" / "dataset.json").read_text())["splits"]
    qs = [q for sp in ("dev", "heldout") for q in data[sp]["questions"] if q["expect"] == "ANSWER"][:limit]
    rows = []
    for q in qs:
        tools, text, retr, budget = assistant_providers(True)
        verifier = assistant_verifier(budget, True)
        t0 = time.perf_counter()
        a = await answer_question(AssistantRequest(question=q["question"], consent_external_ai=True),
                                  tool_provider=tools, text_provider=text, retriever=retr, verifier=verifier)
        stages: dict[str, float] = {}
        for s in a.agents_trace:
            stages[s.agent] = round(stages.get(s.agent, 0) + s.duration_ms, 1)
        rows.append({"id": q["id"], "answer_mode": a.answer_mode, "validation": a.validation.model_dump(),
                     "seconds": round(time.perf_counter() - t0, 1), "neurons": round(budget.consumed, 1),
                     "stage_ms": stages, "answer_chars": len(a.answer), "citations": len(a.citations),
                     "trace": [(s.agent, s.model, s.status, s.detail[:120]) for s in a.agents_trace]})
        r = rows[-1]
        print(q["id"], r["answer_mode"], r["validation"]["status"], "rev", r["validation"]["revisions"], r["seconds"],
              "s", r["neurons"], "n", r["validation"]["rejection_codes"])
    pub = [r for r in rows if r["answer_mode"] == "GENERATED_GROUNDED"]
    revised = [r for r in rows if r["validation"]["revisions"] > 0]
    summary = {
        "questions": len(rows),
        "published_verified": f"{len(pub)}/{len(rows)}",
        "verified_first_attempt": f"{sum(r['validation']['revisions'] == 0 for r in pub)}/{len(rows)}",
        "revision_success": f"{sum(r in pub for r in revised)}/{len(revised)}",
        "fallback_to_excerpts": f"{len(rows) - len(pub)}/{len(rows)}",
        "median_seconds": sorted(r["seconds"] for r in rows)[len(rows) // 2],
        "median_neurons": sorted(r["neurons"] for r in rows)[len(rows) // 2],
        "total_neurons": round(sum(r["neurons"] for r in rows), 1),
    }
    out = Path(__file__).resolve().parent / "results" / f"e2e{tag}.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="release smoke test: e.g. --limit 3")
    ap.add_argument("--tag", default="", help="output suffix, e.g. _release_smoke (never overwrites e2e.json)")
    a = ap.parse_args()
    sys.exit(asyncio.run(main(a.limit, a.tag)))
