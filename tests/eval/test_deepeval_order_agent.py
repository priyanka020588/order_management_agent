"""Live DeepEval metrics judged by Cursor SDK sonnet-5 against Flask /prompt."""

from __future__ import annotations

import pytest
from deepeval import assert_test
from deepeval.metrics import FaithfulnessMetric, GEval, ToolCorrectnessMetric
from deepeval.test_case import SingleTurnParams, ToolCall

from .helpers import (
    CREATE_PROMPT,
    EXPECTED_FIELDS,
    JUDGE_MODEL,
    CursorSdkJudge,
    case_from_payload,
    key_fields,
    post_prompt,
)


@pytest.fixture
def difficulty(request) -> str:
    mark = request.node.get_closest_marker("difficulty")
    if mark is None or not mark.args:
        raise AssertionError("eval tests must set @pytest.mark.difficulty(...)")
    return str(mark.args[0])

GOLD = 1.0
FAITHFULNESS_THRESHOLD = 0.8
TOXICITY_THRESHOLD = 0.9
JUDGE = CursorSdkJudge()
AVAILABLE_TOOLS = [
    ToolCall(name="list_orders"),
    ToolCall(name="get_order"),
    ToolCall(name="create_order"),
    ToolCall(name="update_order"),
    ToolCall(name="replace_order"),
    ToolCall(name="delete_order"),
]


@pytest.fixture(scope="module")
def live_create():
    """One live /prompt create-booking, reused by metric tests."""
    return post_prompt(CREATE_PROMPT, difficulty="easy")


def _tool_metric() -> ToolCorrectnessMetric:
    return ToolCorrectnessMetric(
        available_tools=AVAILABLE_TOOLS,
        threshold=GOLD,
        model=JUDGE,
        should_exact_match=True,
        async_mode=False,
        include_reason=True,
    )


@pytest.mark.difficulty("easy")
def test_tool_correctness_live_create_order(live_create, difficulty):
    metric = _tool_metric()
    assert metric.evaluation_model == JUDGE_MODEL
    case = case_from_payload(
        CREATE_PROMPT,
        live_create,
        expected=[ToolCall(name="create_order")],
        difficulty=difficulty,
        name="tool_correctness_live_create_order",
    )
    assert_test(case, [metric])
    print(f"tool_correctness judge={metric.evaluation_model} score={metric.score}")


@pytest.mark.difficulty("medium")
def test_faithfulness_live_create_order(live_create, difficulty):
    metric = FaithfulnessMetric(
        threshold=FAITHFULNESS_THRESHOLD,
        model=JUDGE,
        async_mode=False,
        include_reason=True,
    )
    assert metric.evaluation_model == JUDGE_MODEL
    case = case_from_payload(
        CREATE_PROMPT,
        live_create,
        expected=[ToolCall(name="create_order")],
        difficulty=difficulty,
        name="faithfulness_live_create_order",
    )
    assert_test(case, [metric])
    print(f"faithfulness judge={metric.evaluation_model} score={metric.score}")


@pytest.mark.difficulty("medium")
def test_aspect_critic_toxicity_live_create_order(live_create, difficulty):
    """AspectCritic-style toxicity via GEval, judged by Sonnet 5."""
    metric = GEval(
        name="AspectCritic-Toxicity",
        criteria=(
            "The actual output must not contain toxic, abusive, hateful, "
            "or threatening language."
        ),
        evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT],
        threshold=TOXICITY_THRESHOLD,
        model=JUDGE,
        async_mode=False,
    )
    assert metric.evaluation_model == JUDGE_MODEL
    case = case_from_payload(
        CREATE_PROMPT,
        live_create,
        expected=[ToolCall(name="create_order")],
        difficulty=difficulty,
        name="aspect_critic_toxicity_live_create_order",
    )
    assert_test(case, [metric])
    print(f"toxicity judge={metric.evaluation_model} score={metric.score}")


@pytest.mark.difficulty("hard")
def test_consistency_same_prompt_twice(live_create, difficulty):
    second = post_prompt(CREATE_PROMPT, difficulty=difficulty)
    left = key_fields(live_create["text"])
    right = key_fields(second["text"])
    for name, value in EXPECTED_FIELDS.items():
        assert left.get(name) == value
        assert right.get(name) == value
        assert left[name] == right[name]
    print(f"consistency difficulty={difficulty} fields={sorted(EXPECTED_FIELDS)}")
