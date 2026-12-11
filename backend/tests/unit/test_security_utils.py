import pytest

from app.security.middleware import SlidingWindowLimiter
from app.security.uploads import UploadRejected, validate_image, validate_image_batch
from app.security.url_safety import UnsafeURLError, validate_listing_url


@pytest.mark.parametrize("url", [
    "https://www.zillow.com/homedetails/123", "http://craigslist.org/apa/d/x.html",
    "https://boston.craigslist.org/gbs/apa/1.html", "https://example.com:443/a?b=c",
])
def test_safe_urls_accepted(url):
    assert validate_listing_url(url) == url


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "file:///etc/passwd", "ftp://example.com/x", "gopher://x.com",
    "http://localhost/admin", "http://127.0.0.1/", "http://10.0.0.5/", "http://192.168.1.1/",
    "http://169.254.169.254/latest/meta-data/", "http://[::1]/", "http://[::ffff:127.0.0.1]/",
    "http://0.0.0.0/", "http://2130706433/", "http://0x7f.1/", "http://127.1/",
    "http://user:pass@example.com/", "http://example.com@evil.com/", "http://example.com:8080/",
    "http://metadata.google.internal/", "http://printer.local/", "http://intranet/",
    "http://exa mple.com/", "https://example.com/\nheader", "http://172.16.0.1/", "http://100.64.0.1/",
])
def test_unsafe_urls_rejected(url):
    with pytest.raises(UnsafeURLError):
        validate_listing_url(url)


def test_rate_limiter_window():
    lim = SlidingWindowLimiter(limit=2, window_s=60)
    assert lim.allow("a", now=0) and lim.allow("a", now=1)
    assert not lim.allow("a", now=2)
    assert lim.allow("b", now=2)  # per-client
    assert lim.allow("a", now=61)  # window slides


def test_image_validation_by_magic_bytes():
    assert validate_image(b"\xff\xd8\xff\xe0" + b"0" * 10).mime_type == "image/jpeg"
    assert validate_image(b"\x89PNG\r\n\x1a\n" + b"0" * 10).mime_type == "image/png"
    assert validate_image(b"RIFF\x00\x00\x00\x00WEBPVP8 ").mime_type == "image/webp"
    for bad in [b"", b"<svg onload=alert(1)>", b"GIF89a....", b"%PDF-1.7"]:
        with pytest.raises(UploadRejected):
            validate_image(bad)
    with pytest.raises(UploadRejected):
        validate_image(b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024))
    with pytest.raises(UploadRejected):
        validate_image_batch([b"\xff\xd8\xff"] * 7)


def test_rate_limiter_memory_is_bounded():
    """Review M6: many distinct keys must not grow memory without bound."""
    lim = SlidingWindowLimiter(limit=5, window_s=60, max_keys=100)
    for i in range(1000):
        lim.allow(f"k{i}", now=float(i))  # each key seen once
    assert len(lim) <= 200  # pruned well below 1000 (cap + amortisation slack)


def test_forwarded_for_uses_rightmost_address():
    from app.security.middleware import SecurityMiddleware
    mw = SecurityMiddleware(None, max_body_bytes=1, limiter=SlidingWindowLimiter(1), rate_limited_paths=(),
                            trust_forwarded_for=True)
    scope = {"headers": [(b"x-forwarded-for", b"1.2.3.4, 9.9.9.9")], "client": ("10.0.0.1", 1)}
    assert mw._client_key(scope) == "9.9.9.9"
    mw.trust_xff = False
    assert mw._client_key(scope) == "10.0.0.1"


def test_per_client_rate_limits_behind_trusted_proxy_cannot_be_spoofed(monkeypatch):
    """Release check: with trust_forwarded_for, the RIGHTMOST X-Forwarded-For entry (appended by the proxy) is the
    client key. Clients get separate limits; a client cannot escape its limit by forging leftmost entries."""
    from starlette.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("SUBLETSHIELD_TRUST_FORWARDED_FOR", "true")
    monkeypatch.setenv("SUBLETSHIELD_RATE_LIMIT_PER_MINUTE", "2")
    monkeypatch.setenv("SUBLETSHIELD_BOSTON_DATA_ENABLED", "false")
    get_settings.cache_clear()
    client = TestClient(create_app(get_settings()))
    body = {"demo_scenario": "low_risk_verified"}

    def post(xff):
        return client.post("/api/v1/analyses", json=body, headers={"x-forwarded-for": xff}).status_code

    assert [post("203.0.113.7"), post("203.0.113.7")] == [200, 200]
    assert post("203.0.113.7") == 429
    assert post("1.1.1.1, 203.0.113.7") == 429  # forged leftmost entry does not change the key
    assert post("198.51.100.9") == 200  # a different client is unaffected
    get_settings.cache_clear()


def test_trusted_client_ip_header_keys_clients_when_the_proxy_hop_varies(monkeypatch):
    """Release fix R-4 (measured on Render: the rightmost XFF entry is a Cloudflare edge IP that varies per connection).
    With SUBLETSHIELD_TRUSTED_CLIENT_IP_HEADER=cf-connecting-ip the edge-written header is the key, so one client is
    limited across different edge hops and different clients stay separate."""
    from starlette.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("SUBLETSHIELD_TRUST_FORWARDED_FOR", "true")
    monkeypatch.setenv("SUBLETSHIELD_TRUSTED_CLIENT_IP_HEADER", "cf-connecting-ip")
    monkeypatch.setenv("SUBLETSHIELD_RATE_LIMIT_PER_MINUTE", "2")
    monkeypatch.setenv("SUBLETSHIELD_BOSTON_DATA_ENABLED", "false")
    get_settings.cache_clear()
    client = TestClient(create_app(get_settings()))
    body = {"demo_scenario": "low_risk_verified"}

    def post(cf, edge):
        h = {"cf-connecting-ip": cf, "x-forwarded-for": f"{cf}, {edge}"} if cf else {"x-forwarded-for": edge}
        return client.post("/api/v1/analyses", json=body, headers=h).status_code

    assert [post("203.0.113.7", "104.22.0.1"), post("203.0.113.7", "104.22.0.2")] == [200, 200]
    assert post("203.0.113.7", "104.22.0.3") == 429  # a new edge hop no longer gives a fresh limit
    assert post("198.51.100.9", "104.22.0.1") == 200  # a different client is unaffected
    assert post("203.0.113.7, 1.1.1.1", "104.22.0.4") == 200  # malformed (list) header is ignored: XFF fallback key
    get_settings.cache_clear()


def test_trusted_client_ip_header_rejects_invalid_names(monkeypatch):
    import pytest
    from pydantic import ValidationError

    from app.config import Settings

    with pytest.raises(ValidationError):
        Settings(trusted_client_ip_header="X-Bad Header")
