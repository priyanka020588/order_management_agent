"""Flask server tests — OrderAgentSession is patched out."""

from unittest.mock import patch
import pytest
from server.order_agent_server import app, format_agent_response


@pytest.fixture()
def client():
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def _post_chat(client, prompt):
    """Shortcut: POST /api/chat with SESSION mocked."""
    return client.post("/api/chat", json={"prompt": prompt})


# --- /api/chat status codes ---

def test_valid_prompt_returns_200(client):
    with patch("server.order_agent_server.SESSION") as s:
        s.ask.return_value = "Booking 101 created."
        r = _post_chat(client, "Create a booking")

    d = r.get_json()
    assert r.status_code == 200 and d["ok"] and d["text"] == "Booking 101 created."
    assert "html" in d  # formatted version is always present


def test_empty_prompt_returns_400(client):
    with patch("server.order_agent_server.SESSION"):
        r = _post_chat(client, "")
    assert r.status_code == 400 and r.get_json()["ok"] is False


def test_agent_crash_returns_500(client):
    with patch("server.order_agent_server.SESSION") as s:
        s.ask.side_effect = RuntimeError("boom")
        r = _post_chat(client, "hi")
    assert r.status_code == 500 and "boom" in r.get_json()["error"]


def test_cursor_sdk_error_returns_502(client):
    from cursor_sdk import CursorAgentError
    with patch("server.order_agent_server.SESSION") as s:
        s.ask.side_effect = CursorAgentError(message="overloaded", is_retryable=True)
        r = _post_chat(client, "hi")
    assert r.status_code == 502


# --- Response formatting ---

def test_html_escapes_xss():
    assert "<script>" not in format_agent_response("<script>alert(1)</script>")


def test_booking_id_gets_css_class():
    assert 'class="order-id"' in format_agent_response("Booking ID: 123")
