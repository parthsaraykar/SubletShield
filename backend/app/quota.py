"""Free-tier inference budget enforcement.

Layers (all must pass before any model call):
  1. Emergency switch: SUBLETSHIELD_AI_ENABLED=false -> every AI step is NOT_CONFIGURED (deterministic checks run).
  2. Daily global allowance (estimated Workers AI neurons) reserved atomically in Postgres
     (public.reserve_quota, row-locked upsert) — or in-process memory when strict mode is off (development).
     The day boundary is UTC, matching Cloudflare's documented reset ("All limits reset daily at 00:00 UTC").
  3. Per-analysis budget (neurons) tracked in memory for the duration of one analysis.
  4. Concurrency limit on simultaneous model calls.
Strict mode (default): if the quota database is unavailable, model calls are refused (QuotaExhausted), never
allowed "optimistically". Settlement: actual usage replaces the reservation when known; when usage after a failed
request is unknown the full reservation is kept (no refund).
Neuron figures are ESTIMATES computed from token counts and the published per-model rates; they are labelled as
such wherever reported.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

from app.providers.base import QuotaExhausted, SourceNotConfigured

log = logging.getLogger("subletshield.quota")

# Neurons per million tokens, from https://developers.cloudflare.com/workers-ai/platform/pricing/ (2026-12-10).
NEURONS_PER_M = {
    "@cf/openai/gpt-oss-20b": (18182, 27273),
    "@cf/meta/llama-3.2-11b-vision-instruct": (4410, 61493),
    "@cf/baai/bge-small-en-v1.5": (1841, 0),
}
GLOBAL_KEY = "global:workers_ai_neurons"


def estimate_neurons(model_id: str, input_tokens: int, output_tokens: int) -> float:
    rin, rout = NEURONS_PER_M.get(model_id, (30000, 70000))  # unknown model: pessimistic
    return round(input_tokens * rin / 1e6 + output_tokens * rout / 1e6, 3)


def utc_day() -> str:
    return datetime.now(UTC).date().isoformat()


class QuotaBackend(Protocol):
    async def reserve(self, key: str, amount: float, limit: float) -> str | None: ...

    async def settle(self, reservation_id: str, actual: float) -> None: ...

    async def record_overage(self, key: str, amount: float) -> None: ...


class InMemoryQuota:
    """Development only (single process). Not used in strict mode."""

    def __init__(self):
        self._used: dict[tuple[str, str], float] = {}
        self._res: dict[str, tuple[tuple[str, str], float]] = {}
        self._lock = asyncio.Lock()
        self._n = 0

    async def reserve(self, key: str, amount: float, limit: float) -> str | None:
        async with self._lock:
            k = (utc_day(), key)
            if self._used.get(k, 0) + amount > limit:
                return None
            self._used[k] = self._used.get(k, 0) + amount
            self._n += 1
            rid = f"mem-{self._n}"
            self._res[rid] = (k, amount)
            return rid

    async def settle(self, reservation_id: str, actual: float) -> None:
        async with self._lock:
            k, reserved = self._res.pop(reservation_id)
            self._used[k] -= max(0.0, reserved - min(actual, reserved))

    async def record_overage(self, key: str, amount: float) -> None:
        async with self._lock:
            k = (utc_day(), key)
            self._used[k] = self._used.get(k, 0) + max(0.0, amount)

    def used(self, key: str) -> float:
        return self._used.get((utc_day(), key), 0.0)


class PostgresQuota:
    """Uses public.reserve_quota / settle_quota (service role, SECURITY INVOKER functions)."""

    def __init__(self, database_url: str):
        self.url = database_url

    async def _call(self, sql: str, args: tuple):
        import psycopg

        async with await psycopg.AsyncConnection.connect(self.url, autocommit=True, connect_timeout=3) as conn:
            cur = await conn.execute(sql, args)
            return await cur.fetchone()

    async def reserve(self, key: str, amount: float, limit: float) -> str | None:
        row = await self._call("select public.reserve_quota(%s, %s, %s)", (key, amount, limit))
        return None if row is None or row[0] is None else str(row[0])

    async def settle(self, reservation_id: str, actual: float) -> None:
        await self._call("select public.settle_quota(%s, %s)", (int(reservation_id), actual))

    async def record_overage(self, key: str, amount: float) -> None:
        await self._call("select public.record_quota_overage(%s, %s)", (key, amount))


@dataclass
class Reservation:
    id: str
    amount: float


@dataclass
class AnalysisBudget:
    limit: float
    spent: float = 0.0
    calls: list[dict] = field(default_factory=list)  # per-call usage records (estimates labelled)


class InferenceBudget:
    def __init__(self, *, enabled: bool, backend: QuotaBackend | None, strict: bool, daily_limit: float,
                 per_analysis_limit: float, max_concurrency: int):
        self.enabled = enabled
        self.backend = backend
        self.strict = strict
        self.daily_limit = daily_limit
        self.per_analysis_limit = per_analysis_limit
        self._sem = asyncio.Semaphore(max_concurrency)

    def new_analysis(self) -> AnalysisBudget:
        return AnalysisBudget(limit=self.per_analysis_limit)

    async def run(self, budget: AnalysisBudget, model_id: str, estimate: float, call):
        """Reserve `estimate` neurons, run `call()` (returning (result, actual_neurons_or_None, usage_dict)),
        settle. Raises SourceNotConfigured / QuotaExhausted without calling the model when not allowed."""
        if not self.enabled:
            raise SourceNotConfigured()
        if budget.spent + estimate > budget.limit:
            raise QuotaExhausted()
        if self.backend is None:
            if self.strict:
                raise QuotaExhausted()  # strict: no enforcement backend -> no model calls
            raise SourceNotConfigured()
        try:
            rid = await self.backend.reserve(GLOBAL_KEY, estimate, self.daily_limit)
        except Exception as e:  # noqa: BLE001 — quota store unavailable
            log.warning("quota backend unavailable: %s", type(e).__name__)
            raise QuotaExhausted() from e
        if rid is None:
            raise QuotaExhausted()
        actual: float | None = None
        try:
            async with self._sem:
                result, actual, usage = await call()
            budget.calls.append({"model": model_id, "reserved_neurons_estimate": estimate, **usage})
            return result
        finally:
            # Unknown usage -> keep the full reservation. Reported usage above the reservation -> record overage.
            used = estimate if actual is None else actual
            budget.spent += used
            try:
                await self.backend.settle(rid, min(used, estimate))
                if used > estimate:
                    await self.backend.record_overage(GLOBAL_KEY, used - estimate)
            except Exception as e:  # noqa: BLE001
                log.warning("quota settle failed: %s", type(e).__name__)
