# Order agent (Restful Booker)

Python + Cursor SDK agent for Restful Booker bookings, with a Terminal CLI and optional local web UI.

## Layout

- `src/order_agent/` — agent package (`order_agent.py`, `booker_client.py`, `mcp_server.py`)
- `server/` — Flask API for the web UI
- `ui/` — static frontend (`order_agent_ui.html`)
- `config/` — `/.env.example` template
- `scripts/` — `run_order_agent.command` macOS launcher
- `tests/` — pytest unit tests (see [TEST_PLAN.md](TEST_PLAN.md))
- `visualizations/` — architecture HTML diagrams

## Architecture

Two facades, one `BookerClient`. Flask never goes through MCP. MCP never goes through Flask.

![Order-agent architecture](visualizations/architecture.png)

- **UI path (no MCP):** Browser → Flask `:5050` → Cursor SDK agent → `BookerClient` → Restful Booker.
- **MCP path (no Flask):** Claude/Cursor → `http://127.0.0.1:5051/mcp`. ChatGPT → ngrok public HTTPS `/mcp` → local `:5051`. Both reuse the same tools + `BookerClient`.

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

**MCP server (Claude / Cursor tools, no UI):**

List tools:

```bash
export PYTHONPATH=src
python -m order_agent.mcp_server --list-tools
```

stdio (Cursor / Claude Desktop spawn this process):

```bash
export PYTHONPATH=src
python -m order_agent.mcp_server
```

Streamable HTTP on port 5051 (does not replace Flask on 5050):

```bash
export PYTHONPATH=src
export MCP_TRANSPORT=streamable-http
export MCP_HOST=0.0.0.0
export MCP_PORT=5051
python -m order_agent.mcp_server
```

Docker MCP alongside the existing UI container:

```bash
docker compose up -d mcp
```

Flask and MCP share the `order-agent` image (`order-agent:latest` by default). To keep a version of a build, tag it with the short git SHA:

```bash
IMAGE_TAG=$(git rev-parse --short HEAD) docker compose up -d --build flask mcp
```

MCP endpoint: `http://127.0.0.1:5051/mcp`. Flask stays at `http://127.0.0.1:5050`.

Public MCP (ChatGPT): add `NGROK_AUTHTOKEN` to `.env`, then `docker compose up -d`. The free ngrok hostname is stable (`https://<assigned>.ngrok-free.dev/mcp`); see `docker compose logs -f tunnel`.

## Unit Tests

There are 26 tests across 4 files. About 60% of the code is covered today.

To run them:

```bash
PYTHONPATH=src:. python3 -m pytest tests/ -v
```

How we fake outside systems, how we measure coverage, and what is still untested — see [TEST_PLAN.md](TEST_PLAN.md).

## Jenkins CI

Jenkins is part of the monitoring stack (`docker-compose.monitoring.yml`). That file only runs Prometheus, Loki, Promtail, cAdvisor, Grafana, and Jenkins. It does not build or start flask/mcp.

```bash
docker compose -f docker-compose.monitoring.yml up -d
```

UI: http://127.0.0.1:8090 — job **order-agent-ci** (`/job/order-agent-ci/`).

The job is Pipeline from SCM: Git `https://github.com/priyanka020588/order_management_agent.git`, branch `*/master`, script path `Jenkinsfile`. On `master` it checks out that repo, builds and tags `order-agent:$(git rev-parse --short HEAD)` with `docker compose -f docker-compose.yml build flask mcp`, tests, and verifies the image. No deploy stage.

```bash
docker exec order-agent-jenkins cat /var/jenkins_home/secrets/initialAdminPassword
```

Webhook secret (Jenkins credential id `github-webhook-secret`):

```bash
docker exec order-agent-jenkins cat /var/jenkins_home/secrets/github-webhook-secret.txt
```

### GitHub webhook

GitHub cannot deliver to `127.0.0.1`. For a reachable URL, tunnel Jenkins (`ngrok http 8090`) and use that host. Local payload URL for same-machine tests:

| Field | Value |
| --- | --- |
| Payload URL | `http://127.0.0.1:8090/github-webhook/` (trailing slash required) |
| Content type | `application/json` |
| Secret | Jenkins credential `github-webhook-secret` |
| Events | **Pushes** and **Pull requests** |