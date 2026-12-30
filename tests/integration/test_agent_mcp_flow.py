"""Agent → MCP → operations chain. Booker is faked at the HTTP boundary."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx

from order_agent import mcp_server, operations
from order_agent.booker_client import BookerClient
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

BOOKING_BODY = {
    "firstname": "Sam",
    "lastname": "Lee",
    "totalprice": 150,
    "depositpaid": True,
    "bookingdates": {"checkin": "2025-01-01", "checkout": "2025-01-05"},
    "additionalneeds": "Breakfast",
}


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

    def __init__(self, trace, tool="create_order", tool_args=None):
        self.trace = trace
        self.tool = tool
        self.tool_args = tool_args if tool_args is not None else TOOL_ARGS

    def send(self, message: str):
        self.trace["prompt"] = message
        self.trace["tool"] = self.tool
        self.trace["tool_args"] = self.tool_args
        mcp_result = asyncio.run(mcp_server.mcp.call_tool(self.tool, self.tool_args))
        payload = _mcp_payload(mcp_result)
        self.trace["mcp_result"] = payload
        run = MagicMock()
        run.id = "integration-1"
        run.agent_id = "integration-agent"
        run.messages.return_value = []
        run.wait.return_value = SimpleNamespace(
            status="finished",
            result=json.dumps(payload),
            id="integration-1",
            agent_id="integration-agent",
            model=None,
            usage=None,
            duration_ms=0,
            request_id=None,
        )
        return run


def _ops_fn(tool):
    return {
        "create_order": operations.create_order,
        "get_order": operations.get_order,
        "list_orders": operations.list_orders,
        "update_order": operations.update_order,
        "replace_order": operations.replace_order,
        "delete_order": operations.delete_order,
    }[tool]


def _run_chain(booker, prompt=PROMPT, tool="create_order", tool_args=None):
    """Class-level prompt: OrderAgentSession.ask, MCP tools real, Booker faked."""
    tool_args = TOOL_ARGS if tool_args is None else tool_args
    trace = {"ops_args": []}
    real_ops = _ops_fn(tool)

    def spy_ops(client, args):
        trace["ops_args"].append(args)
        return real_ops(client, args)

    session = OrderAgentSession()
    session._agent = _ChainAgent(trace, tool=tool, tool_args=tool_args)

    with patch.object(mcp_server, "get_client", return_value=booker), patch.object(
        operations, tool, side_effect=spy_ops
    ):
        text = session.ask(prompt)

    trace["agent_text"] = text
    return trace


def _json_response(status, body):
    if isinstance(body, (dict, list)):
        content = json.dumps(body).encode()
        headers = {"content-type": "application/json"}
    else:
        content = str(body).encode()
        headers = {"content-type": "text/plain"}
    return httpx.Response(status, content=content, headers=headers)


def _http_booker(handler):
    """Real BookerClient whose only fake is the HTTP transport."""
    client = BookerClient(base_url="http://booker.test", username="admin", password="password123")
    client._http = httpx.Client(
        base_url="http://booker.test",
        transport=httpx.MockTransport(handler),
    )
    return client


class _CannedHttp:
    """Records Booker HTTP calls and returns canned responses by method+path."""

    def __init__(self, routes, default=None):
        self.routes = routes
        self.default = default or (500, "unexpected")
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append((request.method, path, request.content.decode() if request.content else ""))
        for method, suffix, status, body in self.routes:
            if request.method == method and path.endswith(suffix):
                return _json_response(status, body)
        status, body = self.default
        return _json_response(status, body)

    def hit(self, method, suffix):
        return any(m == method and p.endswith(suffix) for m, p, _ in self.calls)


AUTH_OK = {"token": "canned-token"}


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


# --- HTTP-boundary scenarios: real BookerClient, canned transport ---

def test_create_booking_http_success_chain():
    http = _CannedHttp([("POST", "/booking", 200, {"bookingid": 101, "booking": BOOKING_BODY})])
    trace = _run_chain(_http_booker(http))
    payload = json.loads(trace["agent_text"])

    assert INSTRUCTIONS in trace["prompt"]
    assert len(trace["ops_args"]) == 1
    assert payload["ok"] is True
    assert payload["status"] == 200
    assert payload["data"]["bookingid"] == 101
    assert http.hit("POST", "/booking")


def test_booker_rejects_create_with_http_400():
    http = _CannedHttp([("POST", "/booking", 400, "booking rejected")])
    prompt = "Create a booking that Booker will reject"
    trace = _run_chain(_http_booker(http), prompt=prompt)
    payload = json.loads(trace["agent_text"])

    assert payload["ok"] is False
    assert payload["status"] == 400
    assert "400" in payload["error"]
    assert "booking rejected" in payload["error"]
    assert trace["mcp_result"]["ok"] is False
    assert len(trace["ops_args"]) == 1
    assert http.hit("POST", "/booking")


def test_empty_inventory_list_orders_chain():
    http = _CannedHttp([("GET", "/booking", 200, [])])
    prompt = "List all orders"
    trace = _run_chain(
        _http_booker(http),
        prompt=prompt,
        tool="list_orders",
        tool_args={},
    )
    payload = json.loads(trace["agent_text"])

    assert INSTRUCTIONS in trace["prompt"]
    assert "User request: " + prompt in trace["prompt"]
    assert trace["tool"] == "list_orders"
    assert payload["ok"] is True
    assert payload["data"] == []
    assert len(trace["ops_args"]) == 1
    assert http.hit("GET", "/booking")


def test_get_order_not_found_chain():
    http = _CannedHttp([("GET", "/booking/999", 404, "Not Found")])
    prompt = "Get order 999"
    trace = _run_chain(
        _http_booker(http),
        prompt=prompt,
        tool="get_order",
        tool_args={"booking_id": 999},
    )
    payload = json.loads(trace["agent_text"])

    assert trace["tool"] == "get_order"
    assert payload["ok"] is False
    assert payload["status"] == 404
    assert "404" in payload["error"]
    assert len(trace["ops_args"]) == 1
    assert trace["ops_args"][0]["booking_id"] == 999
    assert http.hit("GET", "/booking/999")


def test_invalid_create_input_never_calls_booker():
    http = _CannedHttp([], default=(599, "should-not-hit"))
    prompt = "Create a booking with no dates"
    bad_args = {
        "firstname": "Sam",
        "lastname": "Lee",
        "totalprice": 150,
        "depositpaid": True,
        "checkin": "",
        "checkout": "",
        "additionalneeds": "",
    }
    trace = _run_chain(
        _http_booker(http),
        prompt=prompt,
        tool="create_order",
        tool_args=bad_args,
    )
    payload = json.loads(trace["agent_text"])

    assert INSTRUCTIONS in trace["prompt"]
    assert payload["ok"] is False
    assert "Missing required" in payload["error"]
    assert len(trace["ops_args"]) == 1
    assert http.calls == []


def test_update_order_http_chain():
    http = _CannedHttp(
        [
            ("POST", "/auth", 200, AUTH_OK),
            ("PATCH", "/booking/101", 200, {**BOOKING_BODY, "firstname": "Alex"}),
        ]
    )
    prompt = "Update order 101 firstname to Alex"
    trace = _run_chain(
        _http_booker(http),
        prompt=prompt,
        tool="update_order",
        tool_args={"booking_id": 101, "firstname": "Alex"},
    )
    payload = json.loads(trace["agent_text"])

    assert payload["ok"] is True
    assert payload["data"]["firstname"] == "Alex"
    assert len(trace["ops_args"]) == 1
    assert http.hit("POST", "/auth")
    assert http.hit("PATCH", "/booking/101")


def test_update_blocked_when_booker_auth_fails():
    http = _CannedHttp([("POST", "/auth", 401, "bad credentials")])
    prompt = "Update order 101 firstname to Alex"
    trace = _run_chain(
        _http_booker(http),
        prompt=prompt,
        tool="update_order",
        tool_args={"booking_id": 101, "firstname": "Alex"},
    )
    payload = json.loads(trace["agent_text"])

    assert payload["ok"] is False
    assert "401" in payload["error"]
    assert http.hit("POST", "/auth")
    assert not http.hit("PATCH", "/booking/101")


def test_delete_order_http_chain():
    http = _CannedHttp(
        [
            ("POST", "/auth", 200, AUTH_OK),
            ("DELETE", "/booking/101", 201, "Created"),
        ]
    )
    prompt = "Delete order 101"
    trace = _run_chain(
        _http_booker(http),
        prompt=prompt,
        tool="delete_order",
        tool_args={"booking_id": 101},
    )
    payload = json.loads(trace["agent_text"])

    assert payload["ok"] is True
    assert payload["data"]["deleted"] is True
    assert payload["data"]["bookingid"] == 101
    assert http.hit("DELETE", "/booking/101")


def test_replace_order_http_chain():
    replaced = {**BOOKING_BODY, "firstname": "Alex", "lastname": "Kim"}
    http = _CannedHttp(
        [
            ("POST", "/auth", 200, AUTH_OK),
            ("PUT", "/booking/101", 200, replaced),
        ]
    )
    prompt = "Replace order 101 with Alex Kim"
    args = {
        "booking_id": 101,
        "firstname": "Alex",
        "lastname": "Kim",
        "totalprice": 150,
        "depositpaid": True,
        "checkin": "2025-01-01",
        "checkout": "2025-01-05",
        "additionalneeds": "Breakfast",
    }
    trace = _run_chain(_http_booker(http), prompt=prompt, tool="replace_order", tool_args=args)
    payload = json.loads(trace["agent_text"])

    assert payload["ok"] is True
    assert payload["data"]["firstname"] == "Alex"
    assert http.hit("PUT", "/booking/101")


def test_booker_timeout_surfaces_as_chain_error():
    def boom(_request):
        raise httpx.ConnectTimeout("booker unreachable")

    prompt = "Create a booking while Booker is down"
    trace = _run_chain(_http_booker(boom), prompt=prompt)
    payload = json.loads(trace["agent_text"])

    assert payload["ok"] is False
    assert "booker unreachable" in payload["error"]
    assert len(trace["ops_args"]) == 1
