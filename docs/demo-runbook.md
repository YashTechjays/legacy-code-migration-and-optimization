# Show & Tell runbook: acme fixture walkthrough (older)

> **For the live demo use [demo-script.md](demo-script.md)** (`make demo`: demo-targets/,
> Agent SDK on the Claude Code login). This page covers the earlier acme walkthrough, which
> answers through the Messages-API gateway and needs `LMA_LLM_PROVIDER=anthropic` and an API key.

## Warm-up (when your batch is drawn: 15-30 min heads-up)
```bash
cd "Legacy code migration"
make up                          # Neo4j + Postgres containers
uv run lma demo-acme --no-llm >/dev/null   # (re)load the acme graph
LMA_LLM_PROVIDER=anthropic uv run lma doctor -p acme   # OK for Neo4j and the API key
```
Open Neo4j Browser at http://localhost:7474 (user `neo4j`, password from `.env`) in a tab.

## Live flow (two terminals side by side: left = output, right = trace)
| min | Show | Command |
|---|---|---|
| 0-1 | Problem: 3 legacy PHP repos, one shared MySQL DB, HTTP calls between them | `tree tests/fixtures/acme -L 2` |
| 1-3 | Deterministic discovery, no LLM: parse -> graph -> links | `uv run lma analyse tests/fixtures/acme/manifest.yaml` then `uv run lma links -p acme` |
| 3-5 | Cross-repo trace (checkout -> HTTP -> billing -> invoices; nightly-jobs coupling) | `uv run lma trace -p acme shop-web/checkout.php` |
| 5-9 | Agent answer with live tool-call trace + citation check | `uv run lma -v ask --engine gateway -p acme "Where is order checkout handled and what does it touch across repos?"` |
| 9-10 | Guardrails: unresolved links surfaced, secrets redacted, path jail, budget | `uv run lma -v ask --engine gateway -p acme "Which cross-repo links could not be resolved statically?"` |

Point at in the trace: `llm_call` (turn, latency_ms, tokens, cost_usd), `tool_call`
(tool, args, latency_ms, evidence count), `agent_loop_done` (turns, total cost, redactions),
then the footer: `citation check PASS: n/n citations match tool evidence`.

Optional visual (Neo4j Browser):
```cypher
MATCH p=(f:Function {project_id:'acme'})-[:CALLS_HTTP]->(e:Endpoint)<-[:EXPOSES]-(h) RETURN p
MATCH (t:DbTable {project_id:'acme', name:'invoices'})<-[r:READS|WRITES]-(f) RETURN t, r, f
```

## Fallback recording (mandatory, 2 min)
1. Run the warm-up, then `clear` both terminals.
2. macOS: Cmd+Shift+5 -> "Record Selected Portion" -> select both terminals.
3. Run rows 3-5 and 5-9 above (skip the narration; ~2 min).
4. Save as `lma-demo-fallback.mov`; keep it on the desktop, not in the repo.

## If something breaks live
- Neo4j down: `make up`, then `uv run lma demo-acme --no-llm`.
- Rate limit / API error: the CLI prints `model gateway: ...` and exits 2. Switch to the recording.
- Slow answer: lower effort for the session with `LMA_EFFORT=medium uv run lma -v ask ...`.
