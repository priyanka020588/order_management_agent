#!/bin/bash
# Double-click this file in Finder to start the order agent in Terminal.

set -u

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT" || exit 1

pause_and_exit() {
  local code="${1:-0}"
  echo
  read -r -p "Press Enter to close..."
  exit "$code"
}

if [[ ! -f "$PROJECT_ROOT/.env" ]]; then
  echo "Missing .env file in the project root."
  echo "Copy config/.env.example to .env and paste your Grok Build API key:"
  echo "  CURSOR_API_KEY=your_key_here"
  pause_and_exit 1
fi

set -a
# shellcheck disable=SC1091
source "$PROJECT_ROOT/.env"
set +a

if [[ -z "${CURSOR_API_KEY:-}" || "${CURSOR_API_KEY}" == "your_key_here" ]]; then
  echo "CURSOR_API_KEY is not set."
  echo "Open .env in the project root and paste your Grok Build API key:"
  echo "  CURSOR_API_KEY=your_key_here"
  pause_and_exit 1
fi

if [[ ! -f "$PROJECT_ROOT/.venv/bin/activate" ]]; then
  echo "Missing virtual environment at $PROJECT_ROOT/.venv"
  echo "Create it, then install dependencies:"
  echo "  python3 -m venv .venv"
  echo "  source .venv/bin/activate"
  echo "  pip install -r requirements.txt"
  pause_and_exit 1
fi

# shellcheck disable=SC1091
source "$PROJECT_ROOT/.venv/bin/activate"

export PYTHONPATH="${PROJECT_ROOT}/src${PYTHONPATH:+:$PYTHONPATH}"
export MCP_URL="${MCP_URL:-http://127.0.0.1:5051/mcp}"
MCP_PORT="${MCP_PORT:-5051}"

mcp_port_open() {
  python -c "import socket; s=socket.socket(); s.settimeout(0.5); s.connect(('127.0.0.1', ${MCP_PORT})); s.close()" 2>/dev/null
}

if ! mcp_port_open; then
  echo "MCP server is not listening on 127.0.0.1:${MCP_PORT}."
  echo "Starting it in the background (streamable HTTP)..."
  MCP_TRANSPORT=streamable-http MCP_HOST=127.0.0.1 MCP_PORT="${MCP_PORT}" \
    python -m order_agent.mcp_server >/tmp/order-agent-mcp.log 2>&1 &
  MCP_PID=$!
  trap 'if [[ -n "${MCP_PID:-}" ]] && kill -0 "${MCP_PID}" 2>/dev/null; then kill "${MCP_PID}"; fi' EXIT
  for _ in $(seq 1 40); do
    if mcp_port_open; then
      break
    fi
    if ! kill -0 "${MCP_PID}" 2>/dev/null; then
      echo "MCP server exited before binding. Last log lines:"
      tail -n 20 /tmp/order-agent-mcp.log 2>/dev/null || true
      pause_and_exit 1
    fi
    sleep 0.25
  done
  if ! mcp_port_open; then
    echo "Timed out waiting for MCP on 127.0.0.1:${MCP_PORT}."
    echo "Or double-click scripts/run_mcp_server.command first."
    pause_and_exit 1
  fi
  echo "MCP server ready at ${MCP_URL}"
fi

python -m order_agent.order_agent
status=$?

pause_and_exit "$status"