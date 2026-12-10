"""Optional Cloudflare Turnstile check for AI-consented requests (mitigates distributed draining of the shared
free-tier AI budget; release review). Enabled only when SUBLETSHIELD_TURNSTILE_SECRET_KEY is set.

Verified against developers.cloudflare.com/turnstile (2026-12-10): POST
https://challenges.cloudflare.com/turnstile/v0/siteverify with `secret`, `response`, optional `remoteip`
(JSON accepted); response JSON `success` (bool), `error-codes`. Tokens are single-use and expire after 300 s;
max length 2048. Fails CLOSED: any error -> not verified (the request can still run without AI).
This raises the cost of automated abuse; it does not make abuse impossible.
"""

from __future__ import annotations

import httpx

from app.providers.http import AllowListedClient

SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
MAX_TOKEN = 2048
_CLIENT: AllowListedClient | None = None
_TRANSPORT: httpx.AsyncBaseTransport | None = None


def set_transport_for_tests(transport: httpx.AsyncBaseTransport | None) -> None:
    global _CLIENT, _TRANSPORT
    _CLIENT, _TRANSPORT = None, transport


async def verify(secret: str, token: str | None, remote_ip: str | None) -> bool:
    global _CLIENT
    if not token or len(token) > MAX_TOKEN:
        return False
    if _CLIENT is None:
        _CLIENT = AllowListedClient(
            timeout_s=5.0, retries=0, max_concurrency=4, transport=_TRANSPORT, retry_on_429=False
        )
    body = {"secret": secret, "response": token}
    if remote_ip and remote_ip != "unknown":
        body["remoteip"] = remote_ip
    try:
        resp = await _CLIENT.request("POST", SITEVERIFY, json=body)
        data = resp.json()
    except Exception:  # noqa: BLE001 — fail closed
        return False
    return resp.status_code == 200 and isinstance(data, dict) and data.get("success") is True
