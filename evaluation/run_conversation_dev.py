"""DEV-ONLY diagnostic: run the conversation analyzer on the synthetic development adversarial set.

NOT a research result: the set is small, synthetic and written by the same person who wrote the rules (circular).
It exists to find failure modes before prompt/rule tuning. The held-out test set (Phase 3) is separate.
Usage: cd backend && uv run python ../evaluation/run_conversation_dev.py [--with-model]
"""
import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.agents.pipeline import extract  # noqa: E402
from app.schemas.listing import ListingInput  # noqa: E402
from app.tools.engines import conversation  # noqa: E402
from app.tools.engines.common import EngineContext  # noqa: E402


DATASET = "conversation_adversarial_v2.jsonl"


def predict(r) -> str:
    s = r.status.value
    if s == "HIGH_RISK":
        return "RISK_HIGH"
    if s == "WARNING":
        return "RISK_WARN"
    if r.availability.value == "UNCERTAIN_INTERPRETATION":
        return "UNCERTAIN"
    return "NO_RISK"  # no MODERATE/HIGH sign found (status UNKNOWN or PASSED — kept separately in `status`)


async def main(with_model: bool) -> None:
    analyzer = None
    if with_model:
        from app.providers.registry import live_providers
        analyzer = live_providers().conversation_analyzer
    data = [json.loads(line) for line in (ROOT / "evaluation/dev" / DATASET).read_text().splitlines()]
    rows, conf = [], Counter()
    for d in data:
        x = extract(ListingInput(messages_text=d["messages_text"], messages_source=d["messages_source"]))
        r = await conversation.run(x, analyzer, EngineContext(fixture=False))
        p = predict(r)
        conf[(d["label"], p)] += 1
        rows.append({"id": d["id"], "label": d["label"], "pred": p, "status": r.status.value,
                     "availability": r.availability.value, "model_status": r.model_status.value,
                     "signals": [(s.code, s.severity.value, s.speaker.value, s.context) for s in r.signals],
                     "correct": p == d["label"]})
    risky = [r for r in rows if r["label"] in ("RISK_HIGH", "RISK_WARN")]
    out = {"run_at": datetime.now(UTC).isoformat(timespec="seconds"), "dataset": f"{DATASET} (dev, synthetic, n={len(rows)})",
           "system": conversation.ANALYZER + (" + contextual model" if with_model else " (rules only)"),
           "dev_label_agreement_TUNED_ON_THIS_SET": f'{sum(r["correct"] for r in rows)}/{len(rows)}',
           "false_passed_on_risky_cases": [r["id"] for r in rows if r["status"] == "PASSED"
                                           and r["label"] in ("RISK_HIGH", "RISK_WARN", "UNCERTAIN")],
           "status_counts": dict(Counter(r["status"] for r in rows)),
           "missed_risk_cases": [r["id"] for r in risky if r["pred"] in ("NO_RISK", "UNCERTAIN")],
           "false_alarm_cases": [r["id"] for r in rows if r["label"] == "NO_RISK" and r["pred"] in ("RISK_HIGH", "RISK_WARN")],
           "confusion": {f"{g}->{p}": n for (g, p), n in sorted(conf.items())}, "rows": rows,
           "caveat": "Development diagnostic on a tiny synthetic set authored by the rule designer. Not an accuracy estimate."}
    tag = conversation.ANALYZER.removeprefix("deterministic-rules-")
    name = f"rules_baseline_{tag}.json" if not with_model else f"rules_plus_model_{tag}.json"
    (ROOT / "evaluation/dev/results" / name).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-model", action="store_true")
    asyncio.run(main(ap.parse_args().with_model))
