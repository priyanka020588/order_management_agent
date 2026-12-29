"""Playwright E2E: create a booking through the Order Agent UI (real chain)."""

from tests.e2e.pages.order_screen import OrderScreen

CREATE_PROMPT = (
    "Create a booking for Sam Lee, totalprice 150, deposit paid, "
    "checkin 2025-01-01, checkout 2025-01-05, additionalneeds Breakfast"
)


def test_create_booking_through_ui(live_app, browser_page):
    """Open the UI, submit a create-booking request, and see a real confirmation."""
    screen = OrderScreen(browser_page)
    screen.open(live_app)
    screen.fill_order_details(CREATE_PROMPT)
    screen.submit_order()
    confirmation = screen.wait_for_confirmation(timeout_ms=180_000)

    assert browser_page.locator(".turn.agent .error").count() == 0
    assert "Sam" in confirmation or "Lee" in confirmation
    assert any(ch.isdigit() for ch in confirmation)
