# Demo script: Legacy Migration Agent, demo slice (10 min + Q&A)

One terminal, font large, window at least 140 columns wide. Every command runs from the
repo root. Numbers in brackets come from rehearsal runs on 2026-12-04.

## 30 minutes before

```bash
cd "Legacy code migration"
make up                                  # Neo4j + Postgres (Docker), waits until healthy
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
uv run lma doctor                        # expect 3x OK: Neo4j/project 'demo', Claude Code login
make demo                                # warm-up run (fills prompt caches), ~60 s
clear
```

- If doctor prints `FAIL Claude Code login`: run `claude`, log in, then rerun doctor.
- Keep `demo-targets/EXPECTED.md` open in an editor tab. Optional: Neo4j Browser at
  http://localhost:7474 (user `neo4j`, password from `.env`, never shown on screen).

## Live (10 min)

### 0:00-1:00 The problem
Command: `find demo-targets -type f -not -name '*.md' | sort`

Say:
- "These are three legacy PHP repos that share one MySQL database. shop-web is a 2008-style
  checkout using `mysql_*`. billing-api is an invoice endpoint behind an Apache rewrite.
  reports is a nightly cron job."
- "Nothing documents how they connect. The agent's job is to answer questions about the
  whole system, with evidence, before anyone migrates a line."
- "We wrote this synthetic code ourselves so we know the right answers, which are in
  EXPECTED.md. They seed our Week 3 eval set."

### 1:00-2:30 Ingest: deterministic, no LLM
Command: `make demo`. Section 1 prints straight away; keep talking while section 2 runs.

Point at the counts table: 3 repos, 11 files, 18 functions, 4 endpoints, 3 tables,
3 cross-repo links (1 HTTP + 2 shared tables), 1 UNRESOLVED edge.

Say:
- "tree-sitter parses the PHP and sqlglot parses the SQL. The facts go into a Neo4j
  knowledge graph. Parsing and linking take about 0.06 s; the whole ingest takes under 1 s."
- "Linking found `curl_init(BILLING_URL . '/api/invoice')` in shop-web. It resolved the
  constant and matched it, through billing-api's `.htaccess` RewriteRule, to the invoice
  endpoint in another repo."
- "One call is `$handler($order_id)`, a function name built at runtime. We don't drop it
  or guess it. It is stored as an UNRESOLVED edge."
- "Principle: parsers extract facts and the model only interprets them. The graph is the
  memory, not the model's context window."

### 2:30-6:00 The agent, with the live trace
Section 2 streams three questions. For each one, point at:
- the `session:` line: model `claude-opus-5-5`, **only 4 tools**, `api key source: none`
  (it runs on the Claude Code login, not an API key)
- each `tool ...` line: tool name, arguments, result size, **latency in ms**
  [7-160 ms per tool call], evidence spans
- the `citation check` line: every citation is matched against spans the tools actually
  returned
- `question totals`: seconds, tool calls, turns, tokens [Q1 ~9-18 s, Q2 ~25 s,
  Q3 ~22 s; 6k-44k tokens per question]

Q1, "What touches the orders table?": shop-web writes (checkout.php:12); billing-api
(invoice.php:6) and reports (daily_revenue.php:5-6) read. "Compare with EXPECTED.md: it matches."

Q2, "Trace checkout": checkout.php → place_order → INSERT orders → request_invoice →
HTTP POST → billing-api `.htaccess:2` → create_invoice → reads orders, writes invoices;
reports depends on both tables. Point at `1 redacted {'assignment': 1}` on the
`search_code` line: "checkout.php has a hard-coded API key. It was redacted before the
model saw it, and the answer says 'value redacted'."

Q3, "What does notify_customer() call?": the right answer is **unknown**. Say: "This is
the test that matters. The function name is built from a session value at runtime. The
agent says it can't be resolved statically and cites notify.php:5. It names
notify_by_email and notify_by_sms only as 'possible, not proven'. It does not guess."

