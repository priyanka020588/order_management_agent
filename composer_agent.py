#!/usr/bin/env python3
"""Local Cursor agent using composer-2.5. Multi-turn chat; prints final text per turn."""

from __future__ import annotations

import os
import sys

from cursor_sdk import Agent, CursorAgentError, LocalAgentOptions

MODEL = "composer-2.5"


def main() -> int:
    api_key = os.environ.get("CURSOR_API_KEY", "").strip()
    if not api_key:
        print("Set CURSOR_API_KEY before running this script.", file=sys.stderr)
        return 1

    try:
        with Agent.create(
            api_key=api_key,
            model=MODEL,
            local=LocalAgentOptions(cwd=os.getcwd()),
        ) as agent:
            print("Type a message and press Enter. Type exit or quit to leave.", file=sys.stderr)
            while True:
                try:
                    line = input("> ").strip()
                except EOFError:
                    break
                if not line:
                    continue
                if line.lower() in ("exit", "quit"):
                    break

                result = agent.send(line).wait()
                if result.status == "error":
                    print(f"run failed: {result.id}", file=sys.stderr)
                    continue
                if result.status != "finished":
                    print(
                        f"run ended with status {result.status}: {result.id}",
                        file=sys.stderr,
                    )
                    continue

                print(result.result or "")
    except CursorAgentError as err:
        print(
            f"startup failed: {err.message}, retryable={err.is_retryable}",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())