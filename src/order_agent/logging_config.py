"""Stdout logging helpers so `docker logs` shows the order-agent flow."""

from __future__ import annotations

import contextvars
import json
import logging
import sys
import uuid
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
trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")
_trace_log = logging.getLogger("order_agent.trace")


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


def new_trace_id() -> str:
    trace_id = uuid.uuid4().hex[:12]
    trace_id_var.set(trace_id)
    return trace_id


def set_trace_id(trace_id: str | None) -> str:
    value = (trace_id or "").strip() or "-"
    trace_id_var.set(value)
    return value


def current_trace_id() -> str:
    return trace_id_var.get()


def _logfmt_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if value is None:
        return '""'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    text = preview(value)
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def log_trace(stage: str, **fields: Any) -> None:
    """One structured line per user-journey stage. Grafana panels filter on [TRACE]."""
    parts = [f"[TRACE] stage={stage}", f"trace_id={current_trace_id()}"]
    for key, item in fields.items():
        if item is None:
            continue
        parts.append(f"{key}={_logfmt_value(item)}")
    _trace_log.info(" ".join(parts))


def incoming_token_fields(headers: Any, payload: Any = None) -> dict[str, Any]:
    """Safe summary of whatever credential arrived with the user request."""
    header_map = {str(key).lower(): str(item) for key, item in dict(headers or {}).items()}
    auth = header_map.get("authorization", "").strip()
    cookie = header_map.get("cookie", "").strip()
    body_token = ""
    if isinstance(payload, dict):
        for key in ("token", "access_token", "api_key", "authorization"):
            value = payload.get(key)
            if value:
                body_token = str(value)
                break

    if auth:
        scheme, _, rest = auth.partition(" ")
        token_type = scheme or "authorization"
        present = bool(rest or scheme)
    elif cookie:
        token_type = "cookie"
        present = True
    elif body_token:
        token_type = "body"
        present = True
    else:
        token_type = "none"
        present = False

    return {
        "token_present": present,
        "token_type": token_type,
        "token": "[REDACTED]" if present else "none",
    }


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