If a `citation check ... REJECTED` → `retrying once` appears (it often does on one
question), say: "That's the guardrail. The first draft had a claim with no citation, so
it was rejected and the agent fixed it."

End of run: the summary table shows 3/3 verified [wall ~56-70 s], then
`trace saved to runs/<timestamp>.jsonl`.

### 6:00-7:30 Guardrails, on purpose
If no retry happened live, force one:
```bash
uv run lma ask -p demo "What touches the orders table, across all repos?" --reject-first
```
Say: "This is a drill flag that rejects the first answer regardless, so you can watch the
reject-and-retry-once path. A real rejection is the same code path."

Then name the guardrails out loud:
1. **Read-only**: the agent gets 4 graph tools and nothing else (no Bash, no file
   edit, no other MCP servers, no user settings). A PreToolUse hook denies any other tool.
   Neo4j queries run in read access mode, and we never write to client source.
2. **Citations**: an answer with no citations, or with a citation no tool returned, is
   rejected and retried once. If it still fails it is shown in red as unverified.
3. **Secrets**: the question and every tool result are redacted before any model call.
   The standalone MCP server (`lma mcp --demo`) redacts too.
4. **Unknown beats a guess**: unresolved edges are first-class data.

### 7:30-8:30 The trace file
```bash
ls -t runs/*.jsonl | head -1
jq -c 'select(.event=="tool_call") | {tool, args, result_chars, latency_ms, redactions}' "$(ls -t runs/*.jsonl | head -1)"
jq -c 'select(.event=="answer") | {question, accepted, retried, total_tokens, seconds}' "$(ls -t runs/*.jsonl | head -1)"
```
Say: "Every run is logged as JSONL: each tool call with arguments, size and latency, each
citation check, and tokens and time per question. Tool results stay out of the log, so no
client code ends up in it. These files feed the Week 3 evals and cost tracking."

### 8:30-9:15 (optional) The graph
Neo4j Browser:
```cypher
MATCH p=(f:Function {project_id:'demo'})-[:CALLS_HTTP]->(e:Endpoint)<-[:EXPOSES]-(h) RETURN p
MATCH (t:DbTable {project_id:'demo'})<-[r:READS|WRITES]-(f) RETURN t, r, f
```

### 9:15-10:00 Lessons and what's next
- **Latency**: graph tools are cheap [ms]. Time goes to model turns, about 2-4 s each.
  The levers are fewer turns (better tool descriptions, one composite tool), lower effort
  for simple questions, and prompt caching (already most of the input tokens).
- **Guardrail lesson**: the citation check caught real uncited summary sentences. Tightening
  the prompt halved retries, and the check stays as the backstop.
- **Model-agnostic**: `LMA_LLM_PROVIDER` switches between the Claude Code login (default),
  an API key and Bedrock/Vertex without code changes.
- **Next**: real legacy PHP repos, the .NET (Roslyn) adapter, hierarchical summaries, and the
  50+ question eval set seeded from EXPECTED.md.

## If something breaks
| Symptom | Fix |
|---|---|
| `Neo4j is not reachable` | `make up`, then `uv run lma ingest demo-targets/` |
| `AUTH: ... run claude and log in` (exit 3) | run `claude`, log in, `uv run lma doctor` |
| `ANTHROPIC_API_KEY was set in the shell; ignored` | harmless; `unset ANTHROPIC_API_KEY` |
| `model: ...` rate limit or server error (exit 2) | rerun once; else play the fallback recording |
| Too slow | `LMA_EFFORT=medium make demo` |
| No answers, only counts | `make demo ARGS=--no-llm` shows the deterministic part only |

## Command reference
```bash
uv run lma ingest demo-targets/          # graph + counts (no LLM)
uv run lma ask -p demo "question"        # one question, live trace
uv run lma mcp -p demo --demo            # the same 4 tools over stdio MCP for Claude Code
make demo                                # ingest + the 3 demo questions
```
