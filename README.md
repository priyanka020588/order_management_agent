# Order agent (Restful Booker)

Python + Cursor SDK agent for Restful Booker bookings, with a Terminal CLI and optional local web UI.

## Layout

- `src/order_agent/` — agent package (`order_agent.py`, `booker_client.py`)
- `server/` — Flask API for the web UI
- `ui/` — static frontend (`order_agent_ui.html`)
- `config/` — `/.env.example` template
- `scripts/` — `run_order_agent.command` macOS launcher
- `tests/` — test placeholder
- `visualizations/` — architecture HTML diagrams

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/.env.example .env   # set CURSOR_API_KEY
```

## Run

**Terminal (macOS):** double-click `scripts/run_order_agent.command`, or:

```bash
export PYTHONPATH=src
python -m order_agent.order_agent
```

**Web UI:**

```bash
export PYTHONPATH=src
python server/order_agent_server.py
```

Open http://127.0.0.1:5050