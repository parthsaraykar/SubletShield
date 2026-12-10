"""Centralised sanitisation of every outbound AI request payload (Phase 2.1 audit §8).

Applied inside CloudflareClient.run, so no caller can bypass it. Recursively redacts every string in dicts/lists
(messages, prompts, tool arguments, embedding inputs, report context). Non-string leaves (numbers, booleans, image
byte lists) are unchanged. Redaction is pattern-based and imperfect (see app/security/redaction.py).
"""
from __future__ import annotations

from typing import Any

from app.security.redaction import redact


def sanitize_outbound(obj: Any) -> Any:
    if isinstance(obj, str):
        return redact(obj).text
    if isinstance(obj, dict):
        return {k: sanitize_outbound(v) for k, v in obj.items()}
    if isinstance(obj, list):
        if obj and all(isinstance(x, int) for x in obj):
            return obj  # image byte array
        return [sanitize_outbound(v) for v in obj]
    return obj
