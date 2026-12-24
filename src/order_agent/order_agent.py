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
from .logging_config import configure_logging, preview, redact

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

BOOKING_PROPERTIES = {
    "firstname": {"type": "string", "description": "Guest first name"},
    "lastname": {"type": "string", "description": "Guest last name"},
    "totalprice": {"type": "number", "description": "Total order price"},
    "depositpaid": {"type": "boolean", "description": "Whether the deposit is paid"},
    "checkin": {"type": "string", "description": "Check-in date, YYYY-MM-DD"},
    "checkout": {"type": "string", "description": "Check-out date, YYYY-MM-DD"},
    "additionalneeds": {"type": "string", "description": "Extras such as Breakfast"},
}


def _booking_from_args(args: dict[str, Any], partial: bool) -> dict[str, Any]:
    booking: dict[str, Any] = {}
    for field in ("firstname", "lastname", "additionalneeds"):
        if field in args and args[field] is not None:
            booking[field] = str(args[field])
    if "totalprice" in args and args["totalprice"] is not None:
        booking["totalprice"] = args["totalprice"]
    if "depositpaid" in args and args["depositpaid"] is not None:
        booking["depositpaid"] = bool(args["depositpaid"])
    dates: dict[str, str] = {}
    if args.get("checkin"):
        dates["checkin"] = str(args["checkin"])
    if args.get("checkout"):
        dates["checkout"] = str(args["checkout"])
    if dates:
        booking["bookingdates"] = dates
    if not partial:
        missing = [
            field
            for field in ("firstname", "lastname", "totalprice", "depositpaid")
            if field not in booking
        ]
        if "bookingdates" not in booking or "checkin" not in dates or "checkout" not in dates:
            missing.append("checkin/checkout")
        if missing:
            raise ValueError("Missing required fields: " + ", ".join(missing))
        booking.setdefault("additionalneeds", "")
    elif not booking:
        raise ValueError("Provide at least one field to update.")
    return booking


def _wrap_tool(name: str, fn: Any) -> Any:
    def execute(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        log.info("[METHOD] %s params=%s", name, preview(redact(args)))
        return fn(args, context)

    return execute


def build_tools(client: BookerClient) -> dict[str, CustomTool]:
    def list_orders(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return _tool_result(
            lambda: client.list_bookings(
                firstname=_optional_str(args.get("firstname")),
                lastname=_optional_str(args.get("lastname")),
                checkin=_optional_str(args.get("checkin")),
                checkout=_optional_str(args.get("checkout")),
            )
        )

    def get_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return _tool_result(lambda: client.get_booking(int(args["booking_id"])))

    def create_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return _tool_result(lambda: client.create_booking(_booking_from_args(args, partial=False)))

    def update_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        def _update() -> dict[str, Any]:
            booking_id = int(args["booking_id"])
            updates = {key: value for key, value in args.items() if key != "booking_id"}
            return client.patch_booking(booking_id, _booking_from_args(updates, partial=True))

        return _tool_result(_update)

    def replace_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        def _replace() -> dict[str, Any]:
            booking_id = int(args["booking_id"])
            payload = {key: value for key, value in args.items() if key != "booking_id"}
            return client.replace_booking(booking_id, _booking_from_args(payload, partial=False))

        return _tool_result(_replace)

    def delete_order(args: dict[str, Any], context: CustomToolContext) -> dict[str, Any]:
        return _tool_result(lambda: client.delete_booking(int(args["booking_id"])))

    return {
        "list_orders": CustomTool(
            description="List order IDs. Optional filters: firstname, lastname, checkin, checkout.",
            input_schema={
                "type": "object",
                "properties": {
                    "firstname": {"type": "string"},
                    "lastname": {"type": "string"},
                    "checkin": {"type": "string", "description": "YYYY-MM-DD"},
                    "checkout": {"type": "string", "description": "YYYY-MM-DD"},
                },
            },
            execute=_wrap_tool("list_orders", list_orders),
        ),
        "get_order": CustomTool(
            description="Retrieve one order by booking ID.",
            input_schema={
                "type": "object",
                "properties": {"booking_id": {"type": "integer"}},
                "required": ["booking_id"],
            },
            execute=_wrap_tool("get_order", get_order),
        ),
        "create_order": CustomTool(
            description="Create a new order/booking.",
            input_schema={
                "type": "object",
                "properties": BOOKING_PROPERTIES,
                "required": [
                    "firstname",
                    "lastname",
                    "totalprice",
                    "depositpaid",
                    "checkin",
                    "checkout",
                ],
            },
            execute=_wrap_tool("create_order", create_order),
        ),
        "update_order": CustomTool(
            description="Partially modify an existing order. Auth is handled automatically.",
            input_schema={
                "type": "object",
                "properties": {"booking_id": {"type": "integer"}, **BOOKING_PROPERTIES},
                "required": ["booking_id"],
            },
            execute=_wrap_tool("update_order", update_order),
        ),
        "replace_order": CustomTool(
            description="Replace an entire order. All booking fields are required. Auth is handled automatically.",
            input_schema={
                "type": "object",
                "properties": {"booking_id": {"type": "integer"}, **BOOKING_PROPERTIES},
                "required": [
                    "booking_id",
                    "firstname",
                    "lastname",
                    "totalprice",
                    "depositpaid",
                    "checkin",
                    "checkout",
                ],
            },
            execute=_wrap_tool("replace_order", replace_order),
        ),
        "delete_order": CustomTool(
            description="Delete an order by booking ID. Auth is handled automatically.",
            input_schema={
                "type": "object",
                "properties": {"booking_id": {"type": "integer"}},
                "required": ["booking_id"],
            },
            execute=_wrap_tool("delete_order", delete_order),
        ),
    }


def _tool_result(fn: Any) -> dict[str, Any]:
    try:
        return fn()
    except Exception as err:
        return {"ok": False, "error": str(err)}


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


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
