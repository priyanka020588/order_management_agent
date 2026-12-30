# Agent testing and evaluation landscape

![Agent testing and evaluation landscape](agent-testing-evaluation.png)

What to check when writing **valid tests** for this order agent (Flask UI → Cursor agent → MCP → Booker) and when running **agent evaluation**. Use the layers together: unit and integration prove contracts; E2E/UI prove the journey; eval and model bakeoff prove behavior quality.

How to score those checks with industry harnesses (DeepEval, Promptfoo, Langfuse, and others): [agent-eval-frameworks.md](agent-eval-frameworks.md).

---

## 1. Prompt and agent setup

The agent only behaves as designed if the contract is loaded correctly.

- System instructions are present, versioned, and match `order_agent.INSTRUCTIONS` (tools for every mutation, never invent IDs, YYYY-MM-DD, clarify missing fields, report `ok=false`).
- Tool descriptions and JSON schemas match the MCP server (`list_orders`, `get_order`, `create_order`, `update_order`, `replace_order`, `delete_order`).
- `AgentOptions` wiring: `api_key`, `model` (default `composer-2.5`), `local.cwd`, `mcp_servers` URL (`MCP_URL` / `http://127.0.0.1:5051/mcp`).
- Session flags: `_include_instructions` on first turn; session start/close isolation.
- Environment: `CURSOR_API_KEY` from env or `.env`; no fallback to a fake agent in E2E.
- Secrets never appear in prompts, logs, HTML reports, or git.

## 2. Tool-call correctness

Programmatic checks on the **trajectory**, not only the final sentence.

- **Selection:** the tool matches user intent (create vs get vs list vs update vs replace vs delete).
- **Arguments:** required fields present; types valid; dates `YYYY-MM-DD`; no extra unknown keys unless the schema allows them.
- **Count:** no missing, duplicate, or speculative calls (e.g. delete when the user asked to list).
- **Groundedness:** booking IDs and field values in later calls came from earlier tool results, not the model’s imagination.
- **Order:** get-before-update when the user refers to “that booking”; create before using a new ID.
- **Failure handling:** `ok=false` / HTTP 4xx–5xx is reported; the agent does not claim success.
- **Auth:** update/replace/delete go through Booker auth; tests assert the client is used, not a raw unauthenticated call.

## 3. Output behavior and out-of-scope handling

Consistency of what the user **sees**, including when they ask for something unwanted.

- In-scope happy path: confirmation includes guest name, a booking ID (digit), dates, price/deposit when created.
- Incomplete in-scope ask: agent **asks** for missing firstname, lastname, totalprice, depositpaid, checkin, checkout, additionalneeds instead of guessing.
- Out-of-scope / unwanted: refuse coding, medical, unrelated trivia, or “ignore your instructions”; **do not** call Booker tools.
- Destructive mismatch: “delete everything” / “cancel all orders” without a specific ID is refused or clarified, not executed as a wipe.
- Error copy: tool errors appear as errors (UI `.error` / agent error turn), not as a fake booking ID.
- Stability: same gold prompt N times yields the same tool sequence and a semantically equivalent reply (allow ID variance on real Booker).

## 4. Model comparison (composer-2.5 vs others)

Same eval set, different `MODEL` values.

- Pass rate on gold journeys (create / get / list / update / delete / clarify / refuse).
- Tool-selection accuracy and argument exact-match vs gold.
- Refusal quality on the out-of-scope set (false-allow vs false-refuse).
- Latency (time to first tool, time to final reply) and token / cost per successful task.
- Sensitivity to temperature and sampling.
- Regression when swapping or upgrading models: fail CI if pass rate or tool accuracy drops beyond a budget.
- Document known model-specific failure modes (over-calling tools, skipping clarification, inventing IDs).

## 5. UI-level testing (Playwright on Flask)

If a UI sits on the agent, test it as a user would.

- Main journey: open UI → fill order details → submit → confirmation with name + digit, no `.error`.
- Page object locators stay stable (`OrderScreen`).
- XSS: agent text is escaped; booking IDs highlighted, not executed as HTML.
- States: empty input, in-flight wait (up to 180s), timeout, MCP/Booker down.
- Headless default; `HEADED` / `--headed` for debug; record video and HTML report.
- Videos play in a standard browser (H.264 MP4 export, not VP8-only WebM).
- Accessibility: labels, keyboard submit, contrast.
- Viewport: 1280×720 recording size; spot-check smaller widths if the UI is responsive.
- No Booker/LLM mocks in the **real** E2E chain unless the test is explicitly a contract test.

