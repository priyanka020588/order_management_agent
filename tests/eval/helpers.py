"""POST to the running Flask /prompt agent and build DeepEval cases."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx
import pytest
from cursor_sdk import Agent, AgentOptions, LocalAgentOptions
from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase, ToolCall

from server.order_agent_server import ROOT, load_env_file

JUDGE_MODEL = "sonnet-5"

PROMPT_URL = os.environ.get("ORDER_AGENT_PROMPT_URL", "http://127.0.0.1:5050/prompt").strip() or (
    "http://127.0.0.1:5050/prompt"
)
CREATE_PROMPT = (
    "Create a booking for Sam Lee, totalprice 150, deposit paid, "
    "checkin 2025-01-01, checkout 2025-01-05, additionalneeds Breakfast"
)
EXPECTED_FIELDS = {
    "firstname": "Sam",
    "lastname": "Lee",
    "totalprice": "150",
    "checkin": "2025-01-01",
    "checkout": "2025-01-05",
    "additionalneeds": "Breakfast",
}
BOOKING_ID_RE = re.compile(r"(?:booking\s*ids?|bookingid|order\s*ids?)\D+(\d+)", re.I)


def post_prompt(prompt: str) -> dict[str, Any]:
    """POST JSON {prompt} to the deployed Flask agent. No Agent.create."""
    try:
        response = httpx.post(PROMPT_URL, json={"prompt": prompt}, timeout=180.0)
    except httpx.RequestError as err:
        pytest.fail(
            f"Deployed Flask /prompt is not reachable at {PROMPT_URL}: {err}. "
            "This eval will not start a local server or a new agent."
        )
    if response.status_code == 404:
        pytest.fail(
            f"{PROMPT_URL} returned 404. Rebuild/restart order-agent so POST /prompt is served."
        )
    if response.status_code != 200:
        pytest.fail(f"{PROMPT_URL} returned HTTP {response.status_code}: {response.text[:500]}")
    body = response.json()
    if not body.get("ok"):
        pytest.fail(f"/prompt error: {body.get('error')}")
    tools = body.get("tools") if isinstance(body.get("tools"), list) else []
    return {"text": str(body.get("text") or ""), "tools": tools, "body": body}


def tool_json_context(output: Any) -> list[str]:
    return [json.dumps(output, default=str) if not isinstance(output, str) else output]


def case_from_payload(prompt: str, payload: dict[str, Any], expected: list[ToolCall]) -> LLMTestCase:
    tools_called: list[ToolCall] = []
    retrieval: list[str] = []
    for tool in payload["tools"]:
        name = str(tool.get("name") or "")
        args = tool.get("args") if isinstance(tool.get("args"), dict) else {}
        output = tool.get("output")
        tools_called.append(ToolCall(name=name, input_parameters=args, output=output))
        retrieval.extend(tool_json_context(output))
    return LLMTestCase(
        input=prompt,
        actual_output=payload["text"],
        tools_called=tools_called,
        expected_tools=expected,
        retrieval_context=retrieval,
    )


def build_live_case(prompt: str, expected: list[ToolCall]) -> LLMTestCase:
    return case_from_payload(prompt, post_prompt(prompt), expected)


def key_fields(text: str) -> dict[str, str]:
    """Guest/date/price fields from agent text. Booking IDs differ across live creates."""
    fields = {name: value for name, value in EXPECTED_FIELDS.items() if value in text}
    match = BOOKING_ID_RE.search(text)
    if match:
        fields["bookingid"] = match.group(1)
    return fields


class CursorSdkJudge(DeepEvalBaseLLM):
    """DeepEval judge that scores via Cursor SDK model sonnet-5."""

    def __init__(self) -> None:
        super().__init__(JUDGE_MODEL)

    def load_model(self, *args: Any, **kwargs: Any) -> CursorSdkJudge:
        return self

    def get_model_name(self, *args: Any, **kwargs: Any) -> str:
        return JUDGE_MODEL

    def generate(self, prompt: str, schema: Any = None, **kwargs: Any) -> Any:
        text = self._complete(prompt, schema)
        if schema is None:
            return text
        return self._parse_schema(text, schema)

    async def a_generate(self, prompt: str, schema: Any = None, **kwargs: Any) -> Any:
        return self.generate(prompt, schema=schema, **kwargs)

    def _complete(self, prompt: Any, schema: Any) -> str:
        load_env_file(ROOT / ".env")
        api_key = os.environ.get("CURSOR_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("CURSOR_API_KEY is required for the Sonnet 5 DeepEval judge.")
        user = prompt if isinstance(prompt, str) else json.dumps(prompt, default=str)
        if schema is not None:
            user += (
                "\n\nRespond with JSON only that matches this schema:\n"
                + json.dumps(schema.model_json_schema())
            )
        result = Agent.prompt(
            user,
            AgentOptions(
                api_key=api_key,
                model=JUDGE_MODEL,
                local=LocalAgentOptions(cwd=str(ROOT)),
            ),
        )
        if result.status != "finished":
            raise RuntimeError(f"Sonnet 5 judge ended status={result.status} id={result.id}")
        return result.result or ""

    def _parse_schema(self, text: str, schema: Any) -> Any:
        raw = text.strip()
        if "```" in raw:
            chunk = raw.split("```", 2)[1]
            raw = chunk[4:] if chunk.startswith("json") else chunk
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end < start:
            start = raw.find("[")
            end = raw.rfind("]")
        if start < 0 or end < start:
            raise ValueError(f"Sonnet 5 judge did not return JSON: {text[:400]}")
        data = json.loads(raw[start : end + 1])
        return schema.model_validate(data)
