"""Order agent tests — Cursor SDK is fully mocked (no real LLM calls)."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from order_agent import order_agent as agent_mod


def _agent(status="finished", text="OK"):
    """Mock Agent whose send().wait() returns a canned result."""
    a = MagicMock()
    a.send.return_value.wait.return_value = SimpleNamespace(
        status=status, result=text, id="r1")
    return a


# --- Prompt construction ---

def test_first_turn_prepends_instructions():
    a = _agent()
    agent_mod.run_turn(a, "List orders", include_instructions=True)
    assert agent_mod.INSTRUCTIONS in a.send.call_args[0][0]


def test_followup_omits_instructions():
    a = _agent()
    agent_mod.run_turn(a, "Get order 5", include_instructions=False)
    assert agent_mod.INSTRUCTIONS not in a.send.call_args[0][0]


# --- Error handling ---

def test_error_status_returns_exit_code_2(capsys):
    code = agent_mod.run_turn(_agent(status="error"), "x", False)
    assert code == 2 and "run failed" in capsys.readouterr().err


def test_missing_api_key_exits_1(monkeypatch, capsys):
    monkeypatch.delenv("CURSOR_API_KEY", raising=False)
    assert agent_mod.main() == 1
    assert "CURSOR_API_KEY" in capsys.readouterr().err
