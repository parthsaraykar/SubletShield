"""Shared outbound HTTP client: host allow-list, timeouts, bounded retries, response-size cap.

Only hosts listed in ALLOWED_HOSTS can be contacted. User-supplied URLs are never fetched through this client.
"""
from __future__ import annotations

import asyncio
import logging
from urllib.parse import urlsplit

import httpx

from app.providers.base import SourceFailed, SourceUnavailable

log = logging.getLogger("subletshield.http")

ALLOWED_HOSTS = frozenset({"data.boston.gov", "api.cloudflare.com", "www.huduser.gov", "challenges.cloudflare.com"})
USER_AGENT = "SubletShield/0.2 (student rental-safety research project)"
MAX_RESPONSE_BYTES = 5_000_000


class AllowListedClient:
    def __init__(self, timeout_s: float = 10.0, retries: int = 1, max_concurrency: int = 4,
                 transport: httpx.AsyncBaseTransport | None = None, retry_on_429: bool = True):
        self._retry_429 = retry_on_429
        self._client = httpx.AsyncClient(timeout=timeout_s, headers={"User-Agent": USER_AGENT},
                                         follow_redirects=False, transport=transport)
        self._retries = retries
        self._sem = asyncio.Semaphore(max_concurrency)

    async def aclose(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _check(url: str) -> None:
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.hostname not in ALLOWED_HOSTS:
            raise SourceFailed(f"host not allow-listed: {parts.hostname}")

    async def request(self, method: str, url: str, **kw) -> httpx.Response:
        self._check(url)
        last: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                async with self._sem:
                    resp = await self._client.request(method, url, **kw)
                if (resp.status_code == 429 and self._retry_429) or resp.status_code >= 500:
                    last = SourceUnavailable(f"upstream status {resp.status_code}")
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                if len(resp.content) > MAX_RESPONSE_BYTES:
                    raise SourceFailed("upstream response too large")
                return resp
            except (httpx.TimeoutException, httpx.TransportError) as e:
                last = SourceUnavailable(type(e).__name__)
                log.warning("upstream transport error host=%s type=%s", urlsplit(url).hostname, type(e).__name__)
                await asyncio.sleep(0.5 * (attempt + 1))
        raise last or SourceUnavailable("upstream unavailable")

    async def get_json(self, url: str, params: dict | None = None) -> dict:
        resp = await self.request("GET", url, params=params)
        if resp.status_code != 200:
            raise SourceFailed(f"upstream status {resp.status_code}")
        try:
            return resp.json()
        except ValueError as e:
            raise SourceFailed("malformed JSON from upstream") from e
