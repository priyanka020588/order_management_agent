"""E2E fixtures — live Flask app; real agent, MCP, and Booker (no stand-ins)."""

from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from server.order_agent_server import ROOT, SESSION, app, load_env_file

E2E_DIR = Path(__file__).resolve().parent


@pytest.fixture(autouse=True)
def clean_env():
    """Keep live credentials; overrides tests/conftest.py which strips CURSOR_API_KEY."""
    yield

VIDEO_DIR = E2E_DIR / "videos"
HTML_REPORT = E2E_DIR / "playwright-report" / "index.html"


def pytest_addoption(parser):
    parser.addoption(
        "--headed",
        action="store_true",
        default=False,
        help="Run Playwright E2E in a visible browser (default is headless).",
    )


def pytest_configure(config):
    """Always write a self-contained pytest-html report next to the E2E suite."""
    HTML_REPORT.parent.mkdir(parents=True, exist_ok=True)
    if getattr(config.option, "htmlpath", None) in (None, False):
        config.option.htmlpath = str(HTML_REPORT)
    if hasattr(config.option, "self_contained_html"):
        config.option.self_contained_html = True


def _headed(request) -> bool:
    env = os.environ.get("HEADED", os.environ.get("E2E_HEADED", "")).strip().lower()
    return bool(request.config.getoption("--headed")) or env in {"1", "true", "yes"}


@pytest.fixture()
def live_app():
    """Serve the real Flask app with a real Cursor agent session."""
    load_env_file(ROOT / ".env")
    api_key = os.environ.get("CURSOR_API_KEY", "").strip()
    if not api_key:
        pytest.fail(
            "CURSOR_API_KEY is missing. Set it in the environment or project .env; "
            "this E2E run will not fall back to a fake agent."
        )
    SESSION._include_instructions = True
    SESSION.start()
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    SESSION.close()
    SESSION._include_instructions = True


@pytest.fixture()
def browser_page(request):
    from playwright.sync_api import sync_playwright

    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    playwright = sync_playwright().start()
    headed = _headed(request)
    browser = playwright.chromium.launch(headless=not headed, slow_mo=250 if headed else 0)
    context = browser.new_context(
        record_video_dir=str(VIDEO_DIR),
        record_video_size={"width": 1280, "height": 720},
        viewport={"width": 1280, "height": 720},
    )
    page = context.new_page()
    yield page
    page.close()
    context.close()
    browser.close()
    playwright.stop()
