"""Structured error envelope: {"error": {"code", "message", "request_id", "fields"?}}. Never includes
stack traces, internal exception text or submitted values."""
from __future__ import annotations

import json


def error_body(code: str, message: str, request_id: str | None, fields: list[dict[str, str]] | None = None) -> bytes:
    detail: dict = {"code": code, "message": message, "request_id": request_id}
    if fields is not None:
        detail["fields"] = fields
    return json.dumps({"error": detail}).encode()
