"""Central logging for the order agent (console + optional file).

Environment:
  ORDER_AGENT_LOG_LEVEL / LOG_LEVEL — root level (default INFO)
  ORDER_AGENT_LOG_FILE — if set, append logs to this path (rotating, 10MB x3)
"""

from __future__ import annotations

import contextvars
import json
import logging
import os
import sys
import time
import uuid
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler
from typing import Any, Iterator, TextIO

from prometheus_client import Counter, Histogram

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
LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s %(message)s"
LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"

_CONFIGURED = False
trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")
difficulty_var: contextvars.ContextVar[str] = contextvars.ContextVar("difficulty", default="easy")
framework_var: contextvars.ContextVar[str] = contextvars.ContextVar("framework", default="deepeval")
_trace_log = logging.getLogger("order_agent.trace")

DIFFICULTIES = ("easy", "medium", "hard")
FRAMEWORKS = ("deepeval", "locust")
REPORT_FAMILY = "deepeval_locust"
DURATION_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0)

API_REQUESTS = Counter(
    "api_requests_total",
    "API-layer HTTP requests",
    ["difficulty", "framework", "report_family", "name", "method", "endpoint", "status"],
)
API_REQUEST_DURATION = Histogram(
    "api_request_duration_seconds",
    "API-layer request duration in seconds",
    ["difficulty", "framework", "report_family", "name", "method", "endpoint"],
    buckets=DURATION_BUCKETS,
)
AGENT_STEPS = Counter(
    "agent_steps_total",
    "Agent-step executions",
    ["difficulty", "framework", "report_family", "name", "step"],
)
AGENT_STEP_DURATION = Histogram(
    "agent_step_duration_seconds",
    "Agent-step duration in seconds",
    ["difficulty", "framework", "report_family", "name", "step"],
    buckets=DURATION_BUCKETS,
)
TOOL_CALLS = Counter(
    "tool_calls_total",
    "MCP tool calls",
    ["difficulty", "framework", "report_family", "name", "tool"],
)
TOOL_CALL_DURATION = Histogram(
    "tool_call_duration_seconds",
    "Duration attributed to each completed MCP tool call (seconds)",
    ["difficulty", "framework", "report_family", "name", "tool"],
    buckets=DURATION_BUCKETS,
)


class _FlushingStreamHandler(logging.StreamHandler):
    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        self.flush()


def _resolve_level() -> int:
    raw = os.environ.get("ORDER_AGENT_LOG_LEVEL") or os.environ.get("LOG_LEVEL") or "INFO"
    return getattr(logging, str(raw).upper(), logging.INFO)


