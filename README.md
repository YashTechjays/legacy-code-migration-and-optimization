# Legacy Migration Agent (LMA)

Reverse-engineers multi-repo legacy PHP / .NET systems into a knowledge graph and migrates
them to FastAPI + React. Project rules and architecture: `CLAUDE.md`. Research brief:
`docs/research-brief.md`. Week 1 plan and status: `docs/week1-plan.md`.

**Week 1 submission (framework, use case + architecture, what works, latency/guardrail
lessons): [`docs/submission.md`](docs/submission.md).** **Week 2 (the harness, by its 8 components:
[the section below](#week-2-the-harness)).** Decision log:
[`DECISIONS.md`](DECISIONS.md). Evidence of real runs: `docs/evidence/`.

## The problem

**Who it's for:** migration engineers and tech leads who inherit a legacy system: several PHP or .NET repos,
100k+ lines each, few docs, and the original authors gone.

**The task:** answer questions such as "what touches the `orders` table across all repos?",
"trace checkout end to end", or "why is this report slow and how would we fix it?".
- The answers must be **correct and checkable**, across repos and languages.
- They come before any migration, so that no feature or business rule is lost.

**Done means:**
- the answer matches hand-written ground truth (`*/EXPECTED.md`);
- every line cites `repo/path:Lx-Ly` from evidence the tools actually returned;
- the agent says **"unknown"** when static analysis can't decide (a function name built at runtime), instead of guessing.

**Why an agent and not a single LLM call:**
- The codebase doesn't fit in one prompt, and one call can't prove its claims.
- The path to an answer depends on what the code reveals. For example, checkout → `place_order` → an HTTP call → another repo's
  endpoint → the `invoices` table is 5 tool calls, each chosen from the previous result.
- Sometimes the right move is to stop and report a dynamic call as unresolvable.

**How it works:**
- Parsers build a knowledge graph (Neo4j).
- A LangGraph workflow runs `planner → cartographer → contract → answerer`.
- The answerer is an agent that uses only 5 read-only graph tools over MCP, plus `load_skill`.
- Code checks every citation, and an answer that fails gets one retry.

The diagram and the framework rationale are in `docs/submission.md` §2–3.

## Week 2: the harness

The model is one part; the harness around it decides what it sees, what it may do, where it
runs, what it remembers, how its output is checked, and when it is stopped. The table follows
the 8 components of an agent harness. Each row names the code and a way to see it work.

| # | Component | What it does | Code | See it |
|---|---|---|---|---|
| 01 | **Agent execution loop** | A LangGraph workflow: `planner → cartographer → contract → answerer`, with a retry edge and an approval interrupt. The first three nodes are deterministic graph queries by default; the answerer is an agent | `lma/agents/workflow/graph.py` | `make demo` |
| | | Two interchangeable worker loops behind one interface: Claude Agent SDK, and a LangGraph ReAct loop for any provider. Backend and model are chosen per node | `lma/agents/workers/claude_sdk.py`, `generic.py` | `make demo ARGS="--worker generic --model <name>"` |
| | | The Week 1 hand-written loop on the Messages API (redaction, budget, refusal handling), kept as a second engine | `lma/gateway/anthropic_provider.py` | `uv run lma ask -p demo "..." --engine gateway` |
| | | Migration loops: translate, build, test, fix, with a cap on attempts and a stop when an attempt makes no progress | `lma/migrate/loop.py`, `lma/modeb/run.py` | `docs/evidence/end-to-end/` |
| 02 | **Context management** | A deterministic graph briefing goes in front of the model: lines relevant to the question first, at most 12 per section, then "N more (call <tool>)". An uncapped briefing on osCommerce cost about 190k tokens for one question (D12) | `lma/agents/workflow/graph.py` (`focused`, `BRIEF_CAP`) | `tests/unit/test_workflow.py` |
| | | Bottom-up summaries (function, file, module, repo). A parent is built from its children's summaries, never from raw code | `lma/summarise/engine.py` | `uv run lma summarise <target>` |
| | | Summary cache keyed on project + prompt version + model + input digest. Committed re-runs: 44/44 and 9/9 cache hits, 0 model calls, $0 | `lma/summarise/cache.py` | `docs/evidence/summaries/reruns.json` |
| | | Search by meaning over summaries, with a local embedding model (nothing leaves the machine). Source reads return at most 200 lines | `lma/summarise/embed.py`, `vectors.py` | `uv run lma embed -p demo` |
| 03 | **Tools & skills** | One read-only MCP server, 16 tools, every result with repo/path/lines. Workflow workers get 6 of them (5 graph tools and `load_skill`). Schemas are below | `lma/mcp_server/server.py` | `uv run lma tool -p demo search_code '{"query": "orders"}'` |
| | | Inputs are validated against the schema before a tool runs; a bad value is an error result that names the field. Each call has a timeout (`LMA_TOOL_TIMEOUT_S`, default 60 s) | `lma/mcp_server/server.py` (`tool`) | `uv run lma tool -p demo get_neighbourhood '{"node_id": "x", "depth": 9}'` |
| | | Fix workers get a separate tool set scoped to one unit: path-jailed files, build and test in the sandbox | `lma/migrate/tools.py`, `lma/modeb/tools.py` | `tests/unit/test_migrate_loop.py` |
| | | Skills: 5 how-to guides for question types (report optimization, plug-in dispatch, table usage, feature trace, nothing found). Every task carries only the index (570 characters); the agent loads the one that fits with `load_skill`. On the golden set it loaded a fitting skill in 12 of 13 cases | `lma/skills/registry.py`, `lma/skills/library/` | `uv run lma skills`, `docs/evidence/skills-memory/` |
| | | Skills for the migration workers, by scope: 3 for the .NET fix worker (JSON serializer swap, configuration and SqlClient, NUnit 2 to 3) and 2 for the PHP to Python worker (loose comparison, number formatting). A worker sees only its own scope. In one live port the worker loaded the loose-comparison skill by itself | `lma/agents/workers/claude_fix.py` (`SKILL_SCOPE`) | `docs/evidence/worker-skills/` |
| | | Per migration path, know-how is a rule pack plus versioned prompts, chosen in the manifest | `lma/paths/`, `lma/agents/prompts.py` | `uv run lma triage <target> --solution <sln>` |
| 04 | **Execution environment & sandboxing** | Builds, tests and recorded runs happen in Docker: no network (package restore is the only step with network), memory / CPU / process limits, a timeout, images never pulled implicitly | `lma/migrate/sandbox.py`, `lma/modeb/stack.py`, `lma/optimize/sandbox.py` | `docs/evidence/end-to-end/` |
| | | The .NET parser runs in a container with the repo mounted read-only and no network | `lma/adapters/dotnet/sidecar.py` | `make roslyn` |
| | | One git worktree and branch per unit, on a mirror. Client checkouts and working branches are never written; Mode B writes to a separate output repo | `lma/migrate/workspace.py` | `uv run lma migrate-status -p <project>` |
| | | One container per repo, pinned to the runtime detected from its code. .NET Framework runs on a Windows VM created per run and deleted by a server-side time limit | `lma/envresolver/`, `lma/winhost/` | `uv run lma env <target>`, `docs/evidence/windows-host/` |
| | | The Claude worker itself has no shell or file tools, ignores user settings and other MCP servers, and a hook denies anything that is not an lma tool | `lma/agents/workers/claude_sdk.py` | `tests/unit/test_workers.py` |
| 05 | **Memory, state & checkpointing** | Run state: Postgres checkpoints per question, and a Postgres job table per migration unit, so a crash costs at most one unit | `lma/agents/workflow/checkpoint.py`, `lma/migrate/jobs.py` | `uv run lma migrate-status -p <project>` |
| | | Project memory (verified fixes, human decisions) and a cross-project playbook that holds API-level facts only, no client code. Only a unit that ended `verified` is learned from | `lma/memory/playbook.py` | `tests/unit/test_migrate_workflow_memory.py` |
| | | Question memory: the cited lines of an answer that passed the citation check are kept per project and offered to later similar questions. Each line is tied to the hash of the files it cites, and is dropped when a file changes. A reworded question is matched by meaning (local embedding model), but only when both questions are about the same tables. Off in evals, so a case cannot see its own earlier answer | `lma/memory/qa.py` | `uv run lma memory -p demo`, `docs/evidence/skills-memory/` |
| | | The knowledge graph is the long-term memory of the codebase; the model's context never is. Re-ingest writes only what changed (a hash per node and edge), so notes other commands put on unchanged code survive | Neo4j, `lma/graph/sync.py` | `uv run lma ingest <target>`, `docs/evidence/graph-sync/` |
| 06 | **Evaluation & feedback loops** | Every citation is compared in code with the evidence the tools returned. A failing answer is retried once with the problems fed back, then stops as unverified | `lma/agents/citations.py` | `uv run lma ask -p demo "..." --reject-first` |
| | | Golden set: 13 cases with code-based checks, scored against a no-agent baseline. Week 3 set: 62 cases, two models, repeats with intervals | `lma/evals/` | `uv run lma eval`, `docs/evidence/evals/` |
| | | Evals feed prompt versions (answerer v6 to v7: 10/13 to 12/13) | `lma/agents/prompts.py` | `docs/evidence/evals/README.md` |
| | | Migration: our own build and tests after every agent attempt, then a 7-rung verification ladder. A unit's status is never stronger than the checks that ran. Verified fixes become playbook hints for the next unit | `lma/verification/ladder.py`, `lma/migrate/loop.py` | `docs/evidence/d25/` |
| 07 | **AI safety & security** | Read-only by construction: the question workflow has no write tool. Optimization advice is recommendations only | `lma/mcp_server/server.py` | `tests/unit/test_mcp_toolset.py` |
| | | Secrets are redacted in every tool result and prompt before any model sees them | `lma/gateway/redact.py` | `uv run lma tool -p demo search_code '{"query": "checkout_api_key"}'` |
| | | Prompt-injection scanner: lines that read like instructions to an AI get a notice in front (the text is never removed), and the unit gets a guard for a person | `lma/gateway/injection.py` | `docs/evidence/d25/injection-evidence.md` |
| | | A person approves the plan (`interrupt()`), with a clean replay on resume. Web Forms, server WCF and binary dependencies always go to a person | `lma/agents/workflow/graph.py`, `migrate_graph.py` | `uv run lma ask -p demo "..." --approve` |
| | | Step cap (12 turns per worker run) and loop detection: a third identical tool call is not run, and the model is told to use the earlier result | `lma/agents/workers/base.py` (`is_loop`) | `docs/evidence/harness/loop-blocked-live.jsonl` |
| | | One graph and workspace per client project; tools are bound to one project. Keys live only in `.env`; the agent runs on the local Claude Code login | `lma/mcp_server/tools.py`, `lma/gateway/claude_code.py` | `uv run lma doctor` |
| 08 | **Observability & cost** | One JSONL file per run: node start/end, routing reasons, every tool call (args, latency, size, redactions, errors), cap stops, citation verdicts | `lma/agents/trace.py` | `runs/`, `docs/evidence/make-demo-run.jsonl` |
| | | Tokens (input, output, cache read, cache write) and USD per worker run and per question, from a price table per model | `lma/gateway/pricing.py`, `graph.py` (`totals`) | the "question totals" line of `lma ask` |
| | | Cost cap per question (`LMA_MAX_COST_USD_PER_RUN`, default $2, or `--max-cost`): each worker run gets what is left, and no retry starts once it is spent. Migrate, Mode B, frontend, optimize and summarise have per-unit and per-run caps; evals have `--max-cost` | `graph.py` (`budget_left`), `lma/cli_migrate.py` | `uv run lma ask -p demo "..." --max-cost 0.03` |
| | | Live view of a run: nodes, tool calls, the citation check and the scorecard | `lma/api/demo.py` | `make ui` |
| | | A run trace can be exported as OpenTelemetry spans (OTLP/JSON) to a file or a collector. Answer text and tool results are left out; nothing is sent unless an endpoint is set | `lma/agents/otlp.py` | `uv run lma trace-export runs/<id>.jsonl --out trace.json`, `docs/evidence/trace-export/` |
| | | The core never imports an agent framework, so the trace and caps do not depend on one; a test enforces it | `tests/unit/test_framework_boundary.py` | `make test` |

Live evidence: caps in [`docs/evidence/harness/`](docs/evidence/harness/README.md), skills and
question memory in [`docs/evidence/skills-memory/`](docs/evidence/skills-memory/README.md),
worker skills in [`docs/evidence/worker-skills/`](docs/evidence/worker-skills/README.md), the
incremental graph update in [`docs/evidence/graph-sync/`](docs/evidence/graph-sync/README.md),
the trace export in [`docs/evidence/trace-export/`](docs/evidence/trace-export/README.md).
Decisions: D29, D30 and D31 in `DECISIONS.md`.

**Limits and what is not built:**
- 03: on the golden set skills did not raise the score (11/13 with and without, one run
  each) and the run cost about half as much again; see `docs/evidence/skills-memory/`. The
  worker skills were used in one live PHP port that also passed without them; the three .NET
  skills are unit-tested only.
- 05: question memory did not make a repeated or reworded question cheaper (the agent still
  runs the tools). Recall by meaning cannot tell two tables apart by itself, so it depends on
  the planner finding the tables. Re-ingest still parses every file; only the graph writes
  are incremental, measured on the 72-node demo graph only.
- 08: the OpenTelemetry export runs after a run, not live, and has no span per model turn.
  There is no hosted dashboard.

### Tool schemas

`*` = available to the workflow workers (`DEMO_TOOLS`). Strings may not contain a newline.
The full JSON schemas come from the server (`uv run lma mcp -p demo`, `tools/list`).

| Tool | Input |
|---|---|
| `search_code` * | `query` string (1-500), required; `kind` one of Function / Endpoint / File / Class / DbTable / ConfigKey / Report / DbView / StoredProc; `limit` 1-50, default 20 |
| `get_symbol` | `node_id` string (1-400), required |
| `get_callers` | `node_id` string (1-400), required |
| `get_callees` | `node_id` string (1-400), required |
| `get_neighbourhood` * | `node_id` string (1-400), required; `depth` 1-3, default 1 |
| `trace_feature` | `entry_point` string (1-400), required; `max_depth` 1-15, default 10 |
| `find_db_usage` * | `table` string (1-200), required |
| `find_cross_repo_links` * | `repo` string (up to 200), optional |
| `list_endpoints` | `repo` string (up to 200), optional |
| `read_source` | `repo` string (1-200), required; `path` string (1-500), required; `start` from 1, default 1; `end` from 1, optional (at most 200 lines are returned) |
| `analyze_report` * | `report_name` string (1-200), required |
| `get_summary` | `node_id` string (1-400), required |
| `list_features` | `repo`, `query` strings (up to 200), optional; `include_members` boolean; `limit` 1-200, default 50 |
| `semantic_search` | `query` string (1-500), required; `level` one of function / file / module / repo / feature; `repo` string (up to 200); `limit` 1-50, default 10 |
| `list_skills` | none |
| `load_skill` * | `name` string (2-50, lowercase letters, digits and `-`), required |

## Demo web page

```bash
make ui                            # http://127.0.0.1:8420 (localhost only, no auth)
```
- Pick a golden case (or type any question) in one of the 3 projects and press **Ask live**.
- The page streams the run as it happens: graph nodes, every MCP tool call (args, ms, size,
  redactions), the citation check and any retry. The trace is saved to `runs/` as usual.
- Each citation in the answer is a button that opens the cited lines (read-only, redacted).
- A golden case gets a scorecard: the same checks as `lma eval`, agent vs. graph only (no LLM).
- **Recorded run** shows the committed eval answer without calling a model (a stage fallback).
- **Graph** tab: the knowledge graph itself. Repos are lanes, the shared database is on the
  right, and edges are typed (calls, HTTP, reads, writes, unresolved). **Show in graph**
  highlights what an answer cited. Click a box to list its connections with file:line.
  Large projects (osCommerce) show only the part around the answer.
- **Golden set** tab: the committed eval runs (12/13 vs 1/13 baseline).
- Same workflow, workers and guardrails as `lma ask`. Code: `lma/api/demo.py`, `lma/ui/demo/index.html`.

## Run the evals

```bash
uv run lma eval                    # golden set: 13 cases (demo + osCommerce + eShop), ~6 min
uv run lma eval --only demo        # one project, a tag (unknown, guardrail, real...) or a case id
```
- Each case runs through the full workflow.
- Code-based checks score the answer: required facts, required citations, forbidden text
  (leaked secrets, invented targets), "unknown" where expected, and the citation verdict.
- The same checks also score a **no-agent baseline**, the deterministic graph briefing alone, to show what the agent adds.
- Cases: `lma/evals/golden.yaml`.
- The scorer's own tests run offline: `pytest tests/unit/test_golden_eval.py`.
- Committed results: `docs/evidence/evals/`.

## Quick start

First run, in order:

1. `cp .env.example .env` and fill in the Neo4j and Postgres passwords (any values; they
   are local). Do not add `ANTHROPIC_API_KEY`.
2. `make install` (uv sync, Python 3.12, `.venv`).
3. `make up` (Neo4j :7474/:7687, Postgres + pgvector :5433; needs Docker running).
4. `claude` once in a terminal and log in: the agent uses the local Claude Code login.
5. `uv run lma doctor` (checks Neo4j, Postgres and the login).
6. `make demo` (ingests the demo repos and asks 4 questions, about 70 s).

```bash
make verify               # ruff + mypy --strict + pytest (unit)
make test-int             # integration tests (Neo4j, Postgres, Roslyn image if built)
```

## Demo (synthetic 3-repo legacy system, `demo-targets/`)

The agent runs on your local **Claude Code login**: no `ANTHROPIC_API_KEY` is needed, and
it must not be set in `.env` or the shell (`make demo` strips it).

```bash
uv run lma doctor         # Neo4j + project loaded, Claude Code login, Postgres
make demo                 # ingest + 4 questions through the LangGraph workflow (~70 s)
make demo ARGS=--no-llm   # the deterministic part only (ingest, counts, links)
uv run lma ask -p demo "Why is the monthly revenue report slow and how would you optimize it?"
uv run lma tool -p demo analyze_report '{"report_name": "monthly revenue"}'   # no model
```

Live script with timings and fallbacks: `docs/demo-script.md`. Ground truth:
`demo-targets/EXPECTED.md`. The older acme walkthrough (`tests/fixtures/acme`, API-key
gateway) is in `docs/demo-runbook.md`.

## .NET triage and graph verification

```bash
make roslyn && make up
uv run lma fetch real-targets/orchard --packages      # Orchard CMS 1.x: full history + NuGet lib/
uv run lma ingest real-targets/orchard
uv run lma triage real-targets/orchard --solution src/Orchard.sln   # reuse / refactor / rewrite + hotspots
uv run lma verify-graph real-targets/orchard          # CALLS vs Roslyn, second build, Neo4j read-back
```
- **`lma triage`:** per project, the measured share of lines to reuse, refactor or rewrite for .NET 10, each with file:line reasons.
  - Also reports bind coverage, confidence and human-review flags.
  - Ranks coupling hotspots by fan-in, fan-out, cycles and git churn.
- **`lma verify-graph`:** reports the share of call edges the compiler confirms, and whether a rebuild and the Neo4j copy match.
- **Orchard results:**
  - 88 projects, 0 compiler errors, 48.2% refactor / 51.6% reuse by lines, 8 projects for human review.
  - 99.6% of 17,953 CALLS edges confirmed; rebuild diff 0.
- Details, limits and the bugs this found: [`docs/triage-and-verification.md`](docs/triage-and-verification.md). Evidence: `docs/evidence/triage/`, `docs/evidence/graph-verification/`.

## Migrate, catch up, deliver, optimize

```bash
uv run lma env demo-targets --build                       # runtime per repo, Docker recipes
uv run lma migrate tests/fixtures/dotnet/migrate-solution.manifest.yaml --solution Shop.sln  # Mode A: .NET -> .NET 10
uv run lma modeb demo-targets --repo billing-api          # Mode B: PHP -> FastAPI, recorded behaviour
uv run lma catchup <target> --solution Shop.sln           # port legacy commits made after the cutoff
uv run lma deliver demo-targets --repo billing-api        # PR bundles + strangler config replayed via nginx
uv run lma data-dryrun demo-targets script.sql --database shop   # data script on a sandbox copy only
uv run lma optimize demo-targets --report monthly_revenue # after parity: identical results + speed-up
```
- **Verification:** a unit or endpoint is verified only on checks that ran.
  - Mode A: it builds on .NET 10 and the existing tests pass unchanged.
  - Mode B: every recorded case, hidden ones included, gives the same response and the
    same database changes.
  - Otherwise it says compiles, needs-review, gated or failed.
- **Measured:**
  - Fixture: 3 projects verified, 1 compiles, Web Forms gated; $0.18.
  - eShopLegacyMVC: compiles on .NET 10 only (no tests exist); $1.96.
  - Demo endpoints: 2 verified (9/9 and 6/6 cases), session endpoint gated.
  - Catch-up ported a legacy rule change with no agent call.
  - The monthly revenue report ran 277x faster in the sandbox with identical results; a
    subtly wrong rewrite was rejected.
- Details and limits: [`docs/end-to-end.md`](docs/end-to-end.md). Evidence: `docs/evidence/end-to-end/`.

## Real legacy repos (fetched read-only into `workspaces/`, never committed)

```bash
uv run lma fetch real-targets/oscommerce && uv run lma ingest real-targets/oscommerce   # PHP, 702 files
make roslyn                                  # build the .NET sidecar image once (offline, read-only mount)
uv run lma fetch real-targets/eshop-legacy && uv run lma ingest real-targets/eshop-legacy   # .NET, 113 files
uv run lma ask -p oscommerce "What touches the orders table, across all repos?"
```

Results, timings and fixes: `docs/real-repo-run.md`. Ground truth: `real-targets/*/EXPECTED.md`.

Other commands: `lma fetch <dir>`, `lma ingest <dir>`, `lma links -p <project>`, `lma trace -p <project> <entry>`,
`lma mcp -p <project> [--demo]` (registered in `.mcp.json` as `lma-acme` and `lma-demo`, so
Claude Code can query the graph), `lma tool -p <project> <tool> '<json>'`.
