#!/usr/bin/env python3
"""Order management agent over the Restful Booker API."""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

from cursor_sdk import (
    Agent,
    CursorAgentError,
    CustomTool,
    CustomToolContext,
    LocalAgentOptions,
)

from .booker_client import BookerClient
from .logging_config import configure_logging, preview
from . import operations

log = logging.getLogger(__name__)

MODEL = "composer-2.5"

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

BOOKING_PROPERTIES = operations.BOOKING_PROPERTIES


def build_tools(client: BookerClient) -> dict[str, CustomTool]:
    def list_orders(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return operations.list_orders(client, args)

    def get_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return operations.get_order(client, args)

    def create_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return operations.create_order(client, args)

    def update_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return operations.update_order(client, args)

    def replace_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return operations.replace_order(client, args)

    def delete_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return operations.delete_order(client, args)

    return {
        "list_orders": CustomTool(
            description="List order IDs. Optional filters: firstname, lastname, checkin, checkout.",
            input_schema=operations.LIST_ORDERS_SCHEMA,
            execute=list_orders,
        ),
        "get_order": CustomTool(
            description="Retrieve one order by booking ID.",
            input_schema=operations.GET_DELETE_SCHEMA,
            execute=get_order,
        ),
        "create_order": CustomTool(
            description="Create a new order/booking.",
            input_schema=operations.CREATE_ORDER_SCHEMA,
            execute=create_order,
        ),
        "update_order": CustomTool(
            description="Partially modify an existing order. Auth is handled automatically.",
            input_schema=operations.UPDATE_ORDER_SCHEMA,
            execute=update_order,
        ),
        "replace_order": CustomTool(
            description="Replace an entire order. All booking fields are required. Auth is handled automatically.",
            input_schema=operations.REPLACE_ORDER_SCHEMA,
            execute=replace_order,
        ),
        "delete_order": CustomTool(
            description="Delete an order by booking ID. Auth is handled automatically.",
            input_schema=operations.GET_DELETE_SCHEMA,
            execute=delete_order,
        ),
    }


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
        with BookerClient() as client:
            with Agent.create(
                api_key=api_key,
                model=MODEL,
                local=LocalAgentOptions(
                    cwd=os.getcwd(),
                    custom_tools=build_tools(client),
                ),
            ) as agent:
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
