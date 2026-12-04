# Legacy Migration Agent (LMA)

Reverse-engineers multi-repo legacy PHP / .NET systems into a knowledge graph and migrates
them to FastAPI + React. Project rules and architecture: `CLAUDE.md`. Research brief:
`docs/research-brief.md`. Week 1 plan and status: `docs/week1-plan.md`.

## Quick start

```bash
make install              # uv sync (Python 3.12, .venv)
# .env holds generated local DB passwords; add ANTHROPIC_API_KEY=... yourself (never commit)
make up                   # Neo4j :7474/:7687, Postgres+pgvector :5433
make verify               # ruff + mypy --strict + pytest (unit)
make test-int             # Neo4j integration tests
```

## Demo (synthetic 3-repo legacy system, `tests/fixtures/acme`)

```bash
make demo ARGS=--no-llm   # parse -> graph -> cross-repo links -> deterministic trace
make demo                 # ... plus the orchestrator's cited answer (needs ANTHROPIC_API_KEY)
uv run lma ask -p acme "Which repos write to the invoices table?"
```

Other commands: `lma analyse <manifest.yaml>`, `lma links -p <project>`,
`lma trace -p <project> <entry>`, `lma mcp -p <project>` (also registered in `.mcp.json`
so Claude Code can query the graph).
