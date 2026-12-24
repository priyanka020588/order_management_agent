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

python -m order_agent.order_agent
status=$?

pause_and_exit "$status"