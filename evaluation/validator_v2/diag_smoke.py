"""Diagnostic rerun of the 3 release-smoke questions with full internals captured: raw model responses (finish reason,
token usage, content), every validator result (segments, violations, verdicts). Instrumentation is patched into this
process only; no product code changes. Not a measurement of answer quality.

  cd backend && SUBLETSHIELD_AI_ENABLED=true uv run python ../evaluation/validator_v2/diag_smoke.py \
      ../evaluation/validator_v2/results/e2e_release_smoke_diagnostic.json
"""
import asyncio, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import app.providers.cloudflare as cf  # noqa: E402
import app.agents.guidance_graph as gg  # noqa: E402
from app.agents.assistant import AssistantRequest, answer_question  # noqa: E402
from app.providers.registry import assistant_providers, assistant_verifier  # noqa: E402

CALLS, VALIDATIONS = [], []
_orig_run = cf.CloudflareClient.run


async def run(self, model, payload):
    t0 = time.perf_counter()
    try:
        res = await _orig_run(self, model, payload)
    except Exception as e:
        CALLS.append({"model": model, "error": f"{type(e).__name__}: {e}"[:300], "ms": round((time.perf_counter() - t0) * 1000)})
        raise
    ch = (res.get("choices") or [{}])[0] if isinstance(res.get("choices"), list) else {}
    msg = ch.get("message") or {}
    content = msg.get("content") if msg else res.get("response")
    CALLS.append({"model": model, "max_tokens": payload.get("max_tokens"), "has_schema": "response_format" in payload,
                  "finish_reason": ch.get("finish_reason"), "usage": res.get("usage"),
                  "content": content if isinstance(content, str) else json.dumps(content)[:6000],
                  "reasoning_chars": len(msg.get("reasoning") or msg.get("reasoning_content") or ""),
                  "ms": round((time.perf_counter() - t0) * 1000)})
    return res

cf.CloudflareClient.run = run
_orig_validate = gg.validate


async def validate(*a, **k):
    r = await _orig_validate(*a, **k)
    VALIDATIONS.append({"answer": a[0].model_dump(), "result": r.model_dump()})
    return r

gg.validate = validate


async def main(out):
    if len(sys.argv) > 2:  # explicit questions: id=question
        qs = [{"id": a.split("=", 1)[0], "question": a.split("=", 1)[1]} for a in sys.argv[2:]]
    else:
        data = json.loads((ROOT / "evaluation/product_eval_v1/dataset.json").read_text())["splits"]
        qs = [q for sp in ("dev", "heldout") for q in data[sp]["questions"] if q["expect"] == "ANSWER"][:3]
    rows = []
    for q in qs:
        CALLS.clear(); VALIDATIONS.clear()
        tools, text, retr, budget = assistant_providers(True)
        verifier = assistant_verifier(budget, True)
        a = await answer_question(AssistantRequest(question=q["question"], consent_external_ai=True),
                                  tool_provider=tools, text_provider=text, retriever=retr, verifier=verifier)
        rows.append({"id": q["id"], "question": q["question"], "answer_mode": a.answer_mode,
                     "status": a.validation.status, "neurons": round(budget.consumed, 1),
                     "trace": [(s.agent, s.model, s.status, s.detail) for s in a.agents_trace],
                     "calls": list(CALLS), "validations": list(VALIDATIONS)})
        print(q["id"], a.answer_mode, a.validation.status, round(budget.consumed, 1), "n")
    Path(out).write_text(json.dumps(rows, indent=1, default=str))

asyncio.run(main(sys.argv[1]))
