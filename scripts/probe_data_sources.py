#!/usr/bin/env python3
"""Lightweight, read-only feasibility probes for SubletShield public data sources.

Saves raw (truncated) responses with access timestamps to data/manifests/probes/ so the
feasibility report is backed by reproducible evidence. Uses only the Python standard library.

Distinguishes:
  * metadata probes  (CKAN package_show: does the dataset/resource exist, licence, update date)
  * record probes    (CKAN datastore_search / datastore_search_sql: can we look up ONE address/parcel
                      without downloading the dataset)
  * download probes  (HTTP HEAD / partial stream for bulk files)

No authentication, no scraping, no CAPTCHA bypass. Usage:  python3 scripts/probe_data_sources.py
"""
from __future__ import annotations

import csv
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "manifests" / "probes"
CKAN = "https://data.boston.gov/api/3/action/"
UA = "SubletShield-feasibility-probe/0.1 (academic project; read-only)"

# Resource IDs discovered via package_search on 2026-12-10 (see probe outputs for verification).
RESOURCES = {
    "property_assessment_latest": "ee73430d-96c0-423e-ad21-c4cfb54c8961",
    "rentsmart": "dc615ff7-2ff3-416a-922b-f0f334f085d0",
    "building_property_violations": "800a2663-1d6a-46e7-9356-bedb70f5332c",
    "sam_addresses": "6d6cfc99-6f26-4974-bbb3-17b5dbad49a9",
}
PACKAGES = {
    "property_assessment_latest": "property-assessment",
    "rentsmart": "rentsmart",
    "building_property_violations": "building-and-property-violations1",
    "sam_addresses": "live-street-address-management-sam-addresses",
}

