#!/usr/bin/env python3
"""Local web server for the multi-turn Restful Booker order agent."""

from __future__ import annotations

import atexit
import html
import logging
import os
import re
import threading
import time
from pathlib import Path

from cursor_sdk import Agent, CursorAgentError
from flask import Flask, Response, jsonify, request, send_from_directory
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from order_agent.logging_config import (
    configure_logging,
    incoming_token_fields,
    log_trace,
    model_log_fields,
    new_trace_id,
    observe_api_request,
    preview,
    redact,
    set_eval_context_from_request,
)
from order_agent.order_agent import (
    INSTRUCTIONS,
    MODEL,
    agent_options,
    mcp_url,
    wait_run_with_trace,
)

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
UI_DIR = ROOT / "ui"
HOST = "0.0.0.0"
PORT = 5050

ORDER_ID_RE = re.compile(
    r"(?i)("
    r"(?:booking|order)\s*ids?"
    r"|(?:booking|order)id"
    r"|booking\s*#"
    r"|order\s*#"
    r")"
    r"(\s*[:|#*]+\s*|\s+)"
    r"(\**\s*)(\d+)"
)
BOOKING_ID_CELL_RE = re.compile(
    r"(?i)(\|\s*\**\s*(?:booking|order)\s*ids?\s*\**\s*\|\s*\**)(\d+)"
)
BARE_BOOKING_ID_RE = re.compile(
    r"(?i)((?:booking|order)\s+\**)(\d+)(\**)"
)
DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
DETAIL_LABEL = (
    r"(?:guest(?:\s+name)?|first\s*name|last\s*name|total\s*price|price|"
    r"deposit(?:\s*paid)?|check-?in|check-?out|additional\s*needs|extras)"
)
DETAIL_TABLE_RE = re.compile(
    rf"(?i)(\|\s*\**\s*{DETAIL_LABEL}\s*\**\s*\|\s*\**)([^|\n<]+?)(\s*\|)"
)
DETAIL_COLON_RE = re.compile(
    rf"(?i)((?:\*\*)?{DETAIL_LABEL}(?:\*\*)?\s*:\s*\**\s*)([^\n<]+)"
)

app = Flask(__name__)


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def format_agent_response(text: str) -> str:
    """Escape agent text and mark order IDs in blue and booking details in black."""
    escaped = html.escape(text or "")

    def mark_id(match: re.Match[str]) -> str:
        prefix = "".join(match.groups()[:-1])
        booking_id = match.group(match.lastindex or 1)
        return f'{prefix}<span class="order-id">{booking_id}</span>'

    formatted = ORDER_ID_RE.sub(mark_id, escaped)
    formatted = BOOKING_ID_CELL_RE.sub(mark_id, formatted)
    formatted = BARE_BOOKING_ID_RE.sub(
        lambda match: (
            f'{match.group(1)}<span class="order-id">{match.group(2)}</span>{match.group(3)}'
        ),
        formatted,
    )
    formatted = DETAIL_TABLE_RE.sub(
        lambda match: (
            f'{match.group(1)}<span class="booking-detail">{match.group(2).strip()}</span>{match.group(3)}'
        ),
        formatted,
    )
    formatted = DETAIL_COLON_RE.sub(
        lambda match: (
            f'{match.group(1)}<span class="booking-detail">{match.group(2).rstrip()}</span>'
        ),
        formatted,
    )
    def mark_bare_date(match: re.Match[str]) -> str:
        before = formatted[: match.start()]
        if before.rfind("<span") > before.rfind("</span>"):
            return match.group(0)
        return f'<span class="booking-detail">{match.group(0)}</span>'

    formatted = DATE_RE.sub(mark_bare_date, formatted)
    return formatted.replace("\n", "<br>\n")


