"""Rent benchmarks from a committed/ingested HUD SAFMR snapshot (data/snapshots/hud_safmr_boston_fy*.json).

Semantics enforced here (Phase 2.2):
  * Only ENTIRE_UNIT with a known bedroom count 0-4 can be compared. Private rooms, shared rooms and short-term
    sublets get no benchmark (never an apartment SAFMR divided by bedrooms).
  * ZIPs listed in several HUD areas with different values are ambiguous -> no benchmark.
  * The engine (not this provider) decides relevance from source kind, metadata and age.
If no snapshot exists the source raises SourceNotConfigured (rent check UNKNOWN).
"""
from __future__ import annotations

import json
from pathlib import Path

from app.providers.base import SourceNotConfigured
from app.schemas.checks import RentBenchmark
from app.schemas.enums import EvidenceRelevance, RentalType
from app.schemas.evidence import Citation

SNAPSHOT_DIR = Path(__file__).resolve().parents[3] / "data" / "snapshots"


class SafmrSnapshotRentSource:
    name = "hud:safmr-snapshot"

    def __init__(self, path: Path | None = None):
        self.path = path or self._latest()
        self._data: dict | None = None

    @staticmethod
    def _latest() -> Path | None:
        files = sorted(SNAPSHOT_DIR.glob("hud_safmr_boston_fy*.json"))
        return files[-1] if files else None

    def _load(self) -> dict:
        if self.path is None or not self.path.exists():
            raise SourceNotConfigured()
        if self._data is None:
            self._data = json.loads(self.path.read_text())
        return self._data

    async def benchmark(self, zip_code: str, rental_type: RentalType, bedrooms: int | None
                        ) -> tuple[RentBenchmark | None, Citation | None]:
        if rental_type != RentalType.ENTIRE_UNIT or bedrooms is None or not 0 <= bedrooms <= 4:
            return None, None  # never compare rooms/sublets with apartment SAFMRs (no snapshot needed to know)
        snap = self._load()
        rec = next((r for r in snap["records"] if r["zip"] == zip_code), None)
        if rec is None or rec["conflicting"]:
            return None, None
        value = rec["entries"][0]["rent_by_bedrooms"].get(str(bedrooms))
        if not value:
            return None, None
        fy = snap["fiscal_year"]
        cit = Citation(id=f"hud_safmr_fy{fy}", title=f"Small Area Fair Market Rents FY{fy}",
                       publisher="U.S. Department of Housing and Urban Development", url=snap["source_url"],
                       accessed=snap["ingested_at"][:10])
        return RentBenchmark(
            source=f"HUD Small Area Fair Market Rent FY{fy}", source_kind="HUD_SAFMR", zip_code=zip_code,
            effective_date=snap["effective_date"], includes_utilities=True, geography=f"ZIP {zip_code}",
            rental_type=RentalType.ENTIRE_UNIT, bedrooms=bedrooms, monthly_rent_usd=float(value),
            benchmark_date=f"FY{fy} (effective {snap['effective_date']})",
            statistic="Small Area Fair Market Rent (gross rent incl. utilities)",
            relevance=EvidenceRelevance.DIRECT, citation_id=cit.id), cit
