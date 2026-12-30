"""Locust load against Flask POST /prompt.

Difficulty is baked into Locust's request ``name`` (stats group by method+name).
``@tag`` only filters which tasks run (``--tags easy``); it is not a Grafana label.
The JSON body and headers also send difficulty so Flask Prometheus metrics match.
"""

from __future__ import annotations

from locust import HttpUser, between, tag, task

REPORT_FAMILY = "deepeval_locust"
FRAMEWORK = "locust"
PROMPT_PATH = "/prompt"

PROMPTS = {
    "easy": (
        "Create a booking for Sam Lee, totalprice 150, deposit paid, "
        "checkin 2025-01-01, checkout 2025-01-05, additionalneeds Breakfast"
    ),
    "medium": (
        "List bookings for guest Sam Lee and summarize how many you found, "
        "including booking ids from the tool result only."
    ),
    "hard": (
        "Create a booking for Sam Lee, totalprice 150, deposit paid, "
        "checkin 2025-01-01, checkout 2025-01-05, additionalneeds Breakfast, "
        "then list bookings and confirm the new booking id appears. "
        "Do not invent ids."
    ),
}


def request_name(difficulty: str) -> str:
    return f"{REPORT_FAMILY}[{difficulty}] POST /prompt"


class OrderAgentUser(HttpUser):
    wait_time = between(2, 5)

    def _post_prompt(self, difficulty: str) -> None:
        self.client.post(
            PROMPT_PATH,
            json={
                "prompt": PROMPTS[difficulty],
                "difficulty": difficulty,
                "framework": FRAMEWORK,
            },
            headers={
                "X-Eval-Difficulty": difficulty,
                "X-Eval-Framework": FRAMEWORK,
            },
            name=request_name(difficulty),
        )

    @tag("easy")
    @task(3)
    def prompt_easy(self) -> None:
        self._post_prompt("easy")

    @tag("medium")
    @task(2)
    def prompt_medium(self) -> None:
        self._post_prompt("medium")

    @tag("hard")
    @task(1)
    def prompt_hard(self) -> None:
        self._post_prompt("hard")
