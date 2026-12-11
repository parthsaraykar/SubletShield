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
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

from app.providers.base import ProviderRefused, QuotaExhausted, SourceNotConfigured

log = logging.getLogger("subletshield.quota")

# Neurons per million tokens, from https://developers.cloudflare.com/workers-ai/platform/pricing/ (2026-12-10).
NEURONS_PER_M = {
    "@cf/openai/gpt-oss-20b": (18182, 27273),
    "@cf/meta/llama-3.2-11b-vision-instruct": (4410, 61493),
    "@cf/google/gemma-4-26b-a4b-it": (9091, 27273),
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

    async def record_overage(self, reservation_id: str, amount: float) -> None: ...


class InMemoryQuota:
    """Development only (single process). Not used in strict mode."""

    def __init__(self):
        self._used: dict[tuple[str, str], float] = {}
        self._res: dict[str, tuple[tuple[str, str], float]] = {}
        self._log: dict[str, tuple[str, float, float]] = {}  # rid -> (key, amount, unix time) for the rolling guard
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
            self._log[rid] = (key, amount, time.time())
            return rid

    async def settle(self, reservation_id: str, actual: float) -> None:
        async with self._lock:
            k, reserved = self._res[reservation_id]
            self._used[k] -= max(0.0, reserved - min(actual, reserved))
            key, _, t = self._log[reservation_id]
            self._log[reservation_id] = (key, min(actual, reserved), t)

    async def record_overage(self, reservation_id: str, amount: float) -> None:
        async with self._lock:  # charged to the reservation's own UTC day (settlement may be after midnight)
            k, _ = self._res[reservation_id]
            self._used[k] = self._used.get(k, 0) + max(0.0, amount)

    def used(self, key: str) -> float:
        return self._used.get((utc_day(), key), 0.0)

    async def rolling_usage(self, key: str) -> float:
        cutoff = time.time() - 86_400
        async with self._lock:
            return sum(a for (k, a, t) in self._log.values() if k == key and t > cutoff)


class PostgresQuota:
    """Uses public.reserve_quota / settle_quota / record_quota_overage_for_reservation (service role)."""

    def __init__(self, database_url: str):
        self.url = database_url

    async def _call(self, sql: str, args: tuple):
        import psycopg

        async with await psycopg.AsyncConnection.connect(self.url, autocommit=True, connect_timeout=3) as conn:
            cur = await conn.execute(sql, args)
            return await cur.fetchone()

    async def reserve(self, key: str, amount: float, limit: float) -> str | None:
        row = await self._call("select public.reserve_quota(%s, %s::numeric, %s::numeric)", (key, amount, limit))
        return None if row is None or row[0] is None else str(row[0])

    async def settle(self, reservation_id: str, actual: float) -> None:
        await self._call("select public.settle_quota(%s::bigint, %s::numeric)", (int(reservation_id), actual))

    async def record_overage(self, reservation_id: str, amount: float) -> None:
        await self._call(
            "select public.record_quota_overage_for_reservation(%s::bigint, %s::numeric)", (int(reservation_id), amount)
        )

    async def rolling_usage(self, key: str) -> float:
        row = await self._call("select public.quota_rolling_24h(%s)", (key,))
        return float(row[0]) if row and row[0] is not None else 0.0


@dataclass
class AnalysisBudget:
    """Per-analysis allowance with ATOMIC reservations (Phase 2.1 audit: two concurrent 60-unit calls under a
    100-unit limit were both accepted). All amounts are estimated Workers AI neurons."""

    limit: float
    in_flight: float = 0.0  # reserved, call not yet settled
    consumed: float = 0.0  # settled total = reported + unknown
    reported: float = 0.0  # settled from provider-reported usage
    unknown: float = 0.0  # settled at the full reservation because usage was not reported / call failed
    calls: list[dict] = field(default_factory=list)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    @property
    def spent(self) -> float:  # backwards-compatible alias
        return self.consumed

    async def try_reserve(self, amount: float) -> bool:
        async with self._lock:
            if self.consumed + self.in_flight + amount > self.limit:
                return False
            self.in_flight += amount
            return True

    async def release(self, amount: float) -> None:
        async with self._lock:
            self.in_flight -= amount

    async def settle(self, reserved: float, actual: float | None) -> None:
        async with self._lock:
            self.in_flight -= reserved
            if actual is None:
                self.unknown += reserved
                self.consumed += reserved
            else:
                self.reported += actual
                self.consumed += actual


class InferenceBudget:
    def __init__(
        self,
        *,
        enabled: bool,
        backend: QuotaBackend | None,
        strict: bool,
        daily_limit: float,
        per_analysis_limit: float,
        max_concurrency: int,
        rolling_limit: float | None = None,
    ):
        self.enabled = enabled
        self.backend = backend
        self.strict = strict
        self.daily_limit = daily_limit
        self.per_analysis_limit = per_analysis_limit
        # Conservative rolling 24 h guard below the provider's allocation (provider enforcement observed not to follow
        # the documented 00:00 UTC reset; docs/QUOTA_INVESTIGATION.md). The UTC-day cap stays authoritative.
        self.rolling_limit = rolling_limit
        self._sem = asyncio.Semaphore(max_concurrency)

    def new_analysis(self) -> AnalysisBudget:
        return AnalysisBudget(limit=self.per_analysis_limit)

    async def run(self, budget: AnalysisBudget, model_id: str, estimate: float, call):
        """Reserve `estimate` (per-analysis, then global), run `call()` -> (result, reported_actual|None, usage),
        settle. Each call is ONE billable attempt (inference HTTP retries are disabled), so every attempt is
        covered by its own reservation. Settlement also runs on failure and cancellation; unknown usage is never
        refunded; reported usage above the reservation is recorded as overage on the reservation's UTC day."""
        if not self.enabled:
            raise SourceNotConfigured()
        if self.backend is None:
            if self.strict:
                raise QuotaExhausted()  # strict: no enforcement backend -> no model calls
            raise SourceNotConfigured()
        if self.rolling_limit and hasattr(self.backend, "rolling_usage"):
            try:
                rolling = await self.backend.rolling_usage(GLOBAL_KEY)
            except Exception as e:  # noqa: BLE001 — cannot check: fail closed in strict mode
                if self.strict:
                    raise QuotaExhausted() from e
                rolling = 0.0
            if rolling + estimate > self.rolling_limit:
                raise QuotaExhausted()
        if not await budget.try_reserve(estimate):
            raise QuotaExhausted()
        reserve_task = asyncio.ensure_future(self.backend.reserve(GLOBAL_KEY, estimate, self.daily_limit))
        try:
            rid = await asyncio.shield(reserve_task)
        except asyncio.CancelledError:
            # Cancelled mid-reservation: release the per-analysis hold; if the global reservation completes later,
            # settle it at zero (no request was sent). (Phase 2.1 review L3)
            await asyncio.shield(budget.release(estimate))
            reserve_task.add_done_callback(self._settle_orphan)
            raise
        except Exception as e:  # noqa: BLE001 — quota store unavailable
            await budget.release(estimate)
            log.warning("quota backend unavailable: %s", type(e).__name__)
            raise QuotaExhausted() from e
        if rid is None:
            await budget.release(estimate)
            raise QuotaExhausted()
        actual: float | None = None
        started = False
        try:
            async with self._sem:
                started = True  # from here on a billable request may have been sent
                try:
                    result, actual, usage = await call()
                except ProviderRefused:
                    actual = 0.0  # the provider refused before running anything (HTTP 429): nothing to charge
                    raise
            budget.calls.append(
                {
                    "model": model_id,
                    "reserved_neurons_estimate": estimate,
                    "settled": "reported" if actual is not None else "unknown_kept_full",
                    **usage,
                }
            )
            return result
        finally:
            if not started:
                actual = 0.0  # cancelled while waiting for a slot: nothing was sent, nothing to charge
            await asyncio.shield(self._settle(budget, rid, estimate, actual))

    def _settle_orphan(self, task: asyncio.Future) -> None:
        if task.cancelled() or task.exception() is not None or task.result() is None:
            return
        rid = task.result()
        asyncio.ensure_future(self.backend.settle(rid, 0.0))

    async def _settle(self, budget: AnalysisBudget, rid: str, estimate: float, actual: float | None) -> None:
        await budget.settle(estimate, actual)
        try:
            used = estimate if actual is None else actual
            await self.backend.settle(rid, min(used, estimate))
            if used > estimate:
                await self.backend.record_overage(rid, used - estimate)
        except Exception as e:  # noqa: BLE001
            log.warning("quota settle failed: %s", type(e).__name__)
