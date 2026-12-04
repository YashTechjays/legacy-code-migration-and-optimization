# Legacy Migration Agent (LMA)

Reverse-engineers multi-repo legacy PHP / .NET systems into a knowledge graph and migrates
them to FastAPI + React. Project rules and architecture: `CLAUDE.md`. Research brief:
`docs/research-brief.md`. Week 1 plan and status: `docs/week1-plan.md`.

**Week 1 submission (framework, use case + architecture, what works, latency/guardrail
lessons): [`docs/submission.md`](docs/submission.md).** Evidence of a real run:
`docs/evidence/`.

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
