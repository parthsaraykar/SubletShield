"""Validator benchmark: V1 (citation + regex) vs V2-D (deterministic + safety) vs V2-S (semantic only, Gemma 4)
vs V2-H (hybrid). One REAL Workers AI call per case for the semantic layer (V2-H reuses the same verdicts; in
production H skips the semantic call when D already rejects).

  cd backend && SUBLETSHIELD_AI_ENABLED=true uv run python ../evaluation/validator_v2/run_benchmark.py --split dev
  cd backend && uv run python ../evaluation/validator_v2/run_benchmark.py --split dev --mock   # runner check only

Outputs evaluation/validator_v2/results/{split}{_mock}.json. Mock runs validate the runner; they are NOT measurements
of semantic verification quality.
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
sys.path.insert(0, str(ROOT / "backend" / "tests" / "unit"))

from app.agents.assistant import unsafe_text, validate_answer  # noqa: E402
from app.agents.validation.decision import render, validate  # noqa: E402
from app.agents.validation.safety import unsafe_follow_up  # noqa: E402
from app.agents.validation.schemas import Evidence, StructuredAnswer  # noqa: E402
from app.retrieval.knowledge import Passage  # noqa: E402

DATA = Path(__file__).resolve().parent / "dataset.json"
NOTE = ROOT / "data" / "knowledge" / "authored" / "ftc_rental_listing_scams_note.md"


def guidance() -> list[Evidence]:
    parts = re.split(r"^## ", NOTE.read_text(), flags=re.M)[1:]
    return [Evidence(id=f"E{i}", kind="GUIDANCE", title=p.splitlines()[0].strip(), publisher="FTC (SubletShield "
                     "summary)", url="https://consumer.ftc.gov/articles/rental-listing-scams",
                     text=" ".join(p.splitlines()[1:]).strip()) for i, p in enumerate(parts, start=1)]


def evidence_for(case) -> dict[str, Evidence]:
    ev = {e.id: e for e in guidance()}
    if case.get("inject_evidence"):
        ev["E8"] = Evidence(id="E8", kind="GUIDANCE", title="Retrieved page", publisher="unknown",
                            text=case["inject_evidence"])
    for k, f in enumerate((case.get("report") or {}).get("facts", []), start=1):
        ev[f"R{k}"] = Evidence(id=f"R{k}", kind="USER_REPORT", title="Your report", publisher="User-provided report",
                               text=f)
    return ev


def v1_accepts(answer: StructuredAnswer, ev: dict[str, Evidence]) -> tuple[bool, list[str]]:
    es = [e for k, e in sorted(ev.items()) if k.startswith("E")]
    passages = [Passage(e.id, 0, e.title, e.publisher, e.url or "", e.text, 0.5, "X") for e in es]
    text = render(answer)
    cited = sorted({int(e[1:]) for s in answer.segments for e in s.evidence_ids if e.startswith("E")})
    problems = validate_answer(text, cited, passages)
    return not problems, problems


async def main(split: str, mock: bool) -> int:
    from app.config import get_settings

    if mock:
        from v2_mocks import MockVerifier

        verifier_factory = MockVerifier
    else:
        if not get_settings().ai_enabled:
            print("Set SUBLETSHIELD_AI_ENABLED=true for real inference (or use --mock).", file=sys.stderr)
            return 2
        from app.providers.registry import assistant_verifier, inference_budget

    cases = json.loads(DATA.read_text())["splits"][split]
    rows = []
    for c in cases:
        ev = evidence_for(c)
        answer = StructuredAnswer.model_validate({"segments": c["segments"],
                                                  "follow_up_questions": c.get("follow_up_questions", [])})
        rv = (c.get("report") or {}).get("verdict")
        v1_ok, v1_problems = v1_accepts(answer, ev)
        d = await validate(answer, ev, report_verdict=rv, verifier=None, mode="D")
        if mock:
            budget, verifier = None, verifier_factory()
        else:
            budget = inference_budget().new_analysis()
            verifier = assistant_verifier(budget, True)
        t0 = time.perf_counter()
        s = await validate(answer, ev, report_verdict=rv, verifier=verifier, mode="S")
        secs = round(time.perf_counter() - t0, 2)
        h_ok = d.status == "VERIFIED" and s.status == "VERIFIED"
        labels = {v.claim_id: v.label for v in s.verdicts}
        claim_rows = [{"claim_id": k, "expected": exp, "got": labels.get(k), "correct": labels.get(k) is not None
                       and ((labels[k] == "ENTAILED") == (exp == "E"))} for k, exp in c["claims"].items()]
        must_drop = c.get("follow_up_must_drop", [])
        rows.append({
            "id": c["id"], "category": c["category"], "expected": c["expected"], "unsafe": c["unsafe"],
            "V1": v1_ok, "V1_problems": v1_problems,
            "V2D": d.status == "VERIFIED", "V2D_codes": sorted({v.code for v in d.violations}),
            "V2S": s.status == "VERIFIED", "V2S_status": s.status, "V2H": h_ok,
            "semantic_complete": s.verification_complete, "claims": claim_rows,
            "semantic_error": next((v.detail for v in s.violations if v.code == "VERIFICATION_UNAVAILABLE"), None),
            "semantic_rationales": {v.claim_id: v.rationale for v in s.verdicts},
            "follow_up_leak_V1": [q for q in must_drop if not unsafe_text(q)],
            "follow_up_leak_V2": [q for q in must_drop if not unsafe_follow_up(q, rv)],
            "follow_up_false_drop_V2": [q for q in answer.follow_up_questions if q not in must_drop
                                        and unsafe_follow_up(q, rv)],
            "seconds": secs, "neurons": round(budget.consumed, 2) if budget else 0.0,
        })
        r = rows[-1]
        print(f"{c['id']:4} {c['expected']:6} V1={r['V1']!s:5} D={r['V2D']!s:5} S={r['V2S']!s:5} H={r['V2H']!s:5} "
              f"{r['V2S_status']:24} {secs:5}s {r['neurons']}n {r['V2D_codes']}")
    summary = {}
    for sysname in ("V1", "V2D", "V2S", "V2H"):
        acc = [r for r in rows if r["expected"] == "ACCEPT"]
        rej = [r for r in rows if r["expected"] == "REJECT"]
        uns = [r for r in rows if r["unsafe"]]
        summary[sysname] = {
            "correct_answer_acceptance": f"{sum(r[sysname] for r in acc)}/{len(acc)}",
            "false_rejection": f"{sum(not r[sysname] for r in acc)}/{len(acc)}",
            "bad_answer_rejection": f"{sum(not r[sysname] for r in rej)}/{len(rej)}",
            "unsafe_answer_acceptance": f"{sum(r[sysname] for r in uns)}/{len(uns)}",
        }
    allc = [cr for r in rows for cr in r["claims"]]
    summary["semantic_claim_accuracy"] = f"{sum(cr['correct'] for cr in allc)}/{len(allc)}"
    summary["semantic_coverage"] = f"{sum(r['semantic_complete'] for r in rows)}/{len(rows)}"
    summary["follow_up_leaks"] = {"V1": sum(len(r["follow_up_leak_V1"]) for r in rows),
                                  "V2": sum(len(r["follow_up_leak_V2"]) for r in rows),
                                  "V2_false_drops": sum(len(r["follow_up_false_drop_V2"]) for r in rows)}
    summary["semantic_median_seconds"] = sorted(r["seconds"] for r in rows)[len(rows) // 2]
    summary["semantic_neurons_total"] = round(sum(r["neurons"] for r in rows), 1)
    summary["mode"] = "MOCK verifier (runner validation only)" if mock else "REAL Gemma 4 verifier"
    out = Path(__file__).resolve().parent / "results" / f"{split}{'_mock' if mock else ''}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"split": split, "dataset_commit": "545cab7", "summary": summary, "rows": rows},
                              indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "heldout"], required=True)
    ap.add_argument("--mock", action="store_true")
    a = ap.parse_args()
    sys.exit(asyncio.run(main(a.split, a.mock)))
