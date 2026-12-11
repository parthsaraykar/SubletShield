"""Record real Analyze Boston responses for replay tests (run manually; network required).

Owner names are redacted before saving (2026-12-11, academic sanitization): individuals become "REDACTED INDIVIDUAL";
private entities become "REDACTED ENTITY (<type>)" (the type marker keeps entity-vs-person behaviour testable; family
trusts and LLCs often embed a person's name); only public bodies (City of Boston, the Commonwealth, authorities) are
kept. Usage: cd backend && uv run python record_boston_fixtures.py            (re-record from the live API)
             cd backend && uv run python record_boston_fixtures.py --resanitize  (re-apply redaction to saved files)
"""
import asyncio
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.providers.boston import BostonPropertySource
from app.providers.http import AllowListedClient
from app.tools.address import normalize_address
from app.tools.engines.landlord import _ENTITY_MARKERS

OUT = Path(__file__).resolve().parents[1] / "data" / "fixtures" / "recorded" / "boston_ckan"
ADDRESSES = [
    "249 Commonwealth Ave, Boston, MA 02116",          # apartment building (entity owner)
    "100 Beacon St Unit 1A, Boston, MA 02116",         # condo unit
    "100 Beacon St, Boston, MA 02116",                 # condo building, no unit
    "99999 Commonwealth Ave, Boston, MA 02116",        # does not exist
    "10 School St, Boston, MA",                        # no ZIP: exists in two Boston ZIPs
    "1 City Hall Sq, Boston, MA 02201",                # public building
]


def request_key(request: httpx.Request) -> str:
    items = sorted((k, v) for k, v in request.url.params.multi_items())
    return hashlib.sha256(json.dumps(items).encode()).hexdigest()[:16]


_PUBLIC_BODY = re.compile(r"\b(?:CITY OF|COMMONWEALTH OF|AUTHORITY|UNITED STATES|BOSTON PUBLIC|FEDERAL)\b")
_TYPE = [("TRUST", r"\bTRUST|\bTRUSTEES?\b|\bTR\b"), ("LLC", r"\bL\.?L\.?C\b|\bLLP\b|\bLP\b"),
         ("CONDOMINIUM", r"\bCONDO"), ("CORPORATION", r"\bINC\b|\bCORP|\bCO\b|\bCOMPANY\b"),
         ("ORGANIZATION", r".")]


def redact_owner(owner: str | None) -> str | None:
    if not owner or owner.startswith("REDACTED"):
        return owner
    up = owner.upper()
    if _PUBLIC_BODY.search(up):
        return owner  # public body: not personal data
    if not _ENTITY_MARKERS.search(up):
        return "REDACTED INDIVIDUAL"
    kind = next(k for k, rx in _TYPE if re.search(rx, up))
    return f"REDACTED ENTITY ({kind})"


def redact(payload: dict) -> dict:
    for rec in payload.get("result", {}).get("records", []):
        if "OWNER" in rec:
            rec["OWNER"] = redact_owner(rec.get("OWNER"))
    return payload


def resanitize() -> int:
    n = 0
    for f in sorted(OUT.glob("*.json")):
        if f.name.startswith("_"):
            continue
        entry = json.loads(f.read_text())
        before = json.dumps(entry)
        entry["json"] = redact(entry["json"]) if isinstance(entry.get("json"), dict) else entry.get("json")
        entry["sanitized"] = "owner names redacted 2026-12-11 (see _README.md)"
        if json.dumps(entry) != before:
            f.write_text(json.dumps(entry, indent=1) + "\n")
            n += 1
    return n


class Recorder(httpx.AsyncBaseTransport):
    def __init__(self):
        self.inner = httpx.AsyncHTTPTransport()
        self.saved = 0

    async def handle_async_request(self, request):
        resp = await self.inner.handle_async_request(request)
        body = await resp.aread()
        payload = redact(json.loads(body))
        entry = {"recorded_at": datetime.now(UTC).isoformat(timespec="seconds"), "url": str(request.url).split("?")[0],
                 "params": dict(request.url.params), "status": resp.status_code, "json": payload}
        (OUT / f"{request_key(request)}.json").write_text(json.dumps(entry, indent=1) + "\n")
        self.saved += 1
        return httpx.Response(resp.status_code, json=payload)


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rec = Recorder()
    src = BostonPropertySource(AllowListedClient(transport=rec))
    summary = []
    for a in ADDRESSES:
        addr = normalize_address(a)
        r = await src.lookup(addr)
        summary.append({"address": a, "normalized": addr.normalized, "geography": addr.geography,
                        "status": r.status.value, "match_level": r.match_level, "candidates": r.candidate_count,
                        "parcel": r.record.parcel_id if r.record else None,
                        "land_use": r.record.land_use if r.record else None,
                        "housing_issues": len(r.housing_issues)})
    (OUT / "_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    print("saved responses:", rec.saved)


if __name__ == "__main__":
    import sys

    if "--resanitize" in sys.argv:
        print("files changed:", resanitize())
    else:
        asyncio.run(main())