def configure_logging(*, stream: TextIO | None = None) -> None:
    """Console logging (stdout by default) plus optional file from ORDER_AGENT_LOG_FILE."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    level = _resolve_level()
    formatter = logging.Formatter(LOG_FORMAT, LOG_DATEFMT)

    root = logging.getLogger()
    root.handlers.clear()
    root.setLevel(level)

    console = _FlushingStreamHandler(stream or sys.stdout)
    console.setLevel(level)
    console.setFormatter(formatter)
    root.addHandler(console)

    log_path = os.environ.get("ORDER_AGENT_LOG_FILE", "").strip()
    if log_path:
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=10_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        root.addHandler(file_handler)

    logging.getLogger("werkzeug").setLevel(level)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("mcp").setLevel(level)
    _trace_log.setLevel(level)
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


def normalize_difficulty(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if text in DIFFICULTIES else "easy"


def normalize_framework(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if text in FRAMEWORKS else "deepeval"


def current_difficulty() -> str:
    return difficulty_var.get()


def current_framework() -> str:
    return framework_var.get()


def set_eval_context(difficulty: Any = None, framework: Any = None) -> tuple[str, str]:
    level = normalize_difficulty(difficulty if difficulty is not None else current_difficulty())
    source = normalize_framework(framework if framework is not None else current_framework())
    difficulty_var.set(level)
    framework_var.set(source)
    return level, source


def set_eval_context_from_request(payload: Any = None, headers: Any = None) -> tuple[str, str]:
    header_map = {str(key).lower(): str(item) for key, item in dict(headers or {}).items()}
    body = payload if isinstance(payload, dict) else {}
    difficulty = body.get("difficulty") or header_map.get("x-eval-difficulty") or header_map.get("x-difficulty")
    framework = body.get("framework") or header_map.get("x-eval-framework")
    return set_eval_context(difficulty, framework)


def metric_name(kind: str) -> str:
    """Locust-style stats name with difficulty baked in: deepeval_locust[easy] POST /prompt."""
    return f"{REPORT_FAMILY}[{current_difficulty()}] {kind}"


def _base_metric_labels() -> dict[str, str]:
    return {
        "difficulty": current_difficulty(),
        "framework": current_framework(),
        "report_family": REPORT_FAMILY,
    }


def observe_api_request(method: str, endpoint: str, status: int | str, seconds: float) -> None:
    base = _base_metric_labels()
    name = metric_name(f"{method} {endpoint}")
    API_REQUESTS.labels(
        **base, name=name, method=method, endpoint=endpoint, status=str(status)
    ).inc()
    API_REQUEST_DURATION.labels(**base, name=name, method=method, endpoint=endpoint).observe(seconds)


def observe_agent_step(step: str, seconds: float) -> None:
    base = _base_metric_labels()
    name = metric_name(step)
    AGENT_STEPS.labels(**base, name=name, step=step).inc()
    AGENT_STEP_DURATION.labels(**base, name=name, step=step).observe(seconds)


def observe_tool_call(tool: str, seconds: float) -> None:
    base = _base_metric_labels()
    tool_name = tool or "unknown"
    name = metric_name(tool_name)
    TOOL_CALLS.labels(**base, name=name, tool=tool_name).inc()
    TOOL_CALL_DURATION.labels(**base, name=name, tool=tool_name).observe(seconds)


@contextmanager
def timed_agent_step(step: str) -> Iterator[dict[str, float]]:
    started = time.perf_counter()
    timing = {"seconds": 0.0}
    try:
        yield timing
    finally:
        timing["seconds"] = time.perf_counter() - started
        observe_agent_step(step, timing["seconds"])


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
    fields.setdefault("difficulty", current_difficulty())
    fields.setdefault("framework", current_framework())
    fields.setdefault("report_family", REPORT_FAMILY)
    for key, item in fields.items():
        if item is None:
            continue
        parts.append(f"{key}={_logfmt_value(item)}")
    _trace_log.info(" ".join(parts))


def model_log_fields(model: Any) -> dict[str, Any]:
    """Flatten Cursor SDK ModelSelection (or a model id string) for logfmt."""
    if model is None:
        return {}
    if isinstance(model, str):
        return {"model_id": model} if model else {}
    model_id = getattr(model, "id", None)
    fields: dict[str, Any] = {}
    if isinstance(model_id, str) and model_id:
        fields["model_id"] = model_id
    params = getattr(model, "params", None)
    if params:
        rendered: list[str] = []
        for param in params:
            if isinstance(param, dict):
                pid = param.get("id", "")
                pval = param.get("value", "")
                rendered.append(f"{pid}={pval}" if pid else str(param))
            else:
                pid = getattr(param, "id", None)
                pval = getattr(param, "value", None)
                rendered.append(f"{pid}={pval}" if pid else str(param))
        if rendered:
            fields["model_params"] = ",".join(rendered)
    return fields


def usage_log_fields(usage: Any) -> dict[str, Any]:
    """Flatten Cursor SDK TokenUsage (snake or camel keys) for logfmt."""
    if usage is None:
        return {}
    if isinstance(usage, dict):
        def _get(*keys: str) -> Any:
            for key in keys:
                if key in usage and usage[key] is not None:
                    return usage[key]
            return None

        values = {
            "input_tokens": _get("input_tokens", "inputTokens"),
            "output_tokens": _get("output_tokens", "outputTokens"),
            "cache_read_tokens": _get("cache_read_tokens", "cacheReadTokens"),
            "cache_write_tokens": _get("cache_write_tokens", "cacheWriteTokens"),
            "reasoning_tokens": _get("reasoning_tokens", "reasoningTokens"),
            "total_tokens": _get("total_tokens", "totalTokens"),
        }
        return {key: item for key, item in values.items() if item is not None}
    fields: dict[str, Any] = {}
    for name in (
        "input_tokens",
        "output_tokens",
        "cache_read_tokens",
        "cache_write_tokens",
        "reasoning_tokens",
        "total_tokens",
    ):
        value = getattr(usage, name, None)
        if value is not None:
            fields[name] = value
    return fields


def log_llm_turn(*, model_requested: str, model: Any = None, usage: Any = None, **fields: Any) -> None:
    """Per-turn token usage from SDKUsageMessage (type=usage) on the run stream."""
    log_trace(
        "llm_turn",
        model_requested=model_requested,
        **model_log_fields(model),
        **usage_log_fields(usage),
        **fields,
    )


def log_llm_run(*, model_requested: str, model: Any = None, usage: Any = None, **fields: Any) -> None:
    """Whole-run model identity and cumulative TokenUsage after run.wait()."""
    log_trace(
        "llm_run",
        model_requested=model_requested,
        **model_log_fields(model),
        **usage_log_fields(usage),
        **fields,
    )


def log_operation_failure(operation: str, result: dict[str, Any]) -> None:
    """WARNING when an operations handler returns ok=false."""
    if result.get("ok"):
        return
    logging.getLogger("order_agent.operations").warning(
        "[ERROR] %s failed status=%s error=%s",
        operation,
        result.get("status"),
        preview(result.get("error")),
    )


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