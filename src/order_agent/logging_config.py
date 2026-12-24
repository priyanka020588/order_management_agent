"""Stdout logging helpers so `docker logs` shows the order-agent flow."""

from __future__ import annotations

import json
import logging
import sys
from typing import Any, TextIO

SECRET_KEYS = {
    "authorization",
    "cookie",
    "token",
    "password",
    "api_key",
    "apikey",
    "cursor_api_key",
    "secret",
    "bearer",
}

MAX_PREVIEW = 500

_CONFIGURED = False


class _FlushingStreamHandler(logging.StreamHandler):
    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        self.flush()


def configure_logging(*, stream: TextIO | None = None) -> None:
    """Send logs to stdout by default (docker logs). Use stderr for MCP stdio."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    handler = _FlushingStreamHandler(stream or sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    logging.getLogger("werkzeug").setLevel(logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("mcp").setLevel(logging.INFO)
    _CONFIGURED = True


def preview(value: Any, limit: int = MAX_PREVIEW) -> str:
    if value is None:
        text = ""
    elif isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, default=str, ensure_ascii=False)
        except TypeError:
            text = str(value)
    text = " ".join(text.split())
    if len(text) > limit:
        return text[:limit] + "...[truncated]"
    return text


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        out: dict[Any, Any] = {}
        for key, item in value.items():
            name = str(key).lower().replace("-", "_")
            if name in SECRET_KEYS or "token" in name or name.endswith("_key"):
                out[key] = "[REDACTED]"
            else:
                out[key] = redact(item)
        return out
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def redact_headers(headers: Any) -> dict[str, str]:
    redacted: dict[str, str] = {}
    for key, item in dict(headers).items():
        name = str(key).lower()
        if name in {"authorization", "cookie"} or "token" in name or "key" in name:
            redacted[str(key)] = "[REDACTED]"
        else:
            redacted[str(key)] = str(item)
    return redacted


def redact_body(raw: str) -> Any:
    if not raw:
        return ""
    try:
        parsed = json.loads(raw)
    except ValueError:
        lowered = raw.lower()
        if "token=" in lowered or "password" in lowered:
            return "[REDACTED]"
        return raw
    return redact(parsed)
