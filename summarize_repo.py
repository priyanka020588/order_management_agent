#!/usr/bin/env python3
"""Ask a local agent to summarize this repo and print only the final answer."""

from __future__ import annotations

import os
import sys

from cursor_sdk import Agent, CursorAgentError, LocalAgentOptions


def main() -> int:
    api_key = os.environ.get("CURSOR_API_KEY", "").strip()
    if not api_key:
        print("Set CURSOR_API_KEY before running this script.", file=sys.stderr)
        return 1

    try:
        with Agent.create(
            api_key=api_key,
            model="grok-4.7",
            local=LocalAgentOptions(cwd=os.getcwd()),
        ) as agent:
            run = agent.send("How are you doing?")
            # The agent still reads files, thinks, and uses tools.
            # wait() blocks until that work finishes and returns the final text.
            result = run.wait()
    except CursorAgentError as err:
        print(
            f"startup failed: {err.message}, retryable={err.is_retryable}",
            file=sys.stderr,
        )
        return 1

    if result.status == "error":
        print(f"run failed: {result.id}", file=sys.stderr)
        return 2
    if result.status != "finished":
        print(f"run ended with status {result.status}: {result.id}", file=sys.stderr)
        return 2

    print(result.result or "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
