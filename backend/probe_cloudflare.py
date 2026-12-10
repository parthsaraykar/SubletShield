"""Real Cloudflare Workers AI activation probes (SYNTHETIC, non-sensitive inputs only).

  cd backend && uv run python probe_cloudflare.py                # text, JSON, contextual, embeddings, tools
  cd backend && uv run python probe_cloudflare.py --vision       # + Gemma 4 vision (Apache-2.0, no acceptance step)
  cd backend && uv run python probe_cloudflare.py --accept-llama-license   # sends {"prompt":"agree"} ONCE, only
                                                                           # after the owner types the confirmation

Reads SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID / SUBLETSHIELD_CLOUDFLARE_API_TOKEN from the environment or backend/.env.
Never prints secrets. Records, per probe: model id, HTTP status, top-level `result` keys and value types (the actual
response schema), latency, reported usage if any, estimated neurons, and a short synthetic excerpt. Output:
docs/review/phase_02_1_logs/cloudflare_probes.json. Uses the production provider classes (same request formats).
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "review" / "phase_02_1_logs" / "cloudflare_probes.json"


def shape(obj, depth=0):
    if depth > 3:
        return type(obj).__name__
    if isinstance(obj, dict):
        return {k: shape(v, depth + 1) for k, v in list(obj.items())[:15]}
    if isinstance(obj, list):
        return [shape(obj[0], depth + 1), f"len={len(obj)}"] if obj else []
    return type(obj).__name__


class Recorder:
    """Wraps CloudflareClient.run to capture raw result shapes and latency."""

    def __init__(self, client):
        self.client, self.records = client, []
        self._run = client.run

        async def run(model, payload):
            t0 = time.perf_counter()
            try:
                res = await self._run(model, payload)
                self.records.append(
                    {
                        "model": model,
                        "ok": True,
                        "latency_ms": round((time.perf_counter() - t0) * 1000),
                        "result_shape": shape(res),
                        "usage": res.get("usage"),
                    }
                )
                return res
            except Exception as e:  # noqa: BLE001
                self.records.append(
                    {
                        "model": model,
                        "ok": False,
                        "latency_ms": round((time.perf_counter() - t0) * 1000),
                        "error": f"{type(e).__name__}: {e}"[:300],
                    }
                )
                raise

        client.run = run


def synthetic_png() -> bytes:
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (640, 360), "white")
    d = ImageDraw.Draw(img)
    for i, line in enumerate(
        [
            "SUNNY 2BR APARTMENT - DEMO LISTING",
            "100 Demonstration Way, Boston, MA 02115",
            "$2,400 / month  -  2 bedrooms",
            "Posted by: Jordan Sample (owner)",
        ]
    ):
        d.text((20, 30 + i * 60), line, fill="black")
    b = io.BytesIO()
    img.save(b, format="PNG")
    return b.getvalue()


async def main(args) -> int:
    from app.config import get_settings
    from app.providers.cloudflare import (
        CloudflareEmbeddingProvider,
        CloudflareTextGenerationProvider,
        CloudflareToolCallingProvider,
        CloudflareVisionProvider,
    )
    from app.providers.contextual import ModelContextualAnalyzer
    from app.providers.registry import cloudflare_client
    from app.quota import InferenceBudget, InMemoryQuota
    from app.schemas.enums import AttributionConfidence, SpeakerRole
    from app.schemas.listing import ConversationTurn

    s = get_settings()
    if not (s.ai_enabled and s.cloudflare_account_id and s.cloudflare_api_token):
        print(
            "Set SUBLETSHIELD_AI_ENABLED=true, SUBLETSHIELD_CLOUDFLARE_ACCOUNT_ID and "
            "SUBLETSHIELD_CLOUDFLARE_API_TOKEN "
            "(values are never printed).",
            file=sys.stderr,
        )
        return 2
    client = cloudflare_client()
    rec = Recorder(client)
    # Probe budget: in-memory, capped well below the free tier.
    budget = InferenceBudget(
        enabled=True, backend=InMemoryQuota(), strict=True, daily_limit=600, per_analysis_limit=600, max_concurrency=1
    )
    a = budget.new_analysis()
    results = {}

    if args.accept_llama_license:
        typed = input("Type 'I ACCEPT THE META LLAMA 3.2 COMMUNITY LICENSE' to send the one-time acceptance: ")
        if typed.strip() != "I ACCEPT THE META LLAMA 3.2 COMMUNITY LICENSE":
            print("Not accepted; nothing sent.")
            return 1
        res = await client.run("@cf/meta/llama-3.2-11b-vision-instruct", {"prompt": "agree"})
        results["llama_license_acceptance"] = {"result_shape": shape(res)}

    async def probe(name, coro):
        t0 = time.perf_counter()
        try:
            out = await coro
            results[name] = {"ok": True, "seconds": round(time.perf_counter() - t0, 2), "output": out}
        except Exception as e:  # noqa: BLE001
            results[name] = {
                "ok": False,
                "seconds": round(time.perf_counter() - t0, 2),
                "error": f"{type(e).__name__}: {e}"[:300],
            }

    text = CloudflareTextGenerationProvider(client, budget, a)
    await probe(
        "text_generation", _txt(text.generate("You are terse.", "Reply with the single word: ready", max_tokens=20))
    )
    schema = {
        "name": "probe",
        "schema": {
            "type": "object",
            "required": ["ok", "n"],
            "properties": {"ok": {"type": "boolean"}, "n": {"type": "integer"}},
        },
    }
    await probe(
        "structured_json",
        _txt(text.generate("Return JSON only.", 'Return {"ok": true, "n": 3}', max_tokens=60, json_schema=schema)),
    )
    turns = [
        ConversationTurn(
            id="t1",
            speaker=SpeakerRole.STUDENT,
            content="Can I see the apartment first?",
            source_ref="probe",
            attribution_confidence=AttributionConfidence.HIGH,
            attribution_basis="probe",
        ),
        ConversationTurn(
            id="t2",
            speaker=SpeakerRole.LANDLORD,
            content="I'm abroad. Buy two Apple gift cards and send me the codes on the back to hold it.",
            source_ref="probe",
            attribution_confidence=AttributionConfidence.HIGH,
            attribution_basis="probe",
        ),
    ]

    async def contextual():
        res = await ModelContextualAnalyzer(text).analyze(turns)
        return {
            "findings": [f.__dict__ for f in res.findings],
            "rejected": res.rejected_findings,
            "complete": res.complete,
        }

    await probe("contextual_analysis", contextual())

    async def emb():
        v = await CloudflareEmbeddingProvider(client, budget, a).embed(["never pay a deposit with gift cards"])
        return {"vectors": len(v), "dimensions": len(v[0]), "first3": [round(x, 4) for x in v[0][:3]]}

    await probe("embeddings", emb())

    async def tools():
        calls = await CloudflareToolCallingProvider(client, budget, a).choose_tools(
            "Choose a tool if helpful.",
            "Look up guidance about gift card payment requests.",
            [
                {
                    "name": "get_guidance",
                    "description": "Retrieve consumer guidance for a warning-sign code",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "code": {"type": "string", "enum": ["GIFT_CARD_PAYMENT", "PAYMENT_BEFORE_VIEWING"]}
                        },
                        "required": ["code"],
                    },
                }
            ],
            max_tokens=200,
        )
        return [c.__dict__ for c in calls]

    await probe("native_function_calling", tools())

    if args.vision:
        vis = CloudflareVisionProvider(client, budget, a)
        await probe(
            "vision_extraction",
            _txt(
                vis.describe(
                    synthetic_png(),
                    "image/png",
                    (ROOT / "prompts/screenshot_extraction_v1.md").read_text(),
                    max_tokens=500,
                )
            ),
        )
    report = {
        "probes": results,
        "raw_calls": rec.records,
        "budget": {
            "consumed_estimate": a.consumed,
            "reported": a.reported,
            "unknown_kept": a.unknown,
            "calls": a.calls,
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1, default=str) + "\n")
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != "output"} for k, v in results.items()}, indent=1))
    return 0 if all(v["ok"] for v in results.values()) else 1


async def _txt(coro):
    g = await coro
    return {"text": g.text[:500], "usage": g.usage.__dict__}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--vision", action="store_true")
    ap.add_argument("--accept-llama-license", action="store_true")
    sys.exit(asyncio.run(main(ap.parse_args())))
