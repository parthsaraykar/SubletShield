"""HTTP security middleware: request IDs, body-size limit, per-client rate limit, security headers,
privacy-preserving access logs (method, path, status, duration — never bodies or query strings)."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import deque
from threading import Lock

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.security.errors import error_body

log = logging.getLogger("subletshield.access")

SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cache-control", b"no-store"),
    (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'"),
]


class SlidingWindowLimiter:
    """In-memory per-key limiter. Single-process only — adequate for one Render Free instance; a shared
    store (Postgres quota tables) is required before scaling out.

    Memory is bounded (review M6): when the key count exceeds `max_keys`, keys whose newest hit is older than
    the window are evicted; if still over the cap, the least-recently-seen keys are dropped. Eviction runs at
    most once per `max_keys // 10` new keys, so it is amortised rather than per request."""

    def __init__(self, limit: int, window_s: float = 60.0, max_keys: int = 50_000):
        self.limit, self.window, self.max_keys = limit, window_s, max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()
        self._new_since_prune = 0

    def _prune(self, now: float) -> None:
        self._hits = {k: q for k, q in self._hits.items() if q and now - q[-1] < self.window}
        if len(self._hits) > self.max_keys:
            keep = sorted(self._hits.items(), key=lambda kv: kv[1][-1], reverse=True)[: self.max_keys]
            self._hits = dict(keep)
        self._new_since_prune = 0

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            q = self._hits.get(key)
            if q is None:
                q = self._hits[key] = deque()
                self._new_since_prune += 1
                if len(self._hits) > self.max_keys and self._new_since_prune >= max(1, self.max_keys // 10):
                    self._prune(now)
                    q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True

    def __len__(self) -> int:
        return len(self._hits)


class SecurityMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        max_body_bytes: int,
        limiter: SlidingWindowLimiter,
        rate_limited_paths: tuple[str, ...],
        trust_forwarded_for: bool,
        client_ip_header: str | None = None,
        path_body_limits: dict[str, int] | None = None,
        path_slots: dict[str, int] | None = None,
        path_timeouts: dict[str, float] | None = None,
    ):
        self.app = app
        self.max_body = max_body_bytes
        self.path_limits = path_body_limits or {}
        self.limiter = limiter
        self.rate_paths = rate_limited_paths
        self.trust_xff = trust_forwarded_for
        self.client_ip_header = client_ip_header.lower().encode("latin-1") if client_ip_header else None
        # Release review §7: bounded concurrency per heavy path, acquired BEFORE the body is buffered, so concurrent
        # uploads cannot multiply memory. Non-blocking: when full, answer 503 + Retry-After instead of queueing.
        self.slots = {path: asyncio.Semaphore(n) for path, n in (path_slots or {}).items()}
        self.timeouts = dict(path_timeouts or {})

    def _client_key(self, scope: Scope) -> str:
        if self.client_ip_header:  # R-4: single-value header set by the trusted edge (Render: Cloudflare)
            for k, v in scope.get("headers", []):
                if k == self.client_ip_header:
                    ip = v.decode("latin-1").strip()
                    if ip and "," not in ip and len(ip) <= 64:
                        return ip
        if self.trust_xff:
            # Use the RIGHTMOST address: it was appended by the trusted proxy (e.g. Render). The leftmost entries
            # are client-controlled and trivially spoofable (review M6).
            for k, v in scope.get("headers", []):
                if k == b"x-forwarded-for":
                    return v.decode("latin-1").split(",")[-1].strip() or "unknown"
        client = scope.get("client")
        return client[0] if client else "unknown"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex[:16]
        scope.setdefault("state", {})["request_id"] = request_id
        scope["state"]["client_key"] = self._client_key(scope)  # for the per-client daily AI allowance
        started = time.perf_counter()
        status_holder: dict = {"status": 500, "started": False}

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                status_holder["started"] = True
                headers = list(message.get("headers", []))
                headers += SECURITY_HEADERS + [(b"x-request-id", request_id.encode())]
                message["headers"] = headers
            await send(message)

        async def reject(status: int, code: str, msg: str) -> None:
            body = error_body(code, msg, request_id)
            await send_wrapper(
                {
                    "type": "http.response.start",
                    "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
                    + ([(b"retry-after", b"5")] if status == 503 else []),
                }
            )
            await send({"type": "http.response.body", "body": body})

        async def drain(limit: int) -> None:
            """P-12: read and DISCARD the request body (constant memory, bounded by the path limit and 30 s) before an
            early 429/503. Answering while a large upload is still arriving let a proxy reset the connection, so the
            client saw a network error instead of the 503 + Retry-After (measured in production: 2 of 12)."""
            size = 0
            try:
                async with asyncio.timeout(30):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        size += len(message.get("body", b""))
                        if size > limit or not message.get("more_body", False):
                            return
            except TimeoutError:
                return

        try:
            method, path = scope["method"], scope["path"]
            if method == "POST" and path in self.rate_paths and not self.limiter.allow(self._client_key(scope)):
                await drain(self.path_limits.get(path, self.max_body))
                await reject(429, "rate_limited", "Too many requests. Please wait a minute and try again.")
                return
            sem = self.slots.get(path) if method == "POST" else None
            if sem is not None:
                if sem.locked():
                    await drain(self.path_limits.get(path, self.max_body))
                    await reject(
                        503, "server_busy", "The server is busy with other requests. Please try again in a few seconds."
                    )
                    return
                await sem.acquire()
            try:
                limit = self.path_limits.get(path, self.max_body)
                declared = next((v for k, v in scope.get("headers", []) if k == b"content-length"), None)
                if declared is not None:
                    try:
                        too_big = int(declared) > limit
                    except ValueError:
                        await reject(400, "bad_request", "Invalid Content-Length header.")
                        return
                    if too_big:
                        await reject(413, "payload_too_large", "Request body is too large.")
                        return

                if method in ("POST", "PUT", "PATCH"):
                    # Buffer the (small) body up to the limit so chunked bodies without Content-Length are
                    # bounded too, then replay it to the application.
                    chunks, size = [], 0
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        chunk = message.get("body", b"")
                        size += len(chunk)
                        if size > limit:
                            await reject(413, "payload_too_large", "Request body is too large.")
                            return
                        chunks.append(chunk)
                        if not message.get("more_body", False):
                            break
                    body = b"".join(chunks)
                    replayed = False

                    async def replay_receive() -> Message:
                        nonlocal replayed
                        if not replayed:
                            replayed = True
                            return {"type": "http.request", "body": body, "more_body": False}
                        return await receive()

                    timeout = self.timeouts.get(path)
                    if timeout is None:
                        await self.app(scope, replay_receive, send_wrapper)
                    else:
                        try:
                            await asyncio.wait_for(self.app(scope, replay_receive, send_wrapper), timeout)
                        except TimeoutError:
                            if not status_holder["started"]:
                                await reject(504, "request_timeout", "The request took too long. Please try again.")
                else:
                    await self.app(scope, receive, send_wrapper)
            finally:
                if sem is not None:
                    sem.release()  # always released: success, error, client disconnect or cancellation
        finally:
            log.info(
                "%s %s %s %.0fms rid=%s",
                scope.get("method"),
                scope.get("path"),
                status_holder["status"],
                (time.perf_counter() - started) * 1000,
                request_id,
            )
