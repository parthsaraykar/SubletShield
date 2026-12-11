"""Release review §7: per-path concurrency slots acquired before body buffering; graceful 503; reliable release."""

import asyncio
import json

from app.security.middleware import SecurityMiddleware, SlidingWindowLimiter

PATH = "/api/v1/extractions"


def make(app, slots=1, timeout=None):
    return SecurityMiddleware(app, max_body_bytes=10_000, limiter=SlidingWindowLimiter(1000), rate_limited_paths=(),
                              trust_forwarded_for=False, path_slots={PATH: slots},
                              path_timeouts={PATH: timeout} if timeout else None)


async def call(mw, body=b"x", disconnect=False):
    sent = []

    async def receive():
        if disconnect:
            return {"type": "http.disconnect"}
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(m):
        sent.append(m)

    scope = {"type": "http", "method": "POST", "path": PATH, "headers": [], "client": ("1.2.3.4", 1)}
    await mw(scope, receive, send)
    start = next((m for m in sent if m["type"] == "http.response.start"), None)
    return start, sent


async def ok_app(scope, receive, send, delay=0.0):
    await receive()
    await asyncio.sleep(delay)
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"{}"})


async def test_second_concurrent_upload_gets_503_with_retry_after_and_slot_is_reused():
    gate = asyncio.Event()

    async def slow(scope, receive, send):
        await receive()
        await gate.wait()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    mw = make(slow, slots=1)
    first = asyncio.create_task(call(mw))
    await asyncio.sleep(0.01)
    start, sent = await call(mw)
    assert start["status"] == 503 and (b"retry-after", b"5") in start["headers"]
    assert json.loads(sent[-1]["body"])["error"]["code"] == "server_busy"
    gate.set()
    assert (await first)[0]["status"] == 200
    mw.app = ok_app
    assert (await call(mw))[0]["status"] == 200  # slot released after success


async def test_slot_released_after_app_error_and_client_disconnect():
    async def boom(scope, receive, send):
        await receive()
        raise RuntimeError("decode failed")

    mw = make(boom, slots=1)
    try:
        await call(mw)
    except RuntimeError:
        pass
    await call(mw, disconnect=True)  # client went away while uploading
    mw.app = ok_app
    assert (await call(mw))[0]["status"] == 200


async def test_slot_released_on_cancellation():
    async def hang(scope, receive, send):
        await receive()
        await asyncio.sleep(60)

    mw = make(hang, slots=1)
    t = asyncio.create_task(call(mw))
    await asyncio.sleep(0.01)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        pass
    mw.app = ok_app
    assert (await call(mw))[0]["status"] == 200


async def test_timeout_returns_504_and_releases_slot():
    async def hang(scope, receive, send):
        await receive()
        await asyncio.sleep(60)

    mw = make(hang, slots=1, timeout=0.05)
    start, _ = await call(mw)
    assert start["status"] == 504
    mw.app = ok_app
    assert (await call(mw))[0]["status"] == 200


async def test_p12_busy_upload_body_is_drained_before_the_503_and_never_buffered():
    """P-12: the rejected request's body is read to the end (chunk by chunk, discarded) BEFORE the 503 is sent."""
    gate = asyncio.Event()

    async def slow_app(scope, receive, send):
        await receive()
        await gate.wait()
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"{}"})

    mw = make(slow_app)
    first = asyncio.create_task(call(mw))
    await asyncio.sleep(0.01)
    events, sent = [], []
    chunks = [b"a" * 1000] * 5

    async def receive():
        i = sum(e == "chunk" for e in events)
        events.append("chunk")
        return {"type": "http.request", "body": chunks[i], "more_body": i < len(chunks) - 1}

    async def send(m):
        events.append(m["type"])
        sent.append(m)

    scope = {"type": "http", "method": "POST", "path": PATH, "headers": [], "client": ("1.2.3.4", 1)}
    await mw(scope, receive, send)
    assert events.index("http.response.start") > max(i for i, e in enumerate(events) if e == "chunk")
    assert events.count("chunk") == 5 and sent[0]["status"] == 503
    gate.set()
    await first
