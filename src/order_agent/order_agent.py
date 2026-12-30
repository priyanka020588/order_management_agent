#!/usr/bin/env python3
"""Order management agent over the Restful Booker API via MCP."""

from __future__ import annotations

import json
import logging
import os
import sys
from typing import Any

from cursor_sdk import (
    Agent,
    AgentOptions,
    CursorAgentError,
    HttpMcpServerConfig,
    LocalAgentOptions,
    RunResult,
)

from .logging_config import (
    configure_logging,
    log_llm_run,
    log_llm_turn,
    log_trace,
    model_log_fields,
    new_trace_id,
    observe_tool_call,
    preview,
    set_eval_context,
    timed_agent_step,
)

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


def _iter_run_messages(run: object) -> list[object]:
    """Drain run.messages() without failing when the handle is a test mock."""
    getter = getattr(run, "messages", None)
    if not callable(getter):
        return []
    try:
        stream = getter()
    except Exception:
        return []
    if stream is None:
        return []
    try:
        return list(stream)
    except TypeError:
        return []


def _json_safe(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except TypeError:
        return str(value)


def _completed_tools(messages: list[object]) -> list[dict[str, Any]]:
    """Completed/error MCP tool turns. Live SDK names the wrapper 'mcp' and puts toolName in args."""
    tools: list[dict[str, Any]] = []
    for item in messages:
        if getattr(item, "type", None) != "tool_call":
            continue
        if getattr(item, "status", None) not in ("completed", "error"):
            continue
        args = getattr(item, "args", None)
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                args = {}
        if not isinstance(args, dict):
            args = {}
        name = str(args.get("toolName") or args.get("tool_name") or getattr(item, "name", "") or "")
        inner = args.get("args")
        if not isinstance(inner, dict):
            inner = {
                key: value
                for key, value in args.items()
                if key not in {"toolName", "tool_name", "providerIdentifier"}
            }
        tools.append(
            {
                "name": name,
                "args": _json_safe(inner),
                "output": _json_safe(getattr(item, "result", None)),
            }
        )
    return tools


def wait_run_with_trace(
    agent: Agent,
    message: str,
    *,
    model_requested: str = MODEL,
    tools_out: list[dict[str, Any]] | None = None,
) -> RunResult:
    """send() → log stream usage → wait(). Same terminal result as send().wait()."""
    completed_tools: list[dict[str, Any]] = []
    with timed_agent_step("llm_run") as timing:
        run = agent.send(message)
        agent_id = getattr(agent, "agent_id", None) or getattr(run, "agent_id", None)
        run_id = getattr(run, "id", None)
        stream_model = getattr(agent, "model", None)
        log_trace(
            "llm_run_start",
            model_requested=model_requested,
            agent_id=agent_id,
            run_id=run_id,
            **model_log_fields(stream_model),
        )
        messages = _iter_run_messages(run)
        completed_tools = _completed_tools(messages)
        if tools_out is not None:
            tools_out.extend(completed_tools)
        for item in messages:
            msg_type = getattr(item, "type", None)
            agent_id = getattr(item, "agent_id", None) or agent_id
            run_id = getattr(item, "run_id", None) or run_id
            if msg_type == "system" and getattr(item, "model", None) is not None:
                stream_model = item.model
            elif msg_type == "usage":
                log_llm_turn(
                    model_requested=model_requested,
                    model=stream_model,
                    usage=getattr(item, "usage", None),
                    agent_id=agent_id,
                    run_id=run_id,
                )
        result = run.wait()
        result_model = getattr(result, "model", None) or stream_model
        log_llm_run(
            model_requested=model_requested,
            model=result_model,
            usage=getattr(result, "usage", None),
            agent_id=getattr(result, "agent_id", None) or agent_id,
            run_id=getattr(result, "id", None) or run_id,
            request_id=getattr(result, "request_id", None),
            duration_ms=getattr(result, "duration_ms", None),
            status=getattr(result, "status", None),
        )
    for tool in completed_tools:
        observe_tool_call(str(tool.get("name") or "unknown"), timing["seconds"])
    return result


def run_turn(agent: Agent, text: str, include_instructions: bool) -> int:
    set_eval_context("easy", "deepeval")
    new_trace_id()
    log.info("[REQUEST] method=run_turn prompt=%s", preview(text))
    log_trace("user_token", token_present=False, token_type="none", token="none")
    log_trace("user_prompt", prompt=text)
    message = f"{INSTRUCTIONS}\nUser request: {text}" if include_instructions else text
    log_trace(
        "agent_forward",
        mcp_url=mcp_url(),
        model=MODEL,
        forwarded=f"User request: {text}" if include_instructions else text,
        **model_log_fields(getattr(agent, "model", None)),
    )
    result = wait_run_with_trace(agent, message, model_requested=MODEL)
    if result.status == "error":
        log.error("[ERROR] run_turn failed id=%s", result.id)
        log_trace("user_response", ok=False, error=f"run failed: {result.id}")
        print(f"run failed: {result.id}", file=sys.stderr)
        return 2
    if result.status != "finished":
        log.error(
            "[ERROR] run_turn ended status=%s id=%s",
            result.status,
            result.id,
        )
        log_trace("user_response", ok=False, error=f"run ended with status {result.status}: {result.id}")
        print(f"run ended with status {result.status}: {result.id}", file=sys.stderr)
        return 2
    log_trace("user_response", ok=True, displayed=result.result or "")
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
