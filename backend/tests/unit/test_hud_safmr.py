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


# Exact header of the real FY27_safmrs.xlsx (sheet "SAFMRs", row 1; inspected 2026-12-10, sha256 532d862a…0a8a).
REAL_FY27_HEADER = (
    "ZIP\nCode", "HUD Area Code", "HUD Fair Market Rent Area Name",
    "SAFMR\n0BR", "SAFMR\n0BR - 90%\nPayment\nStandard", "SAFMR\n0BR - 110%\nPayment\nStandard",
    "SAFMR\n1BR", "SAFMR\n1BR - 90%\nPayment\nStandard", "SAFMR\n1BR - 110%\nPayment\nStandard",
    "SAFMR\n2BR", "SAFMR\n2BR - 90%\nPayment\nStandard", "SAFMR\n2BR - 110%\nPayment\nStandard",
    "SAFMR\n3BR", "SAFMR\n3BR - 90%\nPayment\nStandard", "SAFMR\n3BR - 110%\nPayment\nStandard",
    "SAFMR\n4BR", "SAFMR\n4BR - 90%\nPayment\nStandard", "SAFMR\n4BR - 110%\nPayment\nStandard",
)


def test_real_fy27_layout_picks_base_columns_not_payment_standards():
    boston = "Boston-Cambridge-Quincy, MA-NH HUD Metro FMR Area"
    rows = [list(REAL_FY27_HEADER),
            # values copied from the real workbook for 02115 (public HUD data); ZIPs are strings in the real file
            ["02115", "METRO14460MM1120", boston, 2920, 2628, 3212, 3010, 2709, 3311, 3600, 3240, 3960,
             4290, 3861, 4719, 4730, 4257, 5203],
            ["76437", "METRO10180M10180", "Abilene, TX MSA", 910, 819, 1001, 920, 828, 1012, 1150, 1035, 1265,
             1490, 1341, 1639, 1790, 1611, 1969]]
    recs, stats = parse_rows(rows)
    assert [r["zip"] for r in recs] == ["02115"]  # non-Boston row dropped
    e = recs[0]["entries"][0]
    assert e["rent_by_bedrooms"] == {0: 2920.0, 1: 3010.0, 2: 3600.0, 3: 4290.0, 4: 4730.0}
    assert e["area"] == boston and e["area_code"] == "METRO14460MM1120"
    assert stats["header_row"] == 0 and stats["columns_used"]["2br"] == "SAFMR 2BR"
    assert "02115" not in stats["configured_zips_not_in_source"]
