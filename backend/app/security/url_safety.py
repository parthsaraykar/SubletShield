"""Syntactic URL safety validation for user-supplied listing URLs.

Phase 1 never fetches URLs. This module rejects URLs that are unsafe to *store or later fetch*:
non-HTTP(S) schemes, embedded credentials, non-standard ports, localhost / internal hostnames and
IP literals in private, loopback, link-local, multicast, reserved or unspecified ranges.

IMPORTANT: syntactic validation is necessary but NOT sufficient for SSRF protection. A public hostname
can resolve to a private address (DNS rebinding) and redirects can point inward. Any future fetcher
must resolve DNS, validate every resolved address with `is_public_ip`, pin the connection to the
validated address, and re-validate on every redirect hop (see docs/THREAT_MODEL.md, T-SSRF).
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

ALLOWED_SCHEMES = frozenset({"http", "https"})
ALLOWED_PORTS = frozenset({None, 80, 443})
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home", ".corp", ".intranet")
_BLOCKED_HOSTS = frozenset({"localhost", "metadata.google.internal", "metadata"})


class UnsafeURLError(ValueError):
    pass


def is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return is_public_ip(ip.ipv4_mapped)
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified or not ip.is_global)


def _parse_ip_literal(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    # Reject legacy numeric forms browsers/resolvers may accept (e.g. "2130706433", "0x7f.1", "127.1").
    parts = host.split(".")
    if all(p and (p.isdigit() or p.lower().startswith("0x")) for p in parts):
        raise UnsafeURLError("Numeric host forms are not allowed.")
    return None


def validate_listing_url(url: str) -> str:
    """Return the URL (stripped) if syntactically safe, else raise UnsafeURLError."""
    url = url.strip()
    if len(url) > 2048:
        raise UnsafeURLError("URL is too long.")
    if any(c.isspace() or ord(c) < 0x20 for c in url):
        raise UnsafeURLError("URL contains whitespace or control characters.")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as e:
        raise UnsafeURLError("URL could not be parsed.") from e
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeURLError("Only http and https URLs are accepted.")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise UnsafeURLError("URLs with embedded credentials are not accepted.")
    if port not in ALLOWED_PORTS:
        raise UnsafeURLError("Only the default web ports are accepted.")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise UnsafeURLError("URL has no host.")
    # Only plain ASCII hostnames / IP literals. Rejects IDNA tricks such as full-width dots
    # ("127\uff0e0.0.1" -> 127.0.0.1 after IDNA), homoglyph domains and percent-encoded hosts (review M1).
    if ":" in host:
        if not re.fullmatch(r"[0-9a-f:.]+", host):
            raise UnsafeURLError("Invalid IPv6 host.")
    elif not re.fullmatch(r"[a-z0-9.-]+", host) or ".." in host:
        raise UnsafeURLError("Only plain ASCII hostnames are accepted.")
    if host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_HOST_SUFFIXES):
        raise UnsafeURLError("Internal hostnames are not accepted.")
    ip = _parse_ip_literal(host)
    if ip is not None:
        if not is_public_ip(ip):
            raise UnsafeURLError("Private or reserved network addresses are not accepted.")
    elif "." not in host:
        raise UnsafeURLError("Single-label hostnames are not accepted.")
    return url


def url_host(url: str | None) -> str | None:
    if not url:
        return None
    return (urlsplit(url).hostname or "").lower() or None
