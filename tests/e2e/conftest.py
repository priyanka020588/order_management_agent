"""E2E fixtures — live Flask app; real agent, MCP, and Booker (no stand-ins)."""

from __future__ import annotations

import os
import shutil
import subprocess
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


def _export_playable_video(video, dest_webm: Path) -> Path | None:
    """Wait for Playwright to flush WebM, then transcode VP8 to H.264 MP4.

    Playwright 1.49 records VP8 WebM. That file is valid, but Safari/QuickTime
    (and some Chrome previews) will not play it. H.264 MP4 plays in standard browsers.
    """
    if video is None:
        return None
    dest_webm.parent.mkdir(parents=True, exist_ok=True)
    video.save_as(str(dest_webm))
    dest_mp4 = dest_webm.with_suffix(".mp4")
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return dest_webm if dest_webm.is_file() else None
    result = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(dest_webm),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(dest_mp4),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"ffmpeg mp4 transcode failed: {result.stderr[-500:]}")
        return dest_webm if dest_webm.is_file() else None
    return dest_mp4 if dest_mp4.is_file() else dest_webm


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
    video = page.video
    try:
        yield page
    finally:
        try:
            page.close()
        except Exception:
            pass
        try:
            # Context close finalizes the WebM (duration/cues). Must happen
            # before save_as/path, and before browser/playwright shutdown.
            context.close()
        except Exception:
            pass
        try:
            _export_playable_video(video, VIDEO_DIR / "e2e-create-booking.webm")
        except Exception as exc:
            print(f"video export failed: {exc}")
        try:
            browser.close()
        except Exception:
            pass
        try:
            playwright.stop()
        except Exception:
            pass
