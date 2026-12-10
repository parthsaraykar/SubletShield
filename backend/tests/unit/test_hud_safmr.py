"""SW: HUD SAFMR loader and snapshot provider. The workbooks here are SYNTHETIC (built in the test) because the real
file could not be downloaded automatically (AWS WAF challenge). Real column names are UNVERIFIED; the loader is
pattern-based and fails loudly on unexpected layouts."""
import json

import pytest

from app.providers.base import SourceNotConfigured
from app.providers.rent_snapshot import SafmrSnapshotRentSource
from app.schemas.enums import RentalType
from ingest_hud_safmr import LayoutError, main, parse_rows

HEADER = ["ZIP Code", "HUD Metro Fair Market Rent Area Name", "SAFMR 0BR", "SAFMR 0BR - 90% Payment Standard",
          "SAFMR 1BR", "SAFMR 2BR", "SAFMR 3BR", "SAFMR 4BR", "SAFMR 2BR - 110% Payment Standard"]


def rows():
    return [["Title row"], HEADER,
            [2115, "Boston-Cambridge-Quincy", 2500, 2250, 2800, 3300, 4000, 4500, 3630],
            ["02130", "Boston-Cambridge-Quincy", 2100, 1890, 2300, 2700, 3300, 3700, 2970],
            ["02467", "Area A", 2000, 1, 2100, 2500, 3000, 3400, 1],
            ["02467", "Area B", 2200, 1, 2300, 2700, 3200, 3600, 1],
            ["90210", "Elsewhere", 3000, 1, 3000, 3000, 3000, 3000, 1],
            ["0211X", "bad", 1, 1, 1, 1, 1, 1, 1]]


def test_parse_excludes_payment_standards_and_non_boston():
    recs, stats = parse_rows(rows())
    z = {r["zip"]: r for r in recs}
    assert set(z) == {"02115", "02130", "02467"}
    assert z["02115"]["entries"][0]["rent_by_bedrooms"][2] == 3300  # base SAFMR, not the 110% standard
    assert z["02467"]["conflicting"] is True and stats["invalid"] == 1


def test_unexpected_layout_fails_loudly():
    with pytest.raises(LayoutError):
        parse_rows([["ZIP", "Rent"], ["02115", 1000]])


async def test_snapshot_provider_semantics(tmp_path):
    recs, stats = parse_rows(rows())
    snap = {"fiscal_year": 2027, "effective_date": "2026-10-01", "source_url": "https://www.huduser.gov/x.xlsx",
            "ingested_at": "2026-12-10T00:00:00+00:00", "records": json.loads(json.dumps(recs)), "stats": stats}
    p = tmp_path / "hud_safmr_boston_fy2027.json"
    p.write_text(json.dumps(snap))
    src = SafmrSnapshotRentSource(p)
    b, c = await src.benchmark("02115", RentalType.ENTIRE_UNIT, 2)
    assert b.monthly_rent_usd == 3300 and b.source_kind == "HUD_SAFMR" and b.includes_utilities and c.url
    for args in [("02115", RentalType.PRIVATE_ROOM, 3), ("02115", RentalType.SHORT_TERM_SUBLET, 2),
                 ("02115", RentalType.ENTIRE_UNIT, None), ("02115", RentalType.ENTIRE_UNIT, 6),
                 ("02467", RentalType.ENTIRE_UNIT, 2), ("02199", RentalType.ENTIRE_UNIT, 2)]:
        assert (await src.benchmark(*args)) == (None, None), args


async def test_missing_snapshot_is_not_configured(tmp_path):
    with pytest.raises(SourceNotConfigured):
        await SafmrSnapshotRentSource(tmp_path / "none.json").benchmark("02115", RentalType.ENTIRE_UNIT, 2)


def test_cli_writes_snapshot_with_checksum(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    for r in rows():
        wb.active.append(r)
    x = tmp_path / "synthetic.xlsx"
    wb.save(x)
    out = tmp_path / "snap.json"
    assert main(["--xlsx", str(x), "--fiscal-year", "2027", "--effective-date", "2026-10-01",
                 "--source-url", "https://www.huduser.gov/x.xlsx", "--out", str(out)]) == 0
    d = json.loads(out.read_text())
    assert len(d["sha256"]) == 64 and d["stats"]["zips"] == 3 and d["effective_date"] == "2026-10-01"