# A public, institutional address used only to test lookup mechanics (not a residential listing).
PROBE_ADDR = {"st_num": "249", "st_name": "COMMONWEALTH", "zip": "02116"}


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get(url: str, method: str = "GET", max_bytes: int | None = None, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
    started = time.perf_counter()
    rec: dict = {"url": url, "method": method, "accessed_at": now()}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            rec["status"] = resp.status
            rec["headers"] = {k: v for k, v in resp.headers.items()
                              if k.lower() in ("content-type", "content-length", "last-modified", "etag")}
            body = resp.read(max_bytes) if max_bytes else (b"" if method == "HEAD" else resp.read())
            rec["body_bytes_read"] = len(body)
            rec["_body"] = body
    except urllib.error.HTTPError as e:
        rec["status"] = e.code
        rec["error"] = f"HTTPError {e.code}: {e.reason}"
        rec["_body"] = e.read(2000)
    except Exception as e:  # network errors are findings, not crashes
        rec["status"] = None
        rec["error"] = f"{type(e).__name__}: {e}"
        rec["_body"] = b""
    rec["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
    return rec


def save(name: str, rec: dict, parsed: object | None = None) -> None:
    body = rec.pop("_body", b"")
    if parsed is not None:
        rec["response_excerpt"] = parsed
    elif body:
        rec["response_excerpt_text"] = body[:1500].decode("utf-8", "replace")
    (OUT / f"{name}.json").write_text(json.dumps(rec, indent=2, default=str) + "\n")
    print(f"[{rec.get('status')}] {name}  ({rec['elapsed_ms']} ms)")


def ckan(action: str, **params) -> str:
    return CKAN + action + "?" + urllib.parse.urlencode(params)


def probe_metadata() -> None:
    for key, pkg in PACKAGES.items():
        rec = get(ckan("package_show", id=pkg))
        parsed = None
        if rec.get("status") == 200:
            r = json.loads(rec["_body"])["result"]
            res = next((x for x in r["resources"] if x["id"] == RESOURCES[key]), None)
            parsed = {
                "package_name": r["name"], "title": r.get("title"),
                "license_title": r.get("license_title"),
                "metadata_modified": r.get("metadata_modified"),
                "update_frequency": next((e["value"] for e in r.get("extras", []) if "frequency" in e["key"].lower()), None),
                "organization": (r.get("organization") or {}).get("title"),
                "resource": None if res is None else {
                    "id": res["id"], "name": res.get("name"), "format": res.get("format"),
                    "datastore_active": res.get("datastore_active"),
                    "last_modified": res.get("last_modified"), "url": res.get("url")},
                "resource_count": len(r["resources"]),
            }
        save(f"ckan_metadata__{key}", rec, parsed)


def probe_schema_and_counts() -> None:
    for key, rid in RESOURCES.items():
        rec = get(ckan("datastore_search", resource_id=rid, limit=0))
        parsed = None
        if rec.get("status") == 200:
            r = json.loads(rec["_body"])["result"]
            parsed = {"total_records": r.get("total"),
                      "fields": [{"id": f["id"], "type": f.get("type")} for f in r["fields"]]}
        save(f"ckan_schema__{key}", rec, parsed)


def probe_record_lookups() -> None:
    a = PROBE_ADDR
    lookups = {
        # Exact-field filter lookup on the assessment table (no full download).
        "assessment_filter_lookup": ckan(
            "datastore_search", resource_id=RESOURCES["property_assessment_latest"], limit=5,
            filters=json.dumps({"ST_NUM": a["st_num"], "ST_NAME": a["st_name"].title(), "ZIP_CODE": a["zip"]})),
        # SQL lookup (case-insensitive) — tests datastore_search_sql availability.
        "assessment_sql_lookup": ckan(
            "datastore_search_sql",
            sql=(f'SELECT "PID","ST_NUM","ST_NAME","UNIT_NUM","ZIP_CODE","LU_DESC","RES_UNITS","OWN_OCC" '
                 f'FROM "{RESOURCES["property_assessment_latest"]}" '
                 f"WHERE \"ST_NUM\"='{a['st_num']}' AND upper(\"ST_NAME\") LIKE '{a['st_name']}%' "
                 f"AND \"ZIP_CODE\" LIKE '%{a['zip'][-4:]}' LIMIT 5")),
        "rentsmart_text_lookup": ckan(
            "datastore_search", resource_id=RESOURCES["rentsmart"], limit=5,
            q=f"{a['st_num']} {a['st_name'].title()}"),
        "violations_filter_lookup": ckan(
            "datastore_search", resource_id=RESOURCES["building_property_violations"], limit=5,
            filters=json.dumps({"violation_stno": a["st_num"], "violation_zip": a["zip"]})),
        "sam_address_lookup": ckan(
            "datastore_search", resource_id=RESOURCES["sam_addresses"], limit=5,
            q=f"{a['st_num']} {a['st_name'].title()}"),
    }
    for name, url in lookups.items():
        rec = get(url)
        parsed = None
        if rec.get("status") == 200:
            r = json.loads(rec["_body"])["result"]
            parsed = {"total_matches": r.get("total"), "returned": len(r.get("records", [])),
                      "sample_records": r.get("records", [])[:2],
                      "sql_or_filters": url.split("?", 1)[1][:500]}
        save(f"ckan_record__{name}", rec, parsed)


def probe_rent_benchmarks() -> None:
    zori = "https://files.zillowstatic.com/research/public_csvs/zori/Zip_zori_uc_sfrcondomfr_sm_month.csv"
    save("zillow_zori_zip__head", get(zori, method="HEAD"))
    rec = get(zori, timeout=120)
    parsed = None
    if rec.get("status") == 200:
        rows = list(csv.reader(io.StringIO(rec["_body"].decode("utf-8"))))
        hdr = rows[0]
        boston = [r for r in rows[1:] if r[hdr.index("City")] == "Boston" and r[hdr.index("State")] == "MA"]
        parsed = {"columns_first": hdr[:9], "latest_month": hdr[-1], "total_regions": len(rows) - 1,
                  "boston_zip_count": len(boston),
                  "boston_latest": {r[hdr.index("RegionName")]: (round(float(r[-1]), 2) if r[-1] else None)
                                    for r in boston}}
    save("zillow_zori_zip__boston_extract", rec, parsed)
    # HUD SAFMR API requires a bearer token; probe unauthenticated to document the 401.
    save("hud_fmr_api__unauthenticated", get("https://www.huduser.gov/hudapi/public/fmr/data/2502599999"))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    probe_metadata()
    probe_schema_and_counts()
    probe_record_lookups()
    probe_rent_benchmarks()
    return 0


if __name__ == "__main__":
    sys.exit(main())
