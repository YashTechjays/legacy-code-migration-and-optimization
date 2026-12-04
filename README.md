# Legacy Migration Agent (LMA)

Reverse-engineers multi-repo legacy PHP / .NET systems into a knowledge graph and migrates
them to FastAPI + React. Project rules and architecture: `CLAUDE.md`. Week 1 plan: `docs/week1-plan.md`.

## Quick start

```bash
cp .env.example .env      # set passwords + ANTHROPIC_API_KEY
make install              # uv sync (Python 3.12, .venv)
make up                   # Neo4j :7474/:7687, Postgres+pgvector :5433
make verify               # ruff + mypy + pytest
```
