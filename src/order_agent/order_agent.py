#!/usr/bin/env python3
"""Order management agent over the Restful Booker API via MCP."""

from __future__ import annotations

import logging
import os
import sys

from cursor_sdk import (
    Agent,
    AgentOptions,
    CursorAgentError,
    HttpMcpServerConfig,
    LocalAgentOptions,
)

from .logging_config import configure_logging, preview

log = logging.getLogger(__name__)

MODEL = "composer-2.5"
DEFAULT_MCP_URL = "http://127.0.0.1:5051/mcp"

INSTRUCTIONS = """You are an order management agent for the Restful Booker API.
Treat each booking as an order.

Rules:
- Use the tools for every create, retrieve, list, modify, replace, or delete action.
- Never invent booking IDs or field values that the tools did not return.
- For a new order, collect firstname, lastname, totalprice, depositpaid, checkin, checkout, and additionalneeds. Ask if a required field is missing.
- Dates must be YYYY-MM-DD.
- Use update_order for a partial change and replace_order when the user wants the whole order rewritten.
- After each action, reply with the requested outcome: booking ID, guest name, price, deposit, dates, extras, and whether the call succeeded.
- If a tool returns ok=false, report the error and the HTTP status. Do not claim success.
"""


def mcp_url() -> str:
    return os.environ.get("MCP_URL", DEFAULT_MCP_URL).strip() or DEFAULT_MCP_URL


def agent_options(*, api_key: str, cwd: str) -> AgentOptions:
    url = mcp_url()
    log.info("[METHOD] agent mcp_url=%s", url)
    return AgentOptions(
        api_key=api_key,
        model=MODEL,
        local=LocalAgentOptions(cwd=cwd),
        mcp_servers={
            "order-agent": HttpMcpServerConfig(url=url, type="http"),
        },
    )


def read_request() -> str | None:
    if len(sys.argv) > 1:
        return " ".join(sys.argv[1:]).strip()
    return None


def run_turn(agent: Agent, text: str, include_instructions: bool) -> int:
    log.info("[REQUEST] method=run_turn prompt=%s", preview(text))
    message = f"{INSTRUCTIONS}\nUser request: {text}" if include_instructions else text
    result = agent.send(message).wait()
    if result.status == "error":
        print(f"run failed: {result.id}", file=sys.stderr)
        return 2
    if result.status != "finished":
        print(f"run ended with status {result.status}: {result.id}", file=sys.stderr)
        return 2
    print(result.result or "")
    return 0


def chat_loop(agent: Agent, first_request: str | None) -> int:
    include_instructions = True
    last_code = 0

    if first_request:
        last_code = run_turn(agent, first_request, include_instructions=True)
        include_instructions = False
        if not sys.stdin.isatty():
            return last_code

    print(
        "Ask a follow-up to create, get, list, update, or delete an order. Type exit to leave.",
        file=sys.stderr,
    )
    while True:
        try:
            line = input("> ").strip()
        except EOFError:
            break
        if not line:
            continue
        if line.lower() in ("exit", "quit"):
            break
        last_code = run_turn(agent, line, include_instructions=include_instructions)
        include_instructions = False
    return last_code


def main() -> int:
    configure_logging()
    api_key = os.environ.get("CURSOR_API_KEY", "").strip()
    if not api_key:
        print("Set CURSOR_API_KEY to your Grok Build API key.", file=sys.stderr)
        return 1

    first_request = read_request()

    try:
        with Agent.create(agent_options(api_key=api_key, cwd=os.getcwd())) as agent:
            return chat_loop(agent, first_request)
    except CursorAgentError as err:
        print(
            f"startup failed: {err.message}, retryable={err.is_retryable}",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
