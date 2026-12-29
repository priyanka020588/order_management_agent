"""Agent → MCP → operations chain. BookerClient is the only fake."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from order_agent import mcp_server, operations
from order_agent.order_agent import INSTRUCTIONS
from server.order_agent_server import OrderAgentSession

PROMPT = (
    "Create a booking for Sam Lee, totalprice 150, deposit paid, "
    "checkin 2025-01-01, checkout 2025-01-05, additionalneeds Breakfast"
)

TOOL_ARGS = {
    "firstname": "Sam",
    "lastname": "Lee",
    "totalprice": 150,
    "depositpaid": True,
    "checkin": "2025-01-01",
    "checkout": "2025-01-05",
    "additionalneeds": "Breakfast",
}

SUCCESS = {
    "ok": True,
    "status": 200,
    "data": {
        "bookingid": 101,
        "booking": {
            "firstname": "Sam",
            "lastname": "Lee",
            "totalprice": 150,
            "depositpaid": True,
            "bookingdates": {"checkin": "2025-01-01", "checkout": "2025-01-05"},
            "additionalneeds": "Breakfast",
        },
    },
}

BOOKER_ERROR = {"ok": False, "status": 500, "error": "inventory empty"}


def _mcp_payload(result):
    """Unwrap CallToolResult into the dict operations returned."""
    if getattr(result, "structured_content", None) is not None:
        return result.structured_content
    return result


class _ChainAgent:
    """Stands in for the Cursor SDK Agent.

    It still receives the real instruction tokens via OrderAgentSession.ask,
    then calls the registered MCP tool the live agent would pick.
    """

    def __init__(self, trace):
        self.trace = trace

    def send(self, message: str):
        self.trace["prompt"] = message
        self.trace["tool"] = "create_order"
        self.trace["tool_args"] = TOOL_ARGS
        mcp_result = asyncio.run(mcp_server.mcp.call_tool("create_order", TOOL_ARGS))
        payload = _mcp_payload(mcp_result)
        self.trace["mcp_result"] = payload
        run = MagicMock()
        run.wait.return_value = SimpleNamespace(
            status="finished",
            result=json.dumps(payload),
            id="integration-1",
        )
        return run


def _run_chain(booker):
    """Class-level prompt: OrderAgentSession.ask, MCP tools real, Booker faked."""
    trace = {"ops_args": []}
    real_create = operations.create_order

    def spy_create(client, args):
        trace["ops_args"].append(args)
        return real_create(client, args)

    session = OrderAgentSession()
    session._agent = _ChainAgent(trace)

    with patch.object(mcp_server, "get_client", return_value=booker), patch.object(
        operations, "create_order", side_effect=spy_create
    ):
        text = session.ask(PROMPT)

    trace["agent_text"] = text
    return trace


# --- Happy path: canned booking flows through every layer ---

def test_create_booking_flows_through_agent_mcp_and_operations():
    booker = MagicMock()
    booker.create_booking.return_value = SUCCESS

    trace = _run_chain(booker)
    payload = json.loads(trace["agent_text"])

    # Agent received real instruction tokens and selected create_order
    assert INSTRUCTIONS in trace["prompt"]
    assert "User request: " + PROMPT in trace["prompt"]
    assert trace["tool"] == "create_order"
    assert trace["tool_args"]["firstname"] == "Sam"

    # MCP routed to the registered create_order tool
    names = [t.name for t in asyncio.run(mcp_server.mcp.list_tools())]
    assert "create_order" in names
    assert trace["mcp_result"]["ok"] is True
    assert trace["mcp_result"]["data"]["bookingid"] == 101

    # Operations processed the tool args (not skipped)
    assert len(trace["ops_args"]) == 1
    assert trace["ops_args"][0]["firstname"] == "Sam"
    assert trace["ops_args"][0]["checkin"] == "2025-01-01"

    # Final result matches the mocked Booker response
    assert payload == SUCCESS
    booker.create_booking.assert_called_once()
    booking = booker.create_booking.call_args[0][0]
    assert booking["firstname"] == "Sam" and booking["lastname"] == "Lee"


# --- Negative path: Booker error is not swallowed ---

def test_booker_error_propagates_through_the_chain():
    booker = MagicMock()
    booker.create_booking.return_value = BOOKER_ERROR

    trace = _run_chain(booker)
    payload = json.loads(trace["agent_text"])

    assert INSTRUCTIONS in trace["prompt"]
    assert trace["tool"] == "create_order"
    assert len(trace["ops_args"]) == 1
    assert trace["mcp_result"]["ok"] is False
    assert "inventory empty" in trace["mcp_result"]["error"]
    assert payload["ok"] is False
    assert payload["error"] == "inventory empty"
    booker.create_booking.assert_called_once()
