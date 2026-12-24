#!/bin/bash
# Double-click to start the order-agent MCP server over stdio.
# For HTTP: MCP_TRANSPORT=streamable-http MCP_PORT=5051 ./scripts/run_mcp_server.command

set -u

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT" || exit 1

pause_and_exit() {
  local code="${1:-0}"
  echo
  read -r -p "Press Enter to close..."
  exit "$code"
}

if [[ -f "$PROJECT_ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$PROJECT_ROOT/.env"
  set +a
fi

if [[ ! -f "$PROJECT_ROOT/.venv/bin/activate" ]]; then
  echo "Missing virtual environment at $PROJECT_ROOT/.venv"
  echo "  python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
  pause_and_exit 1
fi

# shellcheck disable=SC1091
source "$PROJECT_ROOT/.venv/bin/activate"

export PYTHONPATH="${PROJECT_ROOT}/src${PYTHONPATH:+:$PYTHONPATH}"
python -m order_agent.mcp_server "$@"
status=$?
pause_and_exit "$status"
