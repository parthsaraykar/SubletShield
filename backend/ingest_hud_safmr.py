"""HUD Small Area Fair Market Rent (SAFMR) snapshot loader.

Automated download from huduser.gov is currently answered with an AWS WAF challenge (HTTP 202,
`x-amzn-waf-action: challenge`, observed 2026-12-10) which SubletShield does not bypass. Procedure:
  1. Download the SAFMR workbook in a browser from
     https://www.huduser.gov/portal/datasets/fmr/smallarea/index.html (e.g. FY27_safmrs.xlsx).
  2. cd backend && uv run python ingest_hud_safmr.py --xlsx ~/Downloads/FY27_safmrs.xlsx \
        --fiscal-year 2027 --effective-date 2026-10-01 \
        --source-url https://www.huduser.gov/portal/datasets/fmr/fmr2027/FY27_safmrs.xlsx
     (take the effective date from the HUD page; it is recorded, not assumed)
  3. Optionally load into Postgres: add --database-url postgresql://...

The loader does not guess the workbook layout: it locates a header row containing a ZIP column and exactly one
base SAFMR column for each of 0–4 bedrooms (payment-standard columns such as 90%/110% are excluded) and fails
loudly otherwise. Only Boston and shared-Boston ZIPs are kept. ZIPs that appear in several HUD areas with
different values are kept with all values and marked conflicting; the provider then refuses to pick one.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from app.tools.address import BOSTON_ZIPS, SHARED_ZIPS

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "data" / "snapshots"
_BR = re.compile(r"(\d)\s*-?\s*(?:BR|BED)", re.IGNORECASE)
_EXCLUDE = re.compile(r"payment|standard|%|90|110|percent", re.IGNORECASE)


class LayoutError(ValueError):
    pass


def find_columns(header: list) -> tuple[int, dict[int, int], int | None, int | None]:
    cells = [str(h or "").replace("\n", " ").strip() for h in header]
    zip_cols = [i for i, c in enumerate(cells) if re.search(r"\bzip\b", c, re.IGNORECASE)]
    if len(zip_cols) != 1:
        raise LayoutError(f"expected one ZIP column, found {len(zip_cols)}: {cells}")
    br: dict[int, list[int]] = {}
    for i, c in enumerate(cells):
        m = _BR.search(c)
        if m and "safmr" in c.lower() and not _EXCLUDE.search(c.replace(m.group(0), "")):
            br.setdefault(int(m.group(1)), []).append(i)
    if sorted(br) != [0, 1, 2, 3, 4] or any(len(v) != 1 for v in br.values()):
        raise LayoutError(f"could not identify exactly one base SAFMR column per bedroom count 0-4: {cells}")
    area = next((i for i, c in enumerate(cells) if re.search(r"area name|metro.*name", c, re.IGNORECASE)), None)
    code = next((i for i, c in enumerate(cells) if re.search(r"area code", c, re.IGNORECASE)), None)
    return zip_cols[0], {k: v[0] for k, v in br.items()}, area, code


def parse_rows(rows: list[list]) -> tuple[list[dict], dict]:
    header_idx = next((i for i, r in enumerate(rows[:30])
                       if any(re.search(r"\bzip\b", str(c or ""), re.IGNORECASE) for c in r)), None)
    if header_idx is None:
        raise LayoutError("no header row with a ZIP column in the first 30 rows")
    zc, brc, ac, cc = find_columns(rows[header_idx])
    header = [str(h or "").replace("\n", " ").strip() for h in rows[header_idx]]
    out: dict[str, list[dict]] = {}
    stats = {"rows_read": 0, "rows_kept": 0, "invalid": 0}
    for r in rows[header_idx + 1:]:
        if not r or r[zc] in (None, ""):
            continue
        stats["rows_read"] += 1
        z = str(int(r[zc])).zfill(5) if isinstance(r[zc], (int, float)) else str(r[zc]).strip().zfill(5)
        if not re.fullmatch(r"\d{5}", z):
            stats["invalid"] += 1
            continue
        if z not in BOSTON_ZIPS | SHARED_ZIPS:
            continue
        vals = {}
        for b, c in brc.items():
            try:
                v = float(r[c])
            except (TypeError, ValueError):
                v = None
            vals[b] = v if v and v > 0 else None
        out.setdefault(z, []).append({"area": str(r[ac]).strip() if ac is not None and r[ac] else None,
                                      "area_code": str(r[cc]).strip() if cc is not None and r[cc] else None,
                                      "rent_by_bedrooms": vals})
        stats["rows_kept"] += 1
    records = []
    for z, entries in sorted(out.items()):
        distinct = {json.dumps(e["rent_by_bedrooms"], sort_keys=True) for e in entries}
        records.append({"zip": z, "entries": entries, "conflicting": len(distinct) > 1})
    stats["zips"] = len(records)
    stats["conflicting_zips"] = sum(r["conflicting"] for r in records)
    stats["header_row"] = header_idx
    stats["columns_used"] = {"zip": header[zc], **{f"{b}br": header[c] for b, c in sorted(brc.items())},
                             "area": header[ac] if ac is not None else None,
                             "area_code": header[cc] if cc is not None else None}
    stats["configured_zips_not_in_source"] = sorted((BOSTON_ZIPS | SHARED_ZIPS) - set(out))
    return records, stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--xlsx", required=True, type=Path)
    ap.add_argument("--fiscal-year", required=True, type=int)
    ap.add_argument("--effective-date", required=True, type=date.fromisoformat)
    ap.add_argument("--source-url", required=True)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--database-url", default=None)
    ap.add_argument("--load-db", action="store_true", help="load into SUBLETSHIELD_ADMIN_DATABASE_URL (never printed)")
    a = ap.parse_args(argv)
    from openpyxl import load_workbook  # dev-only dependency

    raw = a.xlsx.read_bytes()
    wb = load_workbook(a.xlsx, read_only=True, data_only=True)
    records, stats = None, None
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        try:
            records, stats = parse_rows(rows)
            stats["sheet"] = ws.title
            break
        except LayoutError as e:
            print(f"sheet {ws.title}: {e}", file=sys.stderr)
    if records is None:
        print("no sheet matched the expected SAFMR layout; nothing written", file=sys.stderr)
        return 2
    snapshot = {
        "source": "HUD Small Area Fair Market Rents", "fiscal_year": a.fiscal_year,
        "effective_date": a.effective_date.isoformat(), "source_url": a.source_url,
        "file_name": a.xlsx.name, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw),
        "ingested_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "semantics": "SAFMRs are HUD program rent standards for gross rent (rent + utilities) by ZIP and bedroom "
                     "count; not current asking rents.",
        "stats": stats, "records": records,
    }
    out = a.out or DEFAULT_OUT / f"hud_safmr_boston_fy{a.fiscal_year}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snapshot, indent=1) + "\n")
    print(f"wrote {out}: {stats}")
    url = a.database_url
    if a.load_db and not url:
        from app.config import get_settings

        secret = get_settings().admin_database_url
        if secret is None:
            print("--load-db needs SUBLETSHIELD_ADMIN_DATABASE_URL", file=sys.stderr)
            return 3
        url = secret.get_secret_value()
    if url:
        load_database(snapshot, url)
    return 0


def load_database(snapshot: dict, database_url: str) -> None:
    import psycopg

    with psycopg.connect(database_url) as conn:
        n = 0
        for rec in snapshot["records"]:
            if rec["conflicting"]:
                continue
            for b, v in rec["entries"][0]["rent_by_bedrooms"].items():
                if v is None:
                    continue
                conn.execute(
                    "insert into public.rent_benchmarks (source, geography_type, geography, rental_type, bedrooms, "
                    "statistic, monthly_rent_usd, period, relevance, source_url, retrieved_at) values "
                    "(%s,'ZIP',%s,'ENTIRE_UNIT',%s,%s,%s,%s,'DIRECT',%s,%s) on conflict on constraint "
                    "rent_benchmarks_unique do update set monthly_rent_usd = excluded.monthly_rent_usd, "
                    "source_url = excluded.source_url, retrieved_at = excluded.retrieved_at",
                    (f"HUD SAFMR FY{snapshot['fiscal_year']}", rec["zip"], int(b), "Small Area FMR (gross rent)",
                     v, f"FY{snapshot['fiscal_year']}", snapshot["source_url"], snapshot["ingested_at"]))
                n += 1
        print(f"loaded {n} rent_benchmarks rows")


if __name__ == "__main__":
    sys.exit(main())
