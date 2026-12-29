"""Page object for the Order Agent booking screen."""

from __future__ import annotations

from playwright.sync_api import Locator, Page


class OrderScreen:
    """Order Agent home: prompt form, submit, and agent confirmation."""

    def __init__(self, page: Page) -> None:
        self.page = page
        self.prompt: Locator = page.locator("#prompt")
        self.submit: Locator = page.locator("#submit")
        self.results: Locator = page.locator("#results")
        self.agent_turn: Locator = page.locator(".turn.agent")
        self.order_id: Locator = page.locator(".turn.agent .order-id")

    def open(self, base_url: str) -> None:
        self.page.goto(base_url, wait_until="domcontentloaded")
        self.prompt.wait_for()

    def fill_order_details(self, details: str) -> None:
        self.prompt.fill(details)

    def submit_order(self) -> None:
        self.submit.click()

    def wait_for_confirmation(self, timeout_ms: int = 180_000) -> str:
        self.agent_turn.wait_for(state="visible", timeout=timeout_ms)
        self.submit.wait_for(state="visible", timeout=timeout_ms)
        return self.agent_turn.inner_text()
