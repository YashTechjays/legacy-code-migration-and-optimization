# Week 1 plan: Agentic framework (approved)

## Status (2026-12-04)
Demo slice is built: demo-targets/ (3 PHP repos + a reports repo with a slow view, a cursor
stored proc and synthetic query stats) -> PHP/SQL/crontab/.htaccess/report adapters -> resolver
-> HTTP + shared-table linker -> Neo4j -> 5-tool read-only MCP server (incl. `analyze_report`)
-> LangGraph workflow (planner, cartographer, contract, answerer; Postgres checkpoints;
approval gate) -> ClaudeSDKWorker or GenericWorker, with citation retry, redaction and JSONL
trace -> `make demo` (4 questions). Evidence of a real run: docs/evidence/. It covers parts of
Phases 1-3 and 5-7.

Since then:
- **Git connector:** `lma fetch` gives a pinned shallow clone with `subdir`/`exclude`.
- **.NET adapter (Phase 4):** a Roslyn sidecar in an offline, read-only Docker image (`make roslyn`). It handles:
  - semantic calls
  - MVC/Web API/Web Forms/ASMX/WCF routes
  - constant-folded SQL and stored procs
  - EF6 tables (ToTable / [Table] / convention)
  - HTTP calls into the same linker
- **Real repos (Phase 8):** osCommerce 2.3.4 (702 PHP files, 3 apps, 0 parse errors, 3/3 answers
  match) and eShopModernizing (113 C# files, MVC + Web Forms + WCF, 1/1 match). See
  docs/real-repo-run.md.

Not done yet: INFERRED_FK, Package nodes, cost table, cartographer summaries (the
cartographer is a deterministic graph query for now), and linking a WCF service reference to its `.svc` endpoint.

Decisions: layout + schema additions approved; synthetic fixtures first (seed Week 3 evals);
agents run on the local Claude Code login (no API key), gateway switchable to API key /
Bedrock / Vertex by config; brief converted to markdown. **Orchestration: LangGraph
(final decision, see "Architecture decision" below).**

## Architecture decision: LangGraph orchestration + interchangeable workers (final)
What changed in this plan:
| Before | Now |
|---|---|
| Orchestrator = one Claude Agent SDK agent (Phase 7) | LangGraph `StateGraph` is the top level from Week 1: planner -> cartographer -> contract -> answerer, conditional edges, retry edge on citation failure |
| No durable run state | Postgres checkpointer (`langgraph-checkpoint-postgres`, thread per question); `interrupt()` approval gate available (off in the demo) |
| One agent implementation | `lma/agents/workers/`: `Worker` interface with `ClaudeSDKWorker` (Agent SDK, heavy code tasks) and `GenericWorker` (LangGraph ReAct, any provider through the gateway, incl. self-hosted OpenAI-compatible) |
| Agent tools wrapped in-process | Both workers call the SAME lma MCP server over stdio (the SDK's MCP config; `langchain-mcp-adapters` for the generic worker) |
| Single model choice | Worker backend + model per node via config (`LMA_NODE_WORKERS`, `LMA_GENERIC_MODEL`); CLI `--worker generic --model <name>` for model-swap runs (seeds Week 3 two-model evals) |
| Framework boundary implicit | Core (`lma/ir`, `ingest`, `adapters`, `graph`, `mcp_server`, `gateway`) has no LangGraph/LangChain/Agent SDK imports, enforced by a test |

Node roles now (demo slice); LLM use grows later without changing the graph:
- planner: deterministic, from the graph only: finds mentioned symbols/tables/repos,
  decides whether the contract node is needed, optional approval interrupt.
- cartographer: deterministic per-repo briefing (entry points, functions, tables) for repos
  in scope; Week 2 adds cached LLM summaries through its configured worker.
- contract: deterministic cross-repo briefing (HTTP links, shared tables, UNRESOLVED).
- answerer: worker (Claude SDK or generic) with the 5 MCP tools + the briefings; citation
  check; on failure the graph loops back to answerer once, then stops.

Steps (each tested + committed): (1) docs; (2) deps, config, MCP stdio entry point,
framework-boundary test; (3) worker interface + both workers; (4) LangGraph workflow +
Postgres checkpointer + interrupt; (5) CLI/`make demo` through the workflow, live node +
tool trace, `--worker/--model`; (6) demo script.
**Status: all 6 steps done (2026-12-04).** `make demo` runs through the workflow (3/3
verified, ~45 s). Since then: the optimization-track demo slice (`analyze_report`, Q4) is
done; `make demo` asks 4 questions, 4/4 verified on the first attempt in the last two
rehearsals (~60-65 s). The generic worker is verified end to end against the real MCP server
with a scripted model; a live non-Claude run needs a provider key in `.env` (or a local
Ollama / OpenAI-compatible server). Side effect: `langchain-mcp-adapters` requires
`mcp<2`, so the MCP server moved from mcp 2.x `MCPServer` to 1.x `FastMCP` (same tools).

Goal / demo: *"Where is <feature> and what does it touch across repos?"* is answered with
cited evidence (repo, path, lines) from a graph built over 2-3 related PHP repos.

Every phase ends green on `make verify` (ruff, ruff format, mypy --strict, pytest) and gets its own commit.

---

## Phase 0: Scaffold (DONE)
- Layout per CLAUDE.md, `pyproject.toml` (uv, Python 3.12, requires >= 3.11), ruff/mypy/pytest config.
- `infra/docker-compose.yml`: Neo4j 5 + APOC, Postgres 17 + pgvector + pg_trgm (host port **5433**).
- `.env.example`, `.gitignore` (`.env`, `workspaces/`, `output/`), `Makefile`, smoke test.
- Verified: tree-sitter-php parses, sqlglot extracts tables, compose config valid.

## Phase 1: Foundations (Day 1)
| Module | Deliverable |
|---|---|
| `lma/config.py` | pydantic-settings `Settings` loaded from `.env`, no secrets in logs (SecretStr) |
| `lma/logging.py` | structlog JSON logging, `project_id` / `repo` bound context |
| `lma/ir/` *(new, see "Deviations")* | Common IR: pydantic models for every node/edge type in the schema, plus `Evidence(repo, path, line_start, line_end, commit_sha, content_hash)` and `Confidence` enum |
| `lma/graph/schema.py` | Neo4j constraints + indexes. Node key = `(project_id, kind, qualified_id)` so projects never mix |
| `lma/graph/loader.py` | Async idempotent batch `MERGE` (UNWIND) of IR; per-file replace on re-parse |
| `infra/postgres/init/002_schema.sql` | `projects`, `repos`, `files` (hash, sha, lang), `summaries` (node_id, content_hash, model, text, stale), `embeddings` (vector) |
| tests | IR round-trip (unit); loader idempotency (integration, `make up`) |

## Phase 2: Intake (Day 1-2)
- `lma/ingest/manifest.py`: YAML workspace manifest: project, N repos (`local` path or git URL+ref),
  DB schema files, per-repo language hint.
- `lma/ingest/connectors/`: `local` (read-only, symlink/no copy) and `git` (shallow clone into
  `$LMA_WORKSPACE_ROOT/<project>/<repo>`, pinned commit SHA). GitLab/Azure DevOps: interface only.
- `lma/ingest/inventory.py`: walk files (vendor/ kept but flagged, see #6), sha256
  content hash, language detection, encoding detection (legacy repos are often latin-1/cp1252).
- Guardrail: connectors never open client paths for writing (enforced and tested).

## Phase 3: PHP + SQL adapters (Day 2-3), the core of the week
`lma/adapters/base.py`: `Adapter` protocol: `parse(file) -> IRFragment`. Pure and deterministic, no LLM.

PHP (tree-sitter-php):
1. Structure: namespaces, classes/interfaces/traits, methods, functions, constants → CONTAINS.
2. Includes: `include/require(_once)` with literal or `__DIR__`-relative paths → INCLUDES;
   variable paths → UNRESOLVED edge with the raw expression.
3. Calls: functions, `static::`/`Class::`, `$this->`, `new X` → CALLS (static);
   `$obj->m()` with an unknown type → CALLS with `confidence=dynamic/low`; `call_user_func`, `$fn()` → UNRESOLVED.
4. Endpoints (legacy-first): file-as-endpoint (`/admin/users.php`), `$_GET['action']`/`switch`
   dispatch, `.htaccess` RewriteRule mapping. Framework routers (Laravel/Slim/CodeIgniter) only if a chosen test repo needs one.
5. SQL in code: string literals passed to `mysql_query`/`mysqli_*`/PDO `prepare|query`/common DB wrappers
   → sqlglot → READS/WRITES DbTable. Interpolated or concatenated SQL: best-effort placeholder substitution, flagged low confidence.
6. HTTP client calls: curl (`CURLOPT_URL`), `file_get_contents('http…')`, Guzzle → outbound call records for the linker.
7. Config: `getenv`, `$_ENV`, `$_SERVER`, `define()`, `$config['x']`, `.ini`/`.env` files → USES_CONFIG.

SQL (`lma/adapters/sql`): import DDL dumps → DbTable, DbColumn, StoredProc (MySQL + T-SQL dialects).

Tests: small hand-written PHP fixtures under `tests/fixtures/php/`, one per construct, with exact expected IR.

## Phase 4: .NET adapter skeleton (Day 3)
- `lma/adapters/dotnet/client.py`: same `Adapter` protocol; talks to the sidecar via JSON over stdin/stdout.
- Roslyn sidecar: C# console app that emits IR JSON for classes, methods and controller routes, in its own Docker image.
  Day-3 bar: one fixture `.cs` file round-trips into the graph.

## Phase 5: Cross-repo linker (Day 3-4)
`lma/graph/linker.py` runs after all repos load:
- **HTTP**: normalise outbound URLs (strip host and base path, query strings, `{id}`/`:id`/numeric segments)
  and match them against Endpoint route templates across repos → CALLS_HTTP with a match score.
- **Shared DB**: a table touched by more than one repo yields a cross-repo link via the DbTable node.
- Anything unmatched → UNRESOLVED edge with the reason, listed by `find_cross_repo_links`.

## Phase 6: MCP server (Day 4)
`lma/mcp_server/` (official `mcp` SDK, FastMCP, stdio + streamable HTTP). Tools from CLAUDE.md, all read-only:
`search_code` (Postgres FTS + trigram for now; pgvector in Week 2), `get_symbol`, `get_callers`,
`get_callees`, `get_neighbourhood`, `trace_feature`, `find_db_usage`, `find_cross_repo_links`,
`get_summary`, `read_source` (path-jailed to workspace), `list_features` (stub until Feature mapper).
Each response = `{results, evidence[]}`. Also registered in `.mcp.json` so Claude Code can use it.

## Phase 7: Gateway + agents (Day 4-5) — superseded in part by the architecture decision above
- `lma/gateway/`: provider interface + Anthropic implementation, pinned model ids from config,
  model routes for the generic worker (provider, model id, base URL, key name),
  per-call token/cost log to Postgres, hard budget per run.
- LangGraph workflow (planner, cartographer, contract, answerer) with Postgres checkpoints;
  workers selected per node.
- Cartographer: bottom-up summaries function → file → module → repo for one repo; cached by
  `content_hash`, so a re-run with unchanged code costs $0. Source text in prompts is wrapped as data (injection defence starts here).
- Answerer (via its worker) uses only MCP tools and never reads raw code itself. Its answer must cite evidence,
  and a post-check rejects uncited claims (one retry through the graph's retry edge).

## Phase 8: Real repos + demo (Day 5)
- `lma ingest manifest.yaml` → `lma analyse` → `lma ask "…"` CLI (typer).
- Run on the chosen 2-3 PHP repos; record node/edge counts, parse-error rate, unresolved %, timing.
- 10 seed questions with hand-checked answers (the start of Week 3 evals).
- Small Streamlit page for the demo (optional).

---

## Deviations from CLAUDE.md layout (need approval)
1. **`lma/ir/`**: the common IR is shared by adapters, graph and linker, so it shouldn't live inside any one of them.
2. **`sidecars/roslyn/`** at repo root for the C# project (later `sidecars/php-parser/`). Non-Python code
   doesn't belong inside the `lma` package.
3. **`lma/cli.py`**: a typer entry point for the demo flow.
4. Postgres host port **5433** (5432 is taken by another local project).
5. **Schema additions** driven by Section 25 (see below):
   - `Endpoint.kind` ∈ {http, cli, cron, queue}, so cron jobs and CLI scripts count as entry points (#9)
   - `Package` node + `DEPENDS_ON` edge from composer.json/lock, for the shared-package cross-repo link (#10)
   - `File` flags: `is_generated`, `is_third_party`, `has_inline_html`
   - `Function.body_hash` (normalised AST hash), for clone detection (#3)
   - `INFERRED_FK` edge (DbColumn → DbColumn) from JOIN conditions (#34)

## Section 25 (research brief) coverage this week
Week 1 is static analysis only. The goal is to *detect and record* each case in the graph now, so later
weeks can act on it without re-parsing. Items not listed (runtime, verification, migration, people) start in Week 2 or later.

| # | Edge case | Week 1 handling |
|---|---|---|
| 1 | 100+ repos / 10M LOC | Graph is the memory; `get_neighbourhood` slices; batch loads; parallel parse |
| 2 | Monorepo, many apps | Module nodes from namespaces + composer `autoload` + top-level dirs |
| 3 | Copy-paste across repos | `body_hash` per function; `find_clones` query (no LLM) |
| 4 | Dead code | Entry points marked (#9), so "unreachable from any entry point" is a query. Report only, never auto-skip |
| 5 | Generated code | Marker detection (`@generated`, "auto-generated", designer/proxy names) → `is_generated` |
| 6 | Vendored 3rd-party libs | `vendor/`, composer.lock and known-header fingerprints → `is_third_party`. Shallow-indexed and **kept, not dropped** |
| 7 | URLs built dynamically / from config | Linker folds constants and config keys (`define('API_URL',…) . '/orders'`); otherwise UNRESOLVED with the raw expression |
| 8 | Shared DB | READS/WRITES per repo; `find_db_usage` lists writers first |
| 9 | Cron / CLI / queues | Index crontab files and CLI scripts (`$argv`, `php_sapi_name`) as `Endpoint(kind=cron/cli)` |
| 10 | Private packages | `Package` nodes; repos sharing a package get linked |
| 12 | Hard-coded IPs / hosts | String-literal scan → flagged ConfigKey candidates |
| 13 | Dynamic include / variable fn / magic / eval | UNRESOLVED or `confidence=dynamic/low`; `__call`/`__get` classes flagged |
| 14 | `$_SESSION`, `$GLOBALS` | ConfigKey(kind=session/global) with READS/WRITES, so implicit state is explicit |
| 15 | HTML + logic + SQL in one file | `has_inline_html` → Screen candidate (RENDERS) |
| 16 | `mysql_*`, `ereg`, loose `==` | Deprecated-API inventory per file (also feeds the runtime hint "PHP 5") |
| 17 | Homegrown framework | Generic call graph + `$_GET` dispatch inference; no framework assumptions |
| 30 | Logic in stored procs / triggers | SQL adapter parses procs/triggers → StoredProc with READS/WRITES (best-effort for T-SQL) |
| 31 | Concatenated SQL | Partial table extraction, low confidence (runtime capture later) |
| 34 | No foreign keys | `INFERRED_FK` from JOIN conditions in code SQL |
| 49 | Hallucination | Evidence required on every tool result; orchestrator post-check; "unknown" allowed |
| 50/51 | Inconsistency / model swap | Pinned model ids in gateway config; fixed prompt files, versioned |
| 52 | Cost blow-up | Summary cache keyed on content_hash; per-run budget in gateway |
| 54 | Prompt injection | Source wrapped as quoted data; tools read-only; `read_source` path-jailed |
| 55 | No external LLM allowed | Gateway provider interface (Anthropic now; self-hosted adapter slot) |
| 56 | Secrets in source | **Redaction pass in the gateway before any LLM call** (regex + entropy), plus a test |
| 58 | Multi-client isolation | `project_id` in every node key; per-project workspace dir |

## Risks
- Legacy PHP has no router, so endpoint discovery is heuristic. Mitigation: confidence labels plus UNRESOLVED edges, never silent drops.
- Dynamic SQL is built by concatenation. Mitigation: partial table extraction, flagged low.
- Scale (100k+ LOC per repo): batch UNWIND loads and parallel per-file parsing; measure on Day 5.

## Migration paths (added after CLAUDE.md update)
`lma/paths/` holds the `MigrationPath` protocol (info + `load_rule_pack()` +
`verification_profile()`), a metadata-only catalogue of B1/B2/B3/F1/F2 and an empty
registry. `lma/targets/` is an empty package. The workspace manifest has an optional
`migration_path: {backend, frontend}` at project level with per-repo overrides, validated
against path kind and repo language. Discovery ignores it. No rule packs or generators yet.
