"""Shared fixtures — isolate tests from real credentials and services."""

import pytest


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Strip env vars that would cause real network calls."""
    for var in ("CURSOR_API_KEY", "BOOKER_BASE_URL", "BOOKER_USERNAME",
                "BOOKER_PASSWORD", "MCP_URL", "MCP_TRANSPORT"):
        monkeypatch.delenv(var, raising=False)
