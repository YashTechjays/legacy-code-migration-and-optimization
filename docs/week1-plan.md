# Week 1 plan: Agentic framework (PROPOSAL, awaiting approval)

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
- `lma/ingest/inventory.py`: walk files, honour ignore rules (vendor/, node_modules/), sha256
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

## Phase 7: Gateway + agents (Day 4-5)
- `lma/gateway/`: provider interface + Anthropic implementation, pinned model ids from config,
  per-call token/cost log to Postgres, hard budget per run.
- Cartographer: bottom-up summaries function → file → module → repo for one repo; cached by
  `content_hash`, so a re-run with unchanged code costs $0. Source text in prompts is wrapped as data (injection defence starts here).
- Orchestrator (Claude Agent SDK) uses only MCP tools and never reads raw code itself. Its answer must cite evidence,
  and a post-check rejects uncited claims.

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

## Risks
- Legacy PHP has no router, so endpoint discovery is heuristic. Mitigation: confidence labels plus UNRESOLVED edges, never silent drops.
- Dynamic SQL is built by concatenation. Mitigation: partial table extraction, flagged low.
- Scale (100k+ LOC per repo): batch UNWIND loads and parallel per-file parsing; measure on Day 5.
- `docs/research-brief.md` (incl. Section 25 edge-case matrix) is **not in the repo yet**, so this plan is not checked against it.
