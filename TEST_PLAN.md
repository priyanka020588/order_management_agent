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

- **Unit Testing** — Verify individual modules (order agent logic, MCP tool handlers, Flask routes, Booker client methods) in isolation with mocked dependencies.
- **Integration Testing** — Validate interactions between connected services: agent ↔ MCP server, Flask server ↔ database, Booker client ↔ external APIs, and Jenkins pipeline stages.
- **End-to-End Testing** — Execute complete order workflows from Booker client request through the agent, MCP server, and Flask server, confirming correct end-state in a Docker Compose environment.
- **Agent Evaluation Testing** — Assess the order agent's reasoning quality, tool-selection accuracy, and response correctness against curated scenario benchmarks.
- **Non-Functional / Performance Testing** — Measure throughput, latency, resource usage, and stability under sustained and peak load across the full stack.

---

## **Unit Testing at a Glance**

![Unit Testing at a Glance — Mock → Test → Measure → Gate](./test-phases.png)

> **Ek nazar mein poora unit-testing story:** Mock layer sab external dependencies fake karta hai → Test files us mock ke upar assertions chalate hain → Coverage measure karta hai kitna code touch hua → CI pipeline har push pe gate lagata hai.

- **Mock Layer** — `patch()`, `patch.object()`, `MockTransport`, aur `MagicMock` se sab external calls fake — koi real network, LLM, ya database nahi lagta
- **Test Files** — 26 tests across 4 files: booker client (4), MCP server (12), order agent (4), Flask server (6) — sab plain functions, descriptive names
- **Coverage** — 60% overall, branch-aware measurement via `pytest-cov` — operations.py 94% tak, MCP server 52%
- **CI Pipeline** — Jenkins Docker mein pytest chalata hai, `--cov-fail-under` gate lagta hai, branch coverage enforced

---

## Unit Testing — Detail

`tests/` mein 26 pytest-based unit tests hain across 4 test files. Sab pass hote hain. Readability pass ke baad classes hata diye — ab sab plain functions hain descriptive names ke saath. Assertions unchanged hain.

### Tests run kaise karein

```bash
PYTHONPATH=src:. python3 -m pytest tests/ -v
```

### Test files aur unka scope

| File | Tests | Kya cover karta hai |
| --- | --- | --- |
| `test_booker_client.py` | 4 | HTTP result parsing, auth gating, timeout propagation |
| `test_mcp_server.py` | 12 | Operations validation + MCP tool layer dispatch, get_client lifecycle |
| `test_order_agent.py` | 4 | Prompt construction (instructions on/off), error routing, missing API key |
| `test_server.py` | 6 | Flask `/api/chat` status codes (200/400/500/502), XSS escaping, booking ID highlighting |

### Mocking approach

Hum teen tarike se mock karte hain:

**1. `patch()` — poora function/class replace karo MagicMock se:**

Jab aapko ek module-level object (jaise global `SESSION`) ko fake karna ho:

```python
from unittest.mock import patch

with patch("server.order_agent_server.SESSION") as mock_session:
    mock_session.ask.return_value = "Booking 101 created."
    resp = client.post("/api/chat", json={"prompt": "Create a booking"})
```

**2. `patch.object()` — kisi instance ka specific attribute replace karo:**

Jab aapko ek module ka ek function patch karna ho bina poora module replace kiye:

```python
from unittest.mock import patch
from order_agent import mcp_server

with patch.object(mcp_server, "get_client", return_value=mock_booker):
    result = mcp_server.list_orders(firstname="Alice")
```

**3. Mock transport constructor mein inject karo — dependency injection style:**

Jab class ka constructor accept karta hai dependency, toh directly inject karo. Humne httpx `MockTransport` aise use kiya:

```python
c = BookerClient(base_url="http://test", username="u", password="p")
c._http = httpx.Client(base_url="http://test",
    transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b"[]")))
result = c.list_bookings()
```

Aur operations tests mein `MagicMock()` directly as the client pass karte hain:

```python
client = MagicMock()
client.patch_booking.return_value = {"ok": True, "status": 200, "data": {}}
operations.update_order(client, {"booking_id": 10, "firstname": "New"})
client.patch_booking.assert_called_once()
```

---

## Code Coverage

### Coverage kaise measure karein

`pytest-cov` plugin use karo:

```bash
PYTHONPATH=src:. python3 -m pytest tests/ \
    --cov=order_agent --cov=server \
    --cov-branch \
    --cov-report=term-missing
```

### Line coverage vs Branch coverage

**Line coverage** = kitni lines execute huin during tests. **Branch coverage** = har if/else ka dono path (true aur false) test hua ya nahi. Agar aapka code `if x: do_a() else: do_b()` hai aur tests sirf `x=True` case chalate hain, toh line coverage accha lag sakta hai lekin branch coverage catch karega ki `else` path kabhi test nahi hua. Branch coverage zyada honest metric hai.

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

### Coverage badhane ke liye next steps

- `booker_client.py`: get/create/replace/delete methods ke liye mock transport tests add karo
- `order_agent.py`: `chat_loop` ko mock stdin + mock Agent se test karo
- `mcp_server.py`: update_order ke remaining None-check branches cover karo
- `order_agent_server.py`: regex formatting functions aur session lifecycle ke tests
