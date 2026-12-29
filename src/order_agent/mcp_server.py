#!/usr/bin/env python3
"""MCP server for Restful Booker order operations (stdio or streamable HTTP)."""

from __future__ import annotations

import atexit
import logging
import os
import sys
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

from .booker_client import BookerClient
from .logging_config import configure_logging, log_trace, new_trace_id, preview, redact
from . import operations

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]

mcp = MCPServer(
    "order-agent",
    instructions=(
        "Order management tools for the Restful Booker API. "
        "Treat each booking as an order. Dates are YYYY-MM-DD. "
        "Auth for update/replace/delete is handled automatically."
    ),
    log_level=None,
)

_client: BookerClient | None = None


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_client() -> BookerClient:
    global _client
    if _client is None:
        _client = BookerClient()
    return _client


def close_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


def _call(name: str, args: dict[str, Any], handler: Any) -> dict[str, Any]:
    new_trace_id()
    log.info("[REQUEST] method=%s params=%s", name, preview(redact(args)))
    log_trace("mcp_tool", method=name, params=redact(args))
    result = handler(get_client(), args)
    log_trace("mcp_result", method=name, result=redact(result))
    if not result.get("ok"):
        log.warning(
            "[ERROR] mcp tool %s failed status=%s error=%s",
            name,
            result.get("status"),
            preview(result.get("error")),
        )
    return result


@mcp.tool()
def list_orders(
    firstname: str | None = None,
    lastname: str | None = None,
    checkin: str | None = None,
    checkout: str | None = None,
) -> dict[str, Any]:
    """List order IDs. Optional filters: firstname, lastname, checkin, checkout."""
    return _call(
        "list_orders",
        {
            "firstname": firstname,
            "lastname": lastname,
            "checkin": checkin,
            "checkout": checkout,
        },
        operations.list_orders,
    )


@mcp.tool()
def get_order(booking_id: int) -> dict[str, Any]:
    """Retrieve one order by booking ID."""
    return _call("get_order", {"booking_id": booking_id}, operations.get_order)


@mcp.tool()
def create_order(
    firstname: str,
    lastname: str,
    totalprice: float,
    depositpaid: bool,
    checkin: str,
    checkout: str,
    additionalneeds: str = "",
) -> dict[str, Any]:
    """Create a new order/booking."""
    return _call(
        "create_order",
        {
            "firstname": firstname,
            "lastname": lastname,
            "totalprice": totalprice,
            "depositpaid": depositpaid,
            "checkin": checkin,
            "checkout": checkout,
            "additionalneeds": additionalneeds,
        },
        operations.create_order,
    )


@mcp.tool()
def update_order(
    booking_id: int,
    firstname: str | None = None,
    lastname: str | None = None,
    totalprice: float | None = None,
    depositpaid: bool | None = None,
    checkin: str | None = None,
    checkout: str | None = None,
    additionalneeds: str | None = None,
) -> dict[str, Any]:
    """Partially modify an existing order. Auth is handled automatically."""
    args: dict[str, Any] = {"booking_id": booking_id}
    if firstname is not None:
        args["firstname"] = firstname
    if lastname is not None:
        args["lastname"] = lastname
    if totalprice is not None:
        args["totalprice"] = totalprice
    if depositpaid is not None:
        args["depositpaid"] = depositpaid
    if checkin is not None:
        args["checkin"] = checkin
    if checkout is not None:
        args["checkout"] = checkout
    if additionalneeds is not None:
        args["additionalneeds"] = additionalneeds
    return _call("update_order", args, operations.update_order)


@mcp.tool()
def replace_order(
    booking_id: int,
    firstname: str,
    lastname: str,
    totalprice: float,
    depositpaid: bool,
    checkin: str,
    checkout: str,
    additionalneeds: str = "",
) -> dict[str, Any]:
    """Replace an entire order. All booking fields are required. Auth is handled automatically."""
    return _call(
        "replace_order",
        {
            "booking_id": booking_id,
            "firstname": firstname,
            "lastname": lastname,
            "totalprice": totalprice,
            "depositpaid": depositpaid,
            "checkin": checkin,
            "checkout": checkout,
            "additionalneeds": additionalneeds,
        },
        operations.replace_order,
    )


@mcp.tool()
def delete_order(booking_id: int) -> dict[str, Any]:
    """Delete an order by booking ID. Auth is handled automatically."""
    return _call("delete_order", {"booking_id": booking_id}, operations.delete_order)


def _http_mode() -> bool:
    transport = os.environ.get("MCP_TRANSPORT", "stdio").strip().lower()
    return transport in {"http", "streamable-http", "sse"}


def setup_logging() -> None:
    if _http_mode():
        configure_logging(stream=sys.stdout)
    else:
        configure_logging(stream=sys.stderr)


def print_tools() -> None:
    import asyncio

    tools = asyncio.run(mcp.list_tools())
    print("order-agent MCP tools:")
    for tool in tools:
        description = (tool.description or "").split("\n", 1)[0]
        print(f"  - {tool.name}: {description}")


def main() -> int:
    load_env_file(ROOT / ".env")
    setup_logging()
    atexit.register(close_client)

    if "--list-tools" in sys.argv:
        print_tools()
        return 0

    get_client()
    log.info(
        "[REQUEST] mcp server starting transport=%s",
        "streamable-http" if _http_mode() else "stdio",
    )

    if _http_mode():
        host = os.environ.get("MCP_HOST", "0.0.0.0").strip() or "0.0.0.0"
        port = int(os.environ.get("MCP_PORT", "5051"))
        log.info("[REQUEST] mcp listening host=%s port=%s path=/mcp", host, port)
        mcp.run(transport="streamable-http", host=host, port=port)
    else:
        mcp.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
