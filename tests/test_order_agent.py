"""Order agent tests — Cursor SDK is fully mocked (no real LLM calls)."""

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock
from order_agent import order_agent as agent_mod


def _usage(**overrides):
    fields = dict(
        input_tokens=12,
        output_tokens=4,
        cache_read_tokens=8,
        cache_write_tokens=0,
        reasoning_tokens=1,
        total_tokens=16,
    )
    fields.update(overrides)
    return SimpleNamespace(**fields)


def _agent(status="finished", text="OK", *, messages=None, usage=None, model_id="composer-2.5"):
    """Mock Agent whose send() returns a run with messages() and wait()."""
    model = SimpleNamespace(id=model_id, params=())
    run = MagicMock()
    run.id = "r1"
    run.agent_id = "a1"
    run.messages.return_value = list(messages or [])
    run.wait.return_value = SimpleNamespace(
        status=status,
        result=text,
        id="r1",
        agent_id="a1",
        model=model,
        usage=usage,
        duration_ms=42,
        request_id="req-1",
    )
    a = MagicMock()
    a.agent_id = "a1"
    a.model = model
    a.send.return_value = run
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


def test_run_turn_logs_model_and_token_usage(caplog):
    usage = _usage()
    messages = [
        SimpleNamespace(
            type="system",
            agent_id="a1",
            run_id="r1",
            model=SimpleNamespace(id="composer-2.5", params=()),
        ),
        SimpleNamespace(type="usage", agent_id="a1", run_id="r1", usage=usage),
    ]
    caplog.set_level(logging.INFO)
    agent_mod.run_turn(
        _agent(messages=messages, usage=usage),
        "List orders",
        include_instructions=False,
    )
    text = caplog.text
    assert "stage=llm_turn" in text
    assert "stage=llm_run" in text
    assert "model_id=" in text
    assert "input_tokens=12" in text
    assert "output_tokens=4" in text
    assert "cache_read_tokens=8" in text
    assert "cache_write_tokens=0" in text
