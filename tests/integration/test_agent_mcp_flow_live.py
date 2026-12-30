"""Live create-booking via the deployed Flask POST /prompt (in-memory agent)."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx
import pytest

from server.order_agent_server import ROOT, load_env_file

DEFAULT_PROMPT_URL = "http://127.0.0.1:5050/prompt"
CREATE_PROMPT = (
    "Create a booking for Sam Lee, totalprice 150, deposit paid, "
    "checkin 2025-01-01, checkout 2025-01-05, additionalneeds Breakfast"
)
EXPECTED_BOOKING = {
    "firstname": "Sam",
    "lastname": "Lee",
    "totalprice": 150,
    "depositpaid": True,
    "checkin": "2025-01-01",
    "checkout": "2025-01-05",
    "additionalneeds": "Breakfast",
}
BOOKING_ID_RE = re.compile(
    r"(?:booking\s*ids?|bookingid|order\s*ids?)\D+(\d+)",
    re.IGNORECASE,
)


@pytest.fixture(autouse=True)
def clean_env():
    """Keep live credentials; overrides tests/conftest.py which strips CURSOR_API_KEY."""
    yield


def _prompt_url() -> str:
    return (
        os.environ.get("ORDER_AGENT_PROMPT_URL", DEFAULT_PROMPT_URL).strip()
        or DEFAULT_PROMPT_URL
    )


def _as_mapping(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        if "bookingid" in value or ("ok" in value and "data" in value):
            return value
        for nested in value.values():
            mapped = _as_mapping(nested)
            if mapped:
                return mapped
        return {}
    if isinstance(value, list):
        for item in value:
            mapped = _as_mapping(item)
            if mapped:
                return mapped
        return {}
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("{") or text.startswith("["):
            try:
                return _as_mapping(json.loads(text))
            except json.JSONDecodeError:
                return {}
    return {}


def _field_values(payload: Any) -> list[str]:
    values: list[str] = []
    if isinstance(payload, dict):
        for value in payload.values():
            values.extend(_field_values(value))
        return values
    if isinstance(payload, bool):
        return []
    if payload is None:
        return []
    text = str(payload).strip()
    return [text] if text else []


def test_live_sdk_create_order_against_restful_booker():
    load_env_file(ROOT / ".env")
    url = _prompt_url()
    try:
        response = httpx.post(url, json={"prompt": CREATE_PROMPT}, timeout=180.0)
    except httpx.RequestError as err:
        pytest.fail(
            f"Deployed Flask /prompt is not reachable at {url}: {err}. "
            "This test will not start a local server or a new agent."
        )

    if response.status_code == 404:
        pytest.fail(
            f"{url} returned 404. Rebuild/restart the deployed order-agent so POST /prompt is served."
        )
    if response.status_code != 200:
        pytest.fail(f"{url} returned HTTP {response.status_code}: {response.text[:500]}")

    body = response.json()
    assert body.get("ok") is True
    final = str(body.get("text") or "")

    parsed = _as_mapping(body)
    inner = parsed.get("data") if parsed is not None else None
    data: dict[str, Any] = inner if isinstance(inner, dict) else parsed or {}
    raw_booking = data.get("booking")
    booking: dict[str, Any] = raw_booking if isinstance(raw_booking, dict) else {}
    raw_dates = booking.get("bookingdates")
    dates: dict[str, Any] = raw_dates if isinstance(raw_dates, dict) else {}
    bookingid = data.get("bookingid")
    if bookingid is None:
        match = BOOKING_ID_RE.search(final)
        bookingid = match.group(1) if match else None
    print(f"live_bookingid={bookingid}")

    assert bookingid is not None
    assert str(bookingid) in final
    for value in _field_values(booking):
        assert value in final
    assert EXPECTED_BOOKING["firstname"] in final
    assert EXPECTED_BOOKING["lastname"] in final
    assert str(EXPECTED_BOOKING["totalprice"]) in final
    assert EXPECTED_BOOKING["checkin"] in final
    assert EXPECTED_BOOKING["checkout"] in final
    assert EXPECTED_BOOKING["additionalneeds"] in final
    if booking:
        assert booking.get("firstname") == EXPECTED_BOOKING["firstname"]
        assert booking.get("lastname") == EXPECTED_BOOKING["lastname"]
        price = booking.get("totalprice")
        assert price is not None and int(price) == EXPECTED_BOOKING["totalprice"]
        assert booking.get("depositpaid") is EXPECTED_BOOKING["depositpaid"]
        assert dates.get("checkin") == EXPECTED_BOOKING["checkin"]
        assert dates.get("checkout") == EXPECTED_BOOKING["checkout"]
        assert booking.get("additionalneeds") == EXPECTED_BOOKING["additionalneeds"]
    else:
        assert "paid" in final.lower() or "true" in final.lower() or "yes" in final.lower()