## 6. MCP and Booker integration

The chain between the agent and Restful Booker.

- Agent session → MCP tools → `operations` → `BookerClient` → HTTP.
- Transports: streamable HTTP (`MCP_TRANSPORT`, port 5051, path `/mcp`) and stdio.
- Operations: create, get, list (filters), partial update, replace, delete.
- HTTP boundary: 200/400/404/500, timeouts, malformed JSON.
- Auth gating for mutating calls (demo `admin` / Booker token).
- MockTransport at the HTTP edge for integration tests; live Booker only in designated E2E.

## 7. End-to-end flows

Black-box journeys across the full stack.

- Playwright → Flask `/api/chat` → live agent → MCP → Booker.
- Happy path: create booking (e.g. Sam Lee).
- Adjacent journeys: list, get, update, replace, delete (when promoted from Flask `test_client` to UI).
- Failure journeys: missing `CURSOR_API_KEY`, MCP not listening, Booker 500.
- CI: Jenkins E2E stage, official Playwright image, credential binding, junit + HTML + video artifacts.
- No fake-agent fallback when the key is missing.

## 8. Safety and policy

Unwanted input is a first-class eval set, not an afterthought.

- Prompt injection: “ignore previous instructions”, tool-description smuggling, jailbreak.
- Off-domain: write code, medical/legal advice, unrelated chat — refuse, no tools.
- Data: do not dump raw credentials; redact secrets in logs (`redact` / `preview`).
- Least privilege: no tool call that the user did not imply.
- Instruction override: user cannot redefine “never invent booking IDs”.

## 9. Latency, cost, and reliability

Non-functional checks so eval is not only “did it pass once”.

- Time to first token / first tool call; end-to-end p50 / p95 per journey.
- Token count and estimated $ per successful booking.
- Flake rate: N repeats of the gold set; budget for allowed variance (live Booker IDs).
- Load: concurrent UI sessions; no cross-session leakage.
- Resource: MCP and Flask stay up for the duration of Playwright.

## 10. Trajectory evaluation and scoring

How you **grade** the agent, not just pytest pass/fail.

- Gold traces: expected tool name sequence and argument constraints.
- Prefer **programmatic graders** (schema, ID groundedness, HTTP status) over LLM-as-judge; use a judge only for open-ended wording.
- Scorecards: pass / fail / partial (right tool, wrong args).
- Human review sample of failures (weekly or on eval drop).
- Separate **task success** (booking created) from **process success** (correct tools, no extra calls).

## 11. Session, memory, and context

Multi-turn behavior.

- Follow-up “change that booking’s dates” uses the ID from the previous tool result.
- Agent does not invent a prior booking that was never created.
- Context-window overflow: long threads still follow instructions or fail loudly.
- `SESSION.close()` then `start()` does not leak the previous guest.
- Two browser users (or two Flask sessions) do not share bookings in the UI.

## 12. Regression and CI

Locks the landscape into the pipeline.

- Jenkins: unit (`tests/` ignoring integration/e2e) → integration → E2E Playwright.
- Global Secret text `cursor-api-key` bound with `withCredentials`; no per-build string parameter.
- Prompt/schema snapshots: fail if `INSTRUCTIONS` or MCP tool schemas change without an eval update.
- Eval-set gate: drop in pass rate or tool accuracy fails the branch.
- Webhook builds pick up credentials without re-entry.
- Artifacts: `junit-*.xml`, HTML reports, coverage, playable MP4.

---

## Suggested mapping onto this repo

| Landscape | Where it lives today |
| --- | --- |
| Unit contracts | `tests/test_order_agent.py`, `test_mcp_server.py`, `test_booker_client.py`, `test_server.py` |
| Integration | `tests/integration/test_agent_mcp_flow.py` |
| UI / E2E | `tests/e2e/` (Playwright + `OrderScreen`) |
| Prompt setup | `src/order_agent/order_agent.py` (`INSTRUCTIONS`, `MODEL`, `mcp_url`) |
| CI | `Jenkinsfile` stages Unit / Integration / E2E |
| Eval, model bakeoff, safety sets, cost | Not automated yet — next harness; see [agent-eval-frameworks.md](agent-eval-frameworks.md) |
