# Test Plan — Order Agent SDK

## Testing Phases

![Testing Phases Pipeline](test-phases.png)

```
┌─────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐     ┌─────────────────────┐
│  UNIT TESTING   │     │ INTEGRATION TESTING  │     │  END-TO-END TESTING │     │  AGENT EVALUATION   │     │ PERFORMANCE TESTING │
│                 │────▶│                     │────▶│                     │────▶│                     │────▶│                     │
│ Isolate & verify│     │ Validate service    │     │  Full workflow      │     │  Assess agent       │     │  Load & reliability │
│   components    │     │   interactions      │     │    validation       │     │    reasoning        │     │      checks         │
└─────────────────┘     └─────────────────────┘     └─────────────────────┘     └─────────────────────┘     └─────────────────────┘
        [1]                      [2]                         [3]                        [4]                         [5]
```

## Phase Descriptions

- **Unit Testing** — Check each module on its own (order agent logic, MCP tool handlers, Flask routes, Booker client methods). Outside systems are faked.
- **Integration Testing** — Check that connected services work together: agent and MCP server, Flask server and database, Booker client and external APIs, and Jenkins pipeline stages.
- **End-to-End Testing** — Run a full order from the Booker client through the agent, MCP server, and Flask server. Confirm the final state in a Docker Compose environment.
- **Agent Evaluation Testing** — Score the order agent's reasoning, tool choice, and answers against a set of known scenarios.
- **Non-Functional / Performance Testing** — Measure speed, load, resource use, and stability under both normal and peak traffic.

---

## **Unit Testing at a Glance**

![Unit Testing at a Glance — Mock → Test → Measure → Gate](./test-phases.png)

> **The unit-testing story in one look:** The mock layer fakes every outside system → test files assert on top of those fakes → coverage measures how much code was touched → the CI pipeline gates every push.

- **Mock Layer** — `patch()`, `patch.object()`, `MockTransport`, and `MagicMock` fake all outside calls. No real network, language model, or database.
- **Test Files** — 26 tests across 4 files: booker client (4), MCP server (12), order agent (4), Flask server (6). All plain functions with clear names.
- **Coverage** — 60% overall, measured with branch coverage via `pytest-cov`. `operations.py` is at 94%. The MCP server is at 52%.
- **CI Pipeline** — Jenkins runs the tests in Docker. A coverage floor can fail the build. Branch coverage is required.

---

## Unit Testing — Detail

There are 26 pytest unit tests in `tests/`, across 4 files. They all pass. After a readability pass we dropped test classes. They are now plain functions with descriptive names. What they assert did not change.

### How to run the tests

```bash
PYTHONPATH=src:. python3 -m pytest tests/ -v
```

### Test files and what they cover

| File | Tests | What it covers |
| --- | --- | --- |
| `test_booker_client.py` | 4 | HTTP result parsing, auth gating, timeout propagation |
| `test_mcp_server.py` | 12 | Operations validation + MCP tool layer dispatch, get_client lifecycle |
| `test_order_agent.py` | 4 | Prompt construction (instructions on/off), error routing, missing API key |
| `test_server.py` | 6 | Flask `/api/chat` status codes (200/400/500/502), XSS escaping, booking ID highlighting |

### Mocking approach

We fake outside systems in three ways:

**1. `patch()` — replace a whole function or class with a MagicMock:**

Use this when you need to fake a module-level object (for example the global `SESSION`):

```python
from unittest.mock import patch

with patch("server.order_agent_server.SESSION") as mock_session:
    mock_session.ask.return_value = "Booking 101 created."
    resp = client.post("/api/chat", json={"prompt": "Create a booking"})
```

**2. `patch.object()` — replace one attribute on a module or instance:**

Use this when you only need to swap one function, not the whole module:

```python
from unittest.mock import patch
from order_agent import mcp_server

with patch.object(mcp_server, "get_client", return_value=mock_booker):
    result = mcp_server.list_orders(firstname="Alice")
```

**3. Inject a fake in the constructor — dependency injection:**

If the class already accepts its dependency, pass the fake in. We used httpx `MockTransport` this way:

```python
c = BookerClient(base_url="http://test", username="u", password="p")
c._http = httpx.Client(base_url="http://test",
    transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b"[]")))
result = c.list_bookings()
```

In the operations tests we pass a `MagicMock()` straight in as the client:

```python
client = MagicMock()
client.patch_booking.return_value = {"ok": True, "status": 200, "data": {}}
operations.update_order(client, {"booking_id": 10, "firstname": "New"})
client.patch_booking.assert_called_once()
```

---

## Code Coverage

### How to measure coverage

Use the `pytest-cov` plugin:

```bash
PYTHONPATH=src:. python3 -m pytest tests/ \
    --cov=order_agent --cov=server \
    --cov-branch \
    --cov-report=term-missing
```

### Line coverage vs Branch coverage

**Line coverage** counts how many lines ran during tests. **Branch coverage** also checks that every if/else was taken both ways (true and false). If the code is `if x: do_a() else: do_b()` and tests only use `x=True`, line coverage can look fine while branch coverage shows the `else` path was never tested. Branch coverage is the more honest metric.

### Current coverage — 60% overall (617 statements, 221 missed)

| File | Stmts | Miss | Branch | BrPart | Cover | Main uncovered areas |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `operations.py` | 71 | 6 | 24 | 0 | **94%** | `replace_order`, `delete_order` paths |
| `logging_config.py` | 124 | 37 | 46 | 11 | **67%** | Token inspection, body redaction, header redaction helpers |
| `order_agent_server.py` | 126 | 46 | 24 | 2 | **56%** | Session start/close lifecycle, `load_env_file`, regex date/table formatters, `main()` |
| `mcp_server.py` | 104 | 43 | 34 | 9 | **52%** | `load_env_file`, `main()`, `setup_logging`, `print_tools`, update_order None-check branches |
| `booker_client.py` | 115 | 51 | 28 | 5 | **50%** | `get_booking`, `create_booking`, `replace_booking`, `delete_booking`, HTTP logging hooks |
| `order_agent.py` | 76 | 38 | 18 | 3 | **46%** | `chat_loop` interactive mode, `Agent.create` context manager, `mcp_url()` |
| `__init__.py` | 1 | 0 | 0 | 0 | **100%** | — |

### Jenkins CI — what happens on each build

When new code is pushed, Jenkins starts a build. The Test step runs every unit test automatically. It also records how much of the code those tests actually touched. Tests are never skipped.

The machine runs this checklist (the same coverage command we use locally, plus a readable report):

```bash
PYTHONPATH=src:. python -m pytest tests/ \
    --cov=order_agent --cov=server \
    --cov-branch \
    --cov-report=term-missing \
    --cov-report=html:htmlcov
```

After the tests, a **Coverage Report** link appears on the build page. Anyone on the team can open it and see how much of the code is tested, file by file. That report only shows up once Jenkins has the coverage-report tool installed; the Jenkins image was rebuilt so this works.

Earlier, tests failed because the test environment could not see the project files (including the list of dependencies). The test environment now shares the right files with Jenkins, so the test command finds what it needs.

If any test fails, the build is marked **failed**. Broken code does not move forward.

### Next steps to raise coverage

- `booker_client.py`: add mock-transport tests for the get, create, replace, and delete methods
- `order_agent.py`: test `chat_loop` with fake input and a fake Agent
- `mcp_server.py`: cover the remaining `update_order` branches where optional fields are left out
- `order_agent_server.py`: tests for the text-formatting helpers and session start/stop
