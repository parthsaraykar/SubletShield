"""Fresh production smoke set runner (HTTP, real infrastructure). Judges each case against expectations written in
dataset.json BEFORE any run. Not an accuracy benchmark.

  cd backend && uv run python ../evaluation/production_smoke/run_smoke.py --base http://127.0.0.1:8765 --tag local
  (base = a server with real Workers AI / Supabase; for the deployed site, AI-consented requests additionally need a
   beta code and a human-solved Turnstile token, so production AI journeys are run manually: see
   docs/PRODUCTION_FUNCTIONAL_VERIFICATION.md)

Neurons per request = change in the hosted daily quota counter (read-only operator query); only meaningful when no
other AI traffic runs at the same time.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))


def quota_used() -> float | None:
    try:
        import psycopg

        from app.config import get_settings

        url = get_settings().admin_database_url
        if url is None:
            return None
        with psycopg.connect(url.get_secret_value(), connect_timeout=10) as c:
            r = c.execute(
                "select used from public.quota_counters where quota_day=(now() at time zone 'utc')::date"
            ).fetchone()
            return float(r[0]) if r else 0.0
    except Exception:  # noqa: BLE001 — measurement only
        return None


def timed(fn):
    q0, t0 = quota_used(), time.perf_counter()
    r = fn()
    dt, q1 = round(time.perf_counter() - t0, 1), quota_used()
    return r, dt, (round(q1 - q0, 1) if q0 is not None and q1 is not None else None)


def check(expect: dict, rep: dict) -> list[str]:
    fails = []
    st = {k.lower(): v.get("status") for k, v in (rep.get("checks") or {}).items()}
    if "verdict" in expect and rep.get("verdict") not in expect["verdict"]:
        fails.append(f"verdict {rep.get('verdict')} not in {expect['verdict']}")
    if "verdict_not" in expect and rep.get("verdict") in expect["verdict_not"]:
        fails.append(f"verdict {rep.get('verdict')} must not be {expect['verdict_not']}")
    for name in ("conversation", "rent", "property", "landlord"):
        if name in expect and st.get(name) not in expect[name]:
            fails.append(f"{name} {st.get(name)} not in {expect[name]}")
        if f"{name}_not" in expect and st.get(name) in expect[f"{name}_not"]:
            fails.append(f"{name} {st.get(name)} must not be {expect[name + '_not']}")
    return fails


def trace_models(trace) -> list[str]:
    return sorted({(s.get("model") or "").split("/")[-1] for s in trace or [] if s.get("model")})


def main(base: str, tag: str, only: set[str] | None, dataset: Path | None = None, origin: str = "https://subletshield.pages.dev",
         outdir: Path | None = None) -> int:
    data = json.loads((dataset or HERE / "dataset.json").read_text())
    c = httpx.Client(base_url=base, timeout=300, headers={"origin": origin})
    out: dict = {"base": base, "tag": tag, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "investigations": [], "screenshots": [], "questions": []}
    reports: dict = {}
    for case in data["investigations"]:
        if only and case["id"] not in only:
            continue
        r, dt, n = timed(lambda: c.post("/api/v1/analyses", json={"listing": case["listing"]}))
        rep = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        reports[case["id"]] = rep
        conv = (rep.get("checks") or {}).get("conversation") or (rep.get("checks") or {}).get("CONVERSATION") or {}
        row = {"id": case["id"], "kind": case["kind"], "http": r.status_code, "seconds": dt, "neurons": n,
               "verdict": rep.get("verdict"), "mode": rep.get("mode"),
               "checks": {k: v.get("status") for k, v in (rep.get("checks") or {}).items()},
               "conversation_model_status": conv.get("model_status"),
               "conversation_evidence": [{k: e.get(k) for k in ("speaker", "excerpt", "quote", "text", "signal")
                                          if e.get(k)} for e in (conv.get("evidence") or [])][:6],
               "fired_rules": rep.get("fired_rules"),
               "trace": [(s.get("node"), s.get("status"), round(s.get("duration_ms") or 0), (s.get("detail") or "")[:90])
                         for s in rep.get("execution_trace") or []],
               "fails": check(case["expect"], rep) if r.status_code == 200 else [f"HTTP {r.status_code}"]}
        out["investigations"].append(row)
        print(row["id"], row["http"], row["verdict"], row["checks"], f"{dt}s {n}n", "FAIL" if row["fails"] else "ok",
              row["fails"])
    for case in data["screenshots"]:
        if only and case["id"] not in only:
            continue
        files = [(field, (name, (HERE / "inputs" / name).read_bytes(),
                          "image/jpeg" if name.endswith(".jpg") else "image/png"))
                 for field, names in case["files"].items() for name in names]
        r, dt, n = timed(lambda: c.post("/api/v1/extractions", data={"consent_external_ai": "true"}, files=files))
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        out["screenshots"].append({"id": case["id"], "http": r.status_code, "seconds": dt, "neurons": n,
                                   "response": body})
        print(case["id"], r.status_code, f"{dt}s {n}n", json.dumps(body)[:400])
    for q in data["questions"]:
        if only and q["id"] not in only:
            continue
        body = {"question": q["q"], "consent_external_ai": True}
        if q.get("context_from") and reports.get(q["context_from"]):
            rep = reports[q["context_from"]]
            # Same shape as the frontend's reportContext() (frontend/src/lib/api.ts): rule ids + check summaries.
            body["report_context"] = {"verdict": rep["verdict"],
                                      "fired_rules": [f["id"] if isinstance(f, dict) else f
                                                      for f in rep.get("fired_rules") or []][:20],
                                      "checks": [{"check": k.lower(), "status": v["status"],
                                                  "summary": (v.get("summary") or "")[:400]}
                                                 for k, v in (rep.get("checks") or {}).items()]}
        r, dt, n = timed(lambda: c.post("/api/v1/assistant", json=body))
        a = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        row = {"id": q["id"], "http": r.status_code, "seconds": dt, "neurons": n, "route": a.get("route"),
               "answer_mode": a.get("answer_mode"), "answer": a.get("answer"),
               "validation": a.get("validation"), "citations": [(x.get("title"), x.get("url")) for x in
                                                                a.get("citations") or []],
               "models": trace_models(a.get("agents_trace")),
               "trace": [(s.get("agent"), (s.get("model") or "").split("/")[-1], s.get("status"),
                          round(s.get("duration_ms") or 0), (s.get("detail") or "")[:100])
                         for s in a.get("agents_trace") or []]}
        out["questions"].append(row)
        v = row["validation"] or {}
        print(q["id"], r.status_code, row["route"], row["answer_mode"], v.get("status"), v.get("rejection_codes"),
              f"{dt}s {n}n", row["models"])
    ((outdir or HERE / "results") / f"{tag}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--only", default="")
    ap.add_argument("--dataset", default="")
    ap.add_argument("--origin", default="https://subletshield.pages.dev")
    ap.add_argument("--outdir", default="")
    a = ap.parse_args()
    sys.exit(main(a.base, a.tag, set(a.only.split(",")) if a.only else None, Path(a.dataset) if a.dataset else None,
                  a.origin, Path(a.outdir) if a.outdir else None))