class OrderAgentSession:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._agent_cm = None
        self._agent: Agent | None = None
        self._include_instructions = True
        self.last_tools: list = []

    def start(self) -> None:
        api_key = os.environ.get("CURSOR_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("Set CURSOR_API_KEY in the environment or in .env.")

        log.info("[METHOD] start model=%s mcp_url=%s", MODEL, mcp_url())
        self._agent_cm = Agent.create(agent_options(api_key=api_key, cwd=str(ROOT)))
        self._agent = self._agent_cm.__enter__()

    def ask(self, prompt: str) -> str:
        if self._agent is None:
            raise RuntimeError("Order agent session is not started.")

        with self._lock:
            log.info("[REQUEST] method=ask prompt=%s", preview(prompt))
            message = (
                f"{INSTRUCTIONS}\nUser request: {prompt}"
                if self._include_instructions
                else prompt
            )
            forwarded = (
                f"User request: {prompt}"
                if self._include_instructions
                else prompt
            )
            log_trace(
                "agent_forward",
                mcp_url=mcp_url(),
                model=MODEL,
                forwarded=forwarded,
                **model_log_fields(getattr(self._agent, "model", None)),
            )
            self.last_tools = []
            result = wait_run_with_trace(
                self._agent, message, model_requested=MODEL, tools_out=self.last_tools
            )
            self._include_instructions = False

        if result.status == "error":
            log.error("[ERROR] agent run failed id=%s", result.id)
            raise RuntimeError(f"run failed: {result.id}")
        if result.status != "finished":
            log.error(
                "[ERROR] agent run ended status=%s id=%s",
                result.status,
                result.id,
            )
            raise RuntimeError(f"run ended with status {result.status}: {result.id}")
        log.info("[METHOD] ask finished id=%s", result.id)
        return result.result or ""

    def close(self) -> None:
        if self._agent_cm is not None:
            self._agent_cm.__exit__(None, None, None)
            self._agent_cm = None
            self._agent = None


SESSION = OrderAgentSession()

if os.environ.get("ORDER_AGENT_CONFIGURE_LOGGING", "1").strip().lower() not in {"0", "false", "no"}:
    configure_logging()


@app.before_request
def log_incoming_request() -> None:
    payload: object
    if request.method in {"POST", "PUT", "PATCH"}:
        payload = request.get_json(silent=True) or {}
    else:
        payload = request.args.to_dict()
    log.info(
        "[REQUEST] method=%s path=%s params=%s",
        request.method,
        request.path,
        preview(redact(payload)),
    )


def _timed_api(endpoint: str, status: int, started: float) -> None:
    observe_api_request(request.method, endpoint, status, time.perf_counter() - started)


@app.get("/")
def index():
    return send_from_directory(UI_DIR, "order_agent_ui.html")


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)


@app.post("/api/chat")
def chat():
    payload = request.get_json(silent=True) or {}
    set_eval_context_from_request(payload, request.headers)
    started = time.perf_counter()
    prompt = str(payload.get("prompt") or "").strip()
    new_trace_id()
    log_trace("user_token", **incoming_token_fields(request.headers, payload))
    log.info("[REQUEST] method=chat prompt=%s", preview(prompt))
    log_trace("user_prompt", path=request.path, prompt=prompt)
    if not prompt:
        log.warning("[ERROR] chat rejected empty prompt")
        log_trace("user_response", ok=False, error="Enter a booking request.")
        _timed_api("/api/chat", 400, started)
        return jsonify({"ok": False, "error": "Enter a booking request."}), 400

    try:
        text = SESSION.ask(prompt)
    except CursorAgentError as err:
        log.warning("[ERROR] chat CursorAgentError: %s", preview(err.message))
        log_trace("user_response", ok=False, error=err.message)
        _timed_api("/api/chat", 502, started)
        return jsonify({"ok": False, "error": err.message}), 502
    except Exception as err:
        log.error("[ERROR] chat failed: %s", err)
        log_trace("user_response", ok=False, error=str(err))
        _timed_api("/api/chat", 500, started)
        return jsonify({"ok": False, "error": str(err)}), 500

    log_trace("user_response", ok=True, displayed=text)
    _timed_api("/api/chat", 200, started)
    return jsonify(
        {
            "ok": True,
            "text": text,
            "html": format_agent_response(text),
        }
    )


@app.post("/prompt")
def prompt():
    """Forward a prompt to the in-process agent. JSON in, JSON out."""
    payload = request.get_json(silent=True) or {}
    set_eval_context_from_request(payload, request.headers)
    started = time.perf_counter()
    text = str(payload.get("prompt") or "").strip()
    if not text:
        _timed_api("/prompt", 400, started)
        return jsonify({"ok": False, "error": "Enter a booking request."}), 400
    try:
        result = SESSION.ask(text)
    except CursorAgentError as err:
        _timed_api("/prompt", 502, started)
        return jsonify({"ok": False, "error": err.message}), 502
    except Exception as err:
        _timed_api("/prompt", 500, started)
        return jsonify({"ok": False, "error": str(err)}), 500
    _timed_api("/prompt", 200, started)
    return jsonify({"ok": True, "text": result, "tools": SESSION.last_tools})


def main() -> None:
    load_env_file(ROOT / ".env")
    configure_logging()
    SESSION.start()
    atexit.register(SESSION.close)
    log.info("[REQUEST] server listening host=%s port=%s", HOST, PORT)
    print(f"Order agent UI: http://{HOST}:{PORT}", flush=True)
    app.run(host=HOST, port=PORT, debug=False, threaded=True)


if __name__ == "__main__":
    main()
