# Legacy Migration Agent (LMA)

Reverse-engineers multi-repo legacy PHP / .NET systems into a knowledge graph and migrates
them to FastAPI + React. Project rules and architecture: `CLAUDE.md`. Research brief:
`docs/research-brief.md`. Week 1 plan and status: `docs/week1-plan.md`.

**Week 1 submission (framework, use case + architecture, what works, latency/guardrail
lessons): [`docs/submission.md`](docs/submission.md).** Decision log:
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
- The answerer is an agent that uses only 5 read-only MCP tools.
- Code checks every citation, and an answer that fails gets one retry.

The diagram and the framework rationale are in `docs/submission.md` §2–3.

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

```bash
make install              # uv sync (Python 3.12, .venv)
make up                   # Neo4j :7474/:7687, Postgres+pgvector :5433 (passwords in .env)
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
