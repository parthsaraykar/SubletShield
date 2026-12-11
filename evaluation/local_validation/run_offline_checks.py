"""Local validation (2026-12-11): deterministic + failure-handling checks against the LOCAL app (real Boston records,
HUD snapshot, hosted Supabase). Expectations are fixed below BEFORE running. No model inference is used: AI-consented
cases run while the quota guard is active and must degrade honestly.
  python3 evaluation/local_validation/run_offline_checks.py http://127.0.0.1:8000
"""
import json, sys, urllib.error, urllib.request
from pathlib import Path

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8000"
HERE = Path(__file__).resolve().parent


def post(path, body=None, files=None):
    if files is not None:
        import uuid
        b = uuid.uuid4().hex
        parts = []
        for k, v in body.items():
            parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        for field, (name, data, ctype) in files:
            parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{name}\"\r\nContent-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n")
        data, ctype = b"".join(parts) + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"
    else:
        data, ctype = (body if isinstance(body, bytes) else json.dumps(body).encode()), "application/json"
    req = urllib.request.Request(BASE + path, data=data, method="POST", headers={"content-type": ctype, "origin": "http://localhost:3000"})
    try:
        r = urllib.request.urlopen(req, timeout=120); return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try: return e.code, json.load(e)
        except Exception: return e.code, {}


CONV_BENIGN = ("Landlord: Hi! You can tour the apartment on Saturday at 11am.\nMe: Great. Is the deposit due before the tour?\n"
               "Landlord: No, you only pay the first month and security deposit when we sign the lease at our office.")
CASES = [
  ("A manual Boston listing", "/api/v1/analyses", {"listing": {"address": "249 Commonwealth Ave, Boston, MA 02116", "advertised_rent_usd": 3400,
     "rental_type": "ENTIRE_UNIT", "bedrooms": 2, "listing_url": "https://example.com/listing/249-comm"}},
   {"http": 200, "property": ["PASSED"], "rent": ["PASSED"], "verdict_not": ["LIKELY_SCAM"], "landlord_not": ["PASSED"]}),
  ("D benign conversation", "/api/v1/analyses", {"listing": {"address": "249 Commonwealth Ave, Boston, MA 02116", "advertised_rent_usd": 3400,
     "rental_type": "ENTIRE_UNIT", "bedrooms": 2, "messages_text": CONV_BENIGN, "messages_source": "FULL_CONVERSATION"}},
   {"http": 200, "conversation_not": ["HIGH_RISK", "WARNING"], "verdict_not": ["LIKELY_SCAM"]}),
  ("E ambiguous / incomplete", "/api/v1/analyses", {"listing": {"address": "10 School St, Boston, MA",
     "messages_text": "Landlord: Rent is $1,800.\nLandlord: Sorry, it is $2,400 now because of demand.", "messages_source": "LANDLORD_ONLY"}},
   {"http": 200, "property": ["UNKNOWN"], "rent": ["UNKNOWN"], "verdict_not": ["CHECKS_PASSED"], "missing_nonempty": True}),
  ("H unsupported rental type", "/api/v1/analyses", {"listing": {"zip_code": "02115", "advertised_rent_usd": 2000, "rental_type": "PENTHOUSE"}},
   {"http": 422}),
  ("H missing data (empty listing)", "/api/v1/analyses", {"listing": {}}, {"http": 422}),
  ("H malformed JSON", "/api/v1/analyses", b"{not json", {"http": 422}),
  ("H AI requested while quota guard is active", "/api/v1/analyses", {"listing": {"messages_text": "Landlord: Send the deposit by Zelle before the viewing.",
     "messages_source": "LANDLORD_ONLY", "consent_external_ai": True}},
   {"http": 200, "conversation": ["HIGH_RISK"], "model_status": ["QUOTA_EXHAUSTED", "FAILED", "NOT_CONFIGURED"]}),
  ("H assistant AI requested while quota guard is active", "/api/v1/assistant", {"question": "Should I pay a deposit before viewing?", "consent_external_ai": True},
   {"http": 200, "answer_mode": ["EXCERPTS_ONLY"], "citations_nonempty": True}),
]

rows = []
for name, path, body, exp in CASES:
    code, r = post(path, body)
    st = {k: v.get("status") for k, v in (r.get("checks") or {}).items()} if isinstance(r, dict) else {}
    fails = []
    if code != exp["http"]: fails.append(f"http {code}")
    if code == 200 and path.endswith("analyses"):
        for k in ("property", "rent", "conversation", "landlord"):
            if k in exp and st.get(k) not in exp[k]: fails.append(f"{k}={st.get(k)}")
            if f"{k}_not" in exp and st.get(k) in exp[f"{k}_not"]: fails.append(f"{k}={st.get(k)} not allowed")
        if "verdict_not" in exp and r["verdict"] in exp["verdict_not"]: fails.append(f"verdict={r['verdict']}")
        if exp.get("missing_nonempty") and not r.get("missing_information"): fails.append("no missing_information")
        if "model_status" in exp and r["checks"]["conversation"]["model_status"] not in exp["model_status"]:
            fails.append(f"model_status={r['checks']['conversation']['model_status']}")
    if code == 200 and path.endswith("assistant"):
        if r["answer_mode"] not in exp["answer_mode"]: fails.append(f"mode={r['answer_mode']}")
        if exp.get("citations_nonempty") and not r.get("citations"): fails.append("no citations")
    summ = {k: (v.get("summary") or "")[:110] for k, v in (r.get("checks") or {}).items()} if isinstance(r, dict) else {}
    rows.append({"case": name, "http": code, "verdict": r.get("verdict"), "checks": st, "summaries": summ,
                 "model_status": (r.get("checks") or {}).get("conversation", {}).get("model_status"),
                 "answer_mode": r.get("answer_mode"), "trace": [(t.get("agent"), t.get("status"), (t.get("detail") or "")[:80]) for t in r.get("agents_trace") or []],
                 "error": (r.get("error") or {}).get("fields") or (r.get("error") or {}).get("code"), "fails": fails})
    print(("FAIL " if fails else "ok   ") + f"{name:46s} {code} {r.get('verdict') or r.get('answer_mode') or ''} {st} {fails or ''}")

# Invalid upload (not an image), no AI consent
code, r = post("/api/v1/extractions", {"consent_external_ai": "false"}, files=[("listing_screenshots", ("notes.png", b"%PDF-1.4 not an image", "image/png"))])
ok = code == 200 and r.get("rejected_images")
print(("ok   " if ok else "FAIL ") + f"H invalid upload rejected with a reason          {code} {r.get('rejected_images')}")
rows.append({"case": "H invalid upload", "http": code, "rejected": r.get("rejected_images"), "fails": [] if ok else ["not rejected"]})
(HERE / "results" / "offline_checks.json").write_text(json.dumps(rows, indent=1) + "\n")
print("failures:", sum(bool(x["fails"]) for x in rows), "of", len(rows))
