"""Centralised sanitisation of every outbound AI request payload (Phase 2.1 audit §8).

Applied inside CloudflareClient.run, so no caller can bypass it. Recursively redacts every string in dicts/lists
(messages, prompts, tool arguments, embedding inputs, report context). Non-string leaves (numbers, booleans, image
byte lists) are unchanged. Redaction is pattern-based and imperfect (see app/security/redaction.py).
"""
from __future__ import annotations

import re
from typing import Any

from app.security.redaction import redact

_IMAGE_KEYS = frozenset({"image"})  # the only field allowed to carry raw integer arrays (sanitized image bytes)
# The only string allowed through unredacted: an OpenAI-style image_url data URI (built by the vision provider from
# sanitize_image output, sent only with consent). Strict: known image MIME, pure base64 alphabet, nothing else.
_DATA_URI = re.compile(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}")


def sanitize_outbound(obj: Any, key: str | None = None) -> Any:
    """Recursively redact strings, dict KEYS, tuples/sets (normalised to lists) and long integers. Integer arrays are
    passed through only under an explicitly allow-listed key ("image"); any other integer array is treated as
    possible digit-split data."""
    if isinstance(obj, bool) or obj is None or isinstance(obj, float):
        return obj
    if isinstance(obj, str):
        if key == "url" and _DATA_URI.fullmatch(obj):
            return obj
        return redact(obj).text
    if isinstance(obj, int):
        return "[NUMBER]" if len(str(abs(obj))) >= 7 else obj
    if isinstance(obj, bytes | bytearray):
        return "[BINARY REMOVED]"
    if isinstance(obj, dict):
        return {sanitize_outbound(str(k)): sanitize_outbound(v, str(k)) for k, v in obj.items()}
    if isinstance(obj, list | tuple | set | frozenset):
        items = list(obj)
        if key in _IMAGE_KEYS and all(isinstance(x, int) and not isinstance(x, bool) for x in items):
            return items
        if items and len(items) >= 7 and all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x <= 9
                                             for x in items):
            return "[DIGITS REMOVED]"
        return [sanitize_outbound(v) for v in items]
    return redact(str(obj)).text
