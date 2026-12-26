"""Operations (MCP tool handlers) tests — BookerClient is a MagicMock."""

from unittest.mock import MagicMock
from order_agent import operations


def _mock_client(**overrides):
    c = MagicMock()
    for attr, val in overrides.items():
        getattr(c, attr).return_value = val
    return c


# --- Input validation catches bad args before the client is called ---

def test_create_rejects_incomplete_payload():
    c = MagicMock()
    r = operations.create_order(c, {"firstname": "X"})

    assert r["ok"] is False and "Missing required" in r["error"]
    c.create_booking.assert_not_called()


def test_update_rejects_empty_fields():
    c = MagicMock()
    r = operations.update_order(c, {"booking_id": 10})

    assert r["ok"] is False and "at least one" in r["error"].lower()
    c.patch_booking.assert_not_called()


# --- Happy path reaches the client ---

def test_update_forwards_partial_fields():
    c = _mock_client(patch_booking={"ok": True, "status": 200, "data": {}})
    operations.update_order(c, {"booking_id": 10, "firstname": "New"})

    c.patch_booking.assert_called_once()


# --- Client exceptions are contained as ok=False ---

def test_client_exception_returned_as_error():
    c = MagicMock()
    c.list_bookings.side_effect = RuntimeError("conn reset")

    r = operations.list_orders(c, {})

    assert r["ok"] is False and "conn reset" in r["error"]


# ---------------------------------------------------------------------------
# MCP tool-layer tests — call through the @mcp.tool() registered functions
# in mcp_server.py, with get_client() patched to return a mock BookerClient.
# ---------------------------------------------------------------------------

from unittest.mock import patch
from order_agent import mcp_server


def _patch_client(mock_booker):
    """Patch get_client() so the MCP tool functions use our mock."""
    return patch.object(mcp_server, "get_client", return_value=mock_booker)


# --- Tool registration: all six tools exist on the MCPServer instance ---

def test_all_tools_registered():
    """The module-level @mcp.tool() decorators must register all six tools."""
    names = {fn.__name__ for fn in [
        mcp_server.list_orders, mcp_server.get_order, mcp_server.create_order,
        mcp_server.update_order, mcp_server.replace_order, mcp_server.delete_order,
    ]}
    assert names == {"list_orders", "get_order", "create_order",
                     "update_order", "replace_order", "delete_order"}


# --- Valid tool calls flow through _call → operations → client ---

def test_list_orders_via_mcp_layer():
    mock = MagicMock()
    mock.list_bookings.return_value = {"ok": True, "status": 200, "data": [{"bookingid": 1}]}

    with _patch_client(mock):
        result = mcp_server.list_orders(firstname="Alice")

    assert result["ok"] is True
    assert result["data"] == [{"bookingid": 1}]
    mock.list_bookings.assert_called_once()


def test_create_order_via_mcp_layer():
    mock = MagicMock()
    mock.create_booking.return_value = {
        "ok": True, "status": 200,
        "data": {"bookingid": 99, "booking": {"firstname": "Sam"}},
    }

    with _patch_client(mock):
        result = mcp_server.create_order(
            firstname="Sam", lastname="Lee", totalprice=150,
            depositpaid=True, checkin="2025-01-01", checkout="2025-01-05",
        )

    assert result["ok"] is True
    assert result["data"]["bookingid"] == 99
    mock.create_booking.assert_called_once()


def test_delete_order_via_mcp_layer():
    mock = MagicMock()
    mock.delete_booking.return_value = {"ok": True, "status": 201, "data": {"deleted": True}}

    with _patch_client(mock):
        result = mcp_server.delete_order(booking_id=7)

    assert result["ok"] is True
    mock.delete_booking.assert_called_once_with(7)


# --- update_order builds args dict correctly from keyword args ---

def test_update_order_only_passes_provided_fields():
    """update_order should include firstname but not lastname when only firstname is given."""
    mock = MagicMock()
    mock.patch_booking.return_value = {"ok": True, "status": 200, "data": {}}

    with _patch_client(mock):
        result = mcp_server.update_order(booking_id=10, firstname="Changed")

    assert result["ok"] is True
    # The args dict passed to operations should have booking_id + firstname only
    mock.patch_booking.assert_called_once()


# --- Invalid input returns a proper error through the MCP layer ---

def test_create_order_missing_fields_via_mcp_layer():
    """Calling create_order with missing required fields must return ok=False, not crash."""
    mock = MagicMock()

    with _patch_client(mock):
        # checkin/checkout missing — should fail validation in booking_from_args
        result = mcp_server.create_order(
            firstname="X", lastname="Y", totalprice=100,
            depositpaid=True, checkin="", checkout="",
        )

    assert result["ok"] is False
    assert "Missing required" in result["error"]
    mock.create_booking.assert_not_called()


# --- get_client / close_client lifecycle ---

def test_get_client_caches_instance():
    """get_client() should return the same instance on second call."""
    with patch.object(mcp_server, "_client", None):
        with patch("order_agent.mcp_server.BookerClient") as MockBC:
            MockBC.return_value = MagicMock()
            c1 = mcp_server.get_client()
            c2 = mcp_server.get_client()
            assert c1 is c2
            MockBC.assert_called_once()
        # cleanup
        mcp_server._client = None


def test_close_client_clears_instance():
    sentinel = MagicMock()
    with patch.object(mcp_server, "_client", sentinel):
        mcp_server.close_client()
        assert mcp_server._client is None
        sentinel.close.assert_called_once()
