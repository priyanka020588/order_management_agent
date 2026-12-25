#!/bin/bash
# Double-click to start the order-agent MCP server on streamable HTTP :5051.
# Stdio (Cursor / Claude Desktop spawn): MCP_TRANSPORT=stdio ./scripts/run_mcp_server.command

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
export MCP_TRANSPORT="${MCP_TRANSPORT:-streamable-http}"
export MCP_HOST="${MCP_HOST:-0.0.0.0}"
export MCP_PORT="${MCP_PORT:-5051}"

echo "Starting MCP server transport=${MCP_TRANSPORT} ${MCP_HOST}:${MCP_PORT}"
python -m order_agent.mcp_server "$@"
status=$?
pause_and_exit "$status"
