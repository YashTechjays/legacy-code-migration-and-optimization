# Week 1 submission: Legacy Migration Agent (LMA)

## Framework used
**LangGraph**, plus a **custom MCP server**. The workers are interchangeable: the
**Claude Agent SDK** (on the local Claude Code login, no API key) or a **LangGraph ReAct**
agent for any other model. Both call the same read-only MCP tools.
Code: `lma/agents/workflow/graph.py` (StateGraph), `lma/agents/workers/` (workers),
`lma/mcp_server/` (tools). `tests/unit/test_framework_boundary.py` keeps the core
framework-free.

## Real-time use case & architecture
- **Use case:** engineers migrating a large legacy PHP/.NET estate ask questions in plain
  English and get answers they can check, live. Examples: "What touches the `orders` table
  across all repos?", "Trace checkout end to end", "Why is the monthly revenue report slow
  and how would you optimize it?". Every claim cites `[repo/path:Lstart-Lend]`, and the
  agent says "unknown" instead of guessing. The optimization answers are recommendations
  only; nothing touches a database.
- **Architecture:**
  1. Deterministic parsers (PHP, SQL views and procedures, crontab, .htaccess, report
     registry, query stats) build one common IR.
  2. A linker joins repos through HTTP calls and shared tables, and loads the result into
     **Neo4j**.
  3. A **read-only MCP server** exposes 5 tools: `search_code`, `get_neighbourhood`,
     `find_db_usage`, `find_cross_repo_links` and `analyze_report`.
  4. A **LangGraph StateGraph** runs planner → cartographer → (contract, if the question
     spans repos) → answerer, with **Postgres checkpoints**, an `interrupt()` approval gate,
     and a retry edge when the citation check fails.
  5. Every graph node and tool call is traced to `runs/<ts>.jsonl`.

## What's working (evidence: `docs/evidence/make-demo-run.jsonl`)
- `make demo` ingests 4 repos and answers 4 questions: **4/4 accepted on the first
  attempt, 90/90 citations valid, 60.6 s wall** (two consecutive rehearsals: 64.8 s and
  60.6 s).
- The answers match the hand-written ground truth in `demo-targets/EXPECTED.md`. The dynamic
  `$fn()` call is reported as unresolvable, with candidates marked "possible, not proven".
  The slow report gets its chain (Report → PHP → StoredProc → View → tables), its stats, and
  ranked proposals on the optimization ladder, each with evidence.
- The approval gate works (`--approve`, resumes from the Postgres checkpoint), and so does
  the forced-retry demo (`--reject-first`). The MCP server runs over stdio for Claude Code
  and other clients (`.mcp.json`). `lma doctor` checks Neo4j, Postgres and the Claude Code
  login.
- Checks: 96 unit tests (no Docker or key needed) and 10 integration tests; ruff and
  mypy --strict are clean.

| Q | Question | Wall | Tool calls | Turns | Tokens (cache read) | Citations |
|---|---|---|---|---|---|---|
| 1 | What touches `orders`? | 10.6 s | 1 | 2 | 9,080 (5,423) | 18/18 |
| 2 | Trace checkout | 16.0 s | 5 | 6 | 21,539 (12,886) | 23/23 |
| 3 | Dynamic call | 13.3 s | 3 | 4 | 12,019 (6,354) | 15/15 |
| 4 | Slow monthly report | 20.4 s | 1 | 2 | 16,369 (6,784) | 34/34 |

## Latency lessons
- **The model is the latency; the graph isn't.** MCP tool calls take 12–32 ms, and the
  planner, cartographer and contract nodes take 8–44 ms because they are deterministic
  graph queries. Over 99% of each question's time is spent in the answerer's model turns.
  So we cut turns, not milliseconds.
- **One purpose-built tool beats many generic hops.** `analyze_report` returns the whole
  dependency chain, stats, impact rank and ranked proposals in one call. Q4 takes 2 turns
  and 20 s. Without that tool, the agent needed several graph walks.
- **A rejected answer doubles the time.** Q4 once failed the citation check because a
  sub-bullet had no citation, and the retry took it from about 20 s to 42 s. The fix was to
  give every proposal its own ready-made `cite` field and to require one cited line per
  proposal (prompt `answerer-v5`). Since then it has passed on the first try 4/4 times.
  Making the right output easy is cheaper than a retry loop.
- **Fail fast on dependencies.** When Neo4j was down, the driver's built-in retries took
  about 30 s. Now a `verify_connectivity()` check runs before the workflow and stops within
  seconds with "run `make up`".
- **Prompt caching:** 40–60% of each question's tokens are cache reads on a warm run, which is why
  the script warms up with one `make demo` before presenting.

## Guardrail lessons
- **Enforce in code, not only in the prompt.** Tools are read-only by construction (no
  write tool exists). Citations are checked after the answer against the tool evidence; an
  uncited or invented citation is rejected and retried once through the graph's retry edge.
  Secrets are redacted in the MCP layer before any model sees them.
- **Make guardrails demonstrable without a model.** The redaction during Q2 only shows if
  the model happens to read source text. `lma tool -p demo search_code '{"query":
  "checkout_api_key"}'` shows `[REDACTED:secret]` every time.
- **"Unknown" is a feature.** For the dynamic call, the agent lists candidates as possible,
  not proven, and stores an UNRESOLVED edge instead of guessing.
- **Recommendations only.** Every optimization proposal says "proposal only, not applied",
  labels its expected gain "estimate, needs benchmark", and flags time-dependent SQL
  (`NOW()`) for cache keys. Tests pin each of these.
- **Human in the loop that replays cleanly.** On resume, LangGraph re-runs the interrupted
  node. Our trace logged the planner and the approval prompt twice until we skipped
  replayed events (`_is_replay`, with a regression test).
- **Auth hygiene.** No `ANTHROPIC_API_KEY` anywhere; the agent uses the local Claude Code
  login, and `lma doctor` warns if a stray key would override it.

## Not done yet (honest gaps)
- The .NET adapter is a stub: the Roslyn sidecar is planned as Docker-only.
- It has run on synthetic repos only, not yet on real open-source PHP repos.
- Cartographer summaries: the cartographer is a deterministic graph query for now.
- The non-Claude worker has only been verified with a scripted model; a live run needs a
  provider key in `.env`.
