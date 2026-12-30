"""Eval fixtures — live Flask /prompt; keep credentials for the Sonnet 5 judge.

DeepEval only persists reports when `DEEPEVAL=1` (the `deepeval test run` CLI
sets this). Plain `pytest` would otherwise skip plugin wrap-up, leave
`save_to_disk` false, and never write `.deepeval/` JSON/HTML.
"""

from __future__ import annotations

import os
import time

import pytest
from deepeval.evaluate.console_report import EvaluationConsoleReport
from deepeval.evaluate.types import TestResult
from deepeval.test_run import global_test_run_manager

from server.order_agent_server import ROOT, load_env_file

load_env_file(ROOT / ".env")

REPORT_DIR = ROOT / ".deepeval"
os.environ["DEEPEVAL"] = "1"
os.environ["DEEPEVAL_RESULTS_FOLDER"] = str(REPORT_DIR)
REPORT_DIR.mkdir(parents=True, exist_ok=True)
_SESSION_STARTED = time.perf_counter()


@pytest.fixture(autouse=True)
def clean_env():
    """Keep live credentials; overrides tests/conftest.py which strips CURSOR_API_KEY."""
    yield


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


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    """`assert_test` never wraps up; `deepeval test run` normally does this."""
    test_run = global_test_run_manager.test_run
    if test_run is None:
        return
    if not test_run.test_cases and not test_run.conversational_test_cases:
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
            evaluation_name="order_agent_eval",
        )
