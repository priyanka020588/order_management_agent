"""Eval fixtures — live Flask /prompt; keep credentials for the Sonnet 5 judge.

DeepEval only persists reports when `DEEPEVAL=1` (the `deepeval test run` CLI
sets this). Plain `pytest` would otherwise skip plugin wrap-up, leave
`save_to_disk` false, and never write `.deepeval/` JSON/HTML.

Reports are named with the `deepeval_locust` family so Grafana can group
DeepEval eval cases and Locust load rows by the same `difficulty` label.
"""

from __future__ import annotations

import json
import os
import time

import pytest
from deepeval.evaluate.console_report import EvaluationConsoleReport
from deepeval.evaluate.types import TestResult
from deepeval.test_run import global_test_run_manager

from server.order_agent_server import ROOT, load_env_file

from .helpers import (
    DIFFICULTIES,
    FRAMEWORK_DEEPEVAL,
    FRAMEWORK_LOCUST,
    REPORT_FAMILY,
    parse_difficulty,
)

load_env_file(ROOT / ".env")

REPORT_DIR = ROOT / ".deepeval"
os.environ["DEEPEVAL"] = "1"
os.environ["DEEPEVAL_RESULTS_FOLDER"] = str(REPORT_DIR)
REPORT_DIR.mkdir(parents=True, exist_ok=True)
_SESSION_STARTED = time.perf_counter()
_PYTEST_BY_DIFFICULTY: list[dict[str, str]] = []
EVALUATION_NAME = f"order_agent_eval_{REPORT_FAMILY}"


@pytest.fixture(autouse=True)
def clean_env():
    """Keep live credentials; overrides tests/conftest.py which strips CURSOR_API_KEY."""
    yield


def pytest_addoption(parser):
    parser.addoption(
        "--eval-difficulty",
        action="store",
        default=os.environ.get("EVAL_DIFFICULTY", "all"),
        help="Filter eval tests by difficulty: all, easy, medium, hard",
    )


def pytest_collection_modifyitems(config, items):
    wanted = str(config.getoption("--eval-difficulty") or "all").strip().lower()
    if wanted == "all":
        return
    if wanted not in DIFFICULTIES:
        raise pytest.UsageError(
            f"--eval-difficulty must be one of all/{'/'.join(DIFFICULTIES)}, got {wanted!r}"
        )
    skip = pytest.mark.skip(reason=f"difficulty != {wanted}")
    for item in items:
        mark = item.get_closest_marker("difficulty")
        level = str(mark.args[0]) if mark and mark.args else None
        if level != wanted:
            item.add_marker(skip)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call":
        return
    mark = item.get_closest_marker("difficulty")
    level = str(mark.args[0]) if mark and mark.args else parse_difficulty(item.name) or "easy"
    _PYTEST_BY_DIFFICULTY.append(
        {
            "name": item.name,
            "difficulty": level,
            "framework": FRAMEWORK_DEEPEVAL,
            "report_family": REPORT_FAMILY,
            "outcome": report.outcome,
        }
    )


def _results_from_run(test_run) -> list[TestResult]:
    results: list[TestResult] = []
    for index, case in enumerate(test_run.test_cases or []):
        metrics = case.metrics_data
        results.append(
            TestResult(
                name=case.name,
                success=bool(case.success),
                metrics_data=list(metrics) if metrics else None,
                conversational=False,
                index=index,
                input=case.input,
                actual_output=case.actual_output,
                expected_output=case.expected_output,
                context=case.context,
                retrieval_context=case.retrieval_context,
            )
        )
    return results


def _emit_trace_line(row: dict[str, str]) -> None:
    """logfmt TRACE line Promtail/Loki can scrape; Grafana filters difficulty/framework."""
    parts = [
        "[TRACE] stage=eval_report",
        "trace_id=-",
        f"framework={row['framework']}",
        f"difficulty={row['difficulty']}",
        f"report_family={row['report_family']}",
        f'name="{row["name"]}"',
        f"success={row.get('success', row.get('outcome', ''))}",
    ]
    print(" ".join(parts))


def _write_difficulty_sidecar(results: list[TestResult]) -> None:
    grouped: dict[str, list[dict[str, object]]] = {level: [] for level in DIFFICULTIES}
    for result in results:
        level = parse_difficulty(result.name) or "easy"
        grouped[level].append(
            {
                "name": result.name,
                "success": bool(result.success),
                "framework": FRAMEWORK_DEEPEVAL,
            }
        )
    for row in _PYTEST_BY_DIFFICULTY:
        grouped.setdefault(row["difficulty"], [])
        pytest_name = row["name"]
        needle = pytest_name.removeprefix("test_")
        already = any(
            needle in str(item.get("name") or "") or pytest_name in str(item.get("name") or "")
            for item in grouped[row["difficulty"]]
        )
        if already:
            continue
        grouped[row["difficulty"]].append(
            {
                "name": f"{REPORT_FAMILY}[{row['difficulty']}] {pytest_name}",
                "success": row["outcome"] == "passed",
                "framework": row["framework"],
                "pytest_outcome": row["outcome"],
            }
        )

    payload = {
        "report_family": REPORT_FAMILY,
        "frameworks": [FRAMEWORK_DEEPEVAL, FRAMEWORK_LOCUST],
        "evaluation_name": EVALUATION_NAME,
        "by_difficulty": grouped,
    }
    path = REPORT_DIR / f"{REPORT_FAMILY}_by_difficulty.json"
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    for level, rows in grouped.items():
        for row in rows:
            _emit_trace_line(
                {
                    "framework": str(row.get("framework") or FRAMEWORK_DEEPEVAL),
                    "difficulty": level,
                    "report_family": REPORT_FAMILY,
                    "name": str(row["name"]),
                    "success": "true" if row.get("success") else "false",
                }
            )


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    """`assert_test` never wraps up; `deepeval test run` normally does this."""
    test_run = global_test_run_manager.test_run
    if test_run is None:
        if _PYTEST_BY_DIFFICULTY:
            _write_difficulty_sidecar([])
        return
    if not test_run.test_cases and not test_run.conversational_test_cases:
        if _PYTEST_BY_DIFFICULTY:
            _write_difficulty_sidecar([])
        return

    global_test_run_manager.configure_local_store(results_folder=str(REPORT_DIR))
    global_test_run_manager.wrap_up_test_run(
        time.perf_counter() - _SESSION_STARTED,
        display_table=True,
    )

    results = _results_from_run(test_run)
    if results:
        EvaluationConsoleReport(results).export_to_html(
            output_dir=str(REPORT_DIR),
            evaluation_name=EVALUATION_NAME,
        )
        by_level: dict[str, list[TestResult]] = {level: [] for level in DIFFICULTIES}
        for result in results:
            level = parse_difficulty(result.name) or "easy"
            by_level[level].append(result)
        for level, bucket in by_level.items():
            if not bucket:
                continue
            level_dir = REPORT_DIR / level
            level_dir.mkdir(parents=True, exist_ok=True)
            EvaluationConsoleReport(bucket).export_to_html(
                output_dir=str(level_dir),
                evaluation_name=f"{EVALUATION_NAME}_{level}",
            )
    _write_difficulty_sidecar(results)
