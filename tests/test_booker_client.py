"""BookerClient tests — HTTP layer is faked via httpx MockTransport."""

import json
import httpx
import pytest
from order_agent.booker_client import BookerClient


def _client_with(handler):
    """Create a BookerClient wired to a fake HTTP handler."""
    c = BookerClient(base_url="http://test", username="u", password="p")
    c._http = httpx.Client(base_url="http://test", transport=httpx.MockTransport(handler))
    return c


def _json_handler(status, body):
    """Handler that always returns a fixed JSON response."""
    raw = json.dumps(body).encode()
    return lambda req: httpx.Response(status, content=raw,
                                      headers={"content-type": "application/json"})


# --- Result parsing: status code → ok/error mapping ---

def test_200_means_ok():
    c = _client_with(_json_handler(200, [{"bookingid": 1}]))
    r = c.list_bookings()
    assert r["ok"] is True and r["status"] == 200


def test_500_means_error_with_message():
    c = _client_with(lambda req: httpx.Response(500, content=b"Server Error",
                                                 headers={"content-type": "text/plain"}))
    r = c.list_bookings()
    assert r["ok"] is False and "500" in r["error"]


# --- Auth gating: write ops must abort if token is missing ---

def test_patch_blocked_when_auth_returns_no_token():
    """Auth succeeds (200) but response has no token field → patch must not fire."""
    hit_booking = []

    def handler(req):
        path = req.url.raw_path.decode()
        if "/auth" in path:
            return httpx.Response(200, content=json.dumps({"reason": "nope"}).encode(),
                                  headers={"content-type": "application/json"})
        hit_booking.append(path)
        return httpx.Response(200, content=b"{}", headers={"content-type": "application/json"})

    r = _client_with(handler).patch_booking(10, {"firstname": "X"})
    assert r["ok"] is False
    assert hit_booking == [], "Should never reach /booking/10 after auth failure"


# --- Timeouts must propagate, not be swallowed ---

def test_connect_timeout_raises():
    c = _client_with(lambda req: (_ for _ in ()).throw(httpx.ConnectTimeout("timeout")))
    with pytest.raises(httpx.ConnectTimeout):
        c.list_bookings()
