# Demo script: Legacy Migration Agent, demo slice (10 min + Q&A)

One terminal, font large, window at least 140 columns wide. Every command runs from the
repo root. Numbers in brackets come from rehearsal runs on 2026-12-04.

Architecture in one line: **LangGraph workflow** (planner → cartographer → contract →
answerer, Postgres checkpoints) on top of a **framework-free core** (knowledge graph, MCP
server, model gateway). The answerer's **worker** is swappable: ClaudeSDKWorker (Claude
Agent SDK) or GenericWorker (LangGraph ReAct, any model), and both use the same MCP tools.

## 30 minutes before

```bash
cd "Legacy code migration"
make up                                  # Neo4j + Postgres (Docker), waits until healthy
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
uv run lma doctor                        # expect 3x OK: Neo4j/project 'demo', Claude Code
                                         #   login, Postgres (workflow checkpoints)
make demo                                # warm-up run (fills prompt caches), ~60-65 s
# for the optional real-code segment: both workspaces fetched + sidecar image built
ls workspaces/oscommerce workspaces/eshop-legacy && docker image inspect lma-roslyn:1 >/dev/null && echo ok
clear
```

- If doctor prints `FAIL Claude Code login`: run `claude`, log in, then rerun doctor.
- **Record the fallback** (once, 2 min): macOS Cmd+Shift+5 → "Record Selected Portion" →
  the terminal → `make demo` → stop. Save as `lma-demo-fallback.mov` on the desktop (not in
  the repo). The warm-up run's trace is also a fallback: see "If something breaks".
- Keep `demo-targets/EXPECTED.md` open in an editor tab. Optional: Neo4j Browser at
  http://localhost:7474 (user `neo4j`, password from `.env`, never shown on screen).

## Live (10 min)

### 0:00-1:00 The problem
Command: `find demo-targets -type f -not -name '*.md' | sort`

Say:
- "These are three legacy PHP repos that share one MySQL database. shop-web is a 2008-style
  checkout using `mysql_*`. billing-api is an invoice endpoint behind an Apache rewrite.
  reports has a nightly cron job and a monthly revenue report built on a SQL view and a
  stored procedure, plus a month of query stats."
- "Nothing documents how they connect. The agent's job is to answer questions about the
  whole system, with evidence, before anyone migrates a line."
- "We wrote this synthetic code ourselves so we know the right answers, which are in
  EXPECTED.md. They seed our Week 3 eval set."

### 1:00-2:30 Ingest: deterministic, no LLM
Command: `make demo`. Section 1 prints straight away; keep talking while section 2 runs.

Point at the counts table: 3 repos, 16 files, 19 functions, 5 endpoints, 3 tables,
views / procs / reports 1 / 1 / 2, 3 cross-repo links (1 HTTP + 2 shared tables),
1 UNRESOLVED edge.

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

### 2:30-6:30 The workflow, with the live trace
Section 2 starts with one line showing each node's worker:
`planner=deterministic · cartographer=deterministic · contract=deterministic ·
answerer=claude_sdk:claude-opus-5-5 · checkpointer postgres`.
Why this framework (30 s, the evaluators ask): "We picked LangGraph because migration work
needs an explicit, auditable workflow, durable checkpoints for long runs, human approval
gates, a capped retry loop, and a different model per step. Most of our steps are not LLM
calls at all. Agent-centric frameworks like CrewAI push every step into an LLM agent. The
Claude Agent SDK is the best inner loop, so it's our default worker, not the orchestrator.
Full comparison: docs/submission.md section 2."
Say: "LangGraph is the top level. Planning and the per-repo and cross-repo briefings are
plain graph queries, which take milliseconds and cost no tokens. Only the answerer uses a
model, through a worker. Every step is checkpointed to Postgres, so a run can be resumed or
paused for human approval."

For each question, point at:
- `▶ planner` → `→ cartographer` → `▶ contract` → `▶ answerer`: **node transitions**, with
  the routing reason, e.g. `→ contract (cross-repo: tables orders; question wording)`,
  and `done in N ms` per node [planner/cartographer/contract 8-44 ms each]
- indented `tool ...` lines under the answerer: **MCP tool calls**, with tool, arguments,
  result size, latency [12-32 ms], and evidence spans
- `citation check ... PASS n/n`, then `→ END (accepted)`
- `question totals`: path, seconds, tool calls, model turns, tokens [10-20 s and
  9k-22k tokens per question; the whole run takes ~60-65 s]

Q1, "What touches the orders table?": shop-web writes (checkout.php:12); billing-api
(invoice.php:6) and reports (daily_revenue.php:5-6) read. "Compare with EXPECTED.md: it matches."

Q2, "Trace checkout": checkout.php → place_order → INSERT orders → request_invoice →
HTTP POST → billing-api `.htaccess:2` → create_invoice → reads orders, writes invoices;
reports depends on both tables. If a tool line shows `· 1 redacted`, point at it: "a
hard-coded API key was redacted before the model saw it". It only appears when the model
pulls source text, so don't promise it here; the secrets drill below shows it every time.

Q3, "What does notify_customer() call?": the planner routes **planner → cartographer →
answerer** and skips contract ("single repo: shop-web"). That shows the graph is routed,
not a fixed pipeline. The right answer is **unknown**. Say: "This is the test that
matters. The function name is built from a session value at runtime. The agent says it can't be resolved statically and cites notify.php:5. It names
notify_by_email and notify_by_sms only as 'possible, not proven'. It does not guess."

Q4, "Why is the monthly revenue report slow and how would you optimize it?": the
optimization track. Route **planner → cartographer → answerer** (single repo: reports), and
**one** tool call: `analyze_report` [~32 ms]. Point at:
- the chain: report registry → `monthly_revenue.php` → `CALL sp_monthly_revenue_report` →
  view `v_monthly_revenue` → `orders`, `invoices`, every hop cited
- the stats: 2,140 calls × 9.2 s avg, p95 18.4 s, 4.8M rows examined for 12 rows sent;
  #1 of 2 reports by calls × avg_ms. Say: "The stats are labelled synthetic; on a real
  client they come from Query Store, performance_schema or pg_stat_statements."
- the causes, with line citations: the cursor and a query per row, the correlated subquery,
  `DATE_FORMAT()` on the date column, `NOW()`, and no index on `invoices.order_id` or
  `orders.created_at`
- the proposals in ladder order (rewrite → index → summary table → Redis cache keyed by
  user/role/tenant → pre-generated blob → async job), each with an estimated gain. The
  cache invalidation hooks are found through the graph: `place_order` (shop-web) and
  `create_invoice` (billing-api).
Say: "These are recommendations only. Nothing touched a database. Each one has to pass parity
tests (identical results) and a before/after benchmark on a sandbox copy before anyone
accepts it. The parser finds the problems, the graph knows the chain, and the model only
explains it." [~20 s, ~16k tokens]

If a `citation check ... REJECTED` → `→ answerer (citation check failed: retry once)`
appears, say: "That's the guardrail, and it's a real edge in the graph. The answer is
rejected and the graph loops back to the answerer once."

End of run: the summary table shows path, verified, tools, tokens and seconds per question
[4/4 verified, wall ~60-65 s], then `trace saved to runs/<timestamp>.jsonl`.

### 6:30-7:45 Guardrails, on purpose
If no retry happened live, force one:
```bash
uv run lma ask -p demo "What touches the orders table, across all repos?" --reject-first
```
Say: "This is a drill flag that rejects the first answer regardless, so you can watch the
retry edge: `answerer → answerer (citation check failed: retry once)`. A real rejection
takes the same edge." [~26 s]

Secrets drill (no model, ~1 s each, always the same output):
```bash
sed -n 8p demo-targets/shop-web/checkout.php                            # the fake key on disk
uv run lma tool -p demo search_code '{"query": "checkout_api_key"}'     # what the model sees
```
Say: "`lma tool` calls the same MCP server the agent uses. The key comes back as
`[REDACTED:secret]`, and the footer says `1 redacted`. The raw value never reaches a model."

Then name the guardrails out loud:
1. **Read-only**: the worker gets 5 MCP graph tools and nothing else (no Bash, no file
   edit, no other MCP servers, no user settings). A PreToolUse hook denies any other tool.
   Neo4j queries run in read access mode, and we never write to client source.
2. **Citations**: an answer with no citations, or with a citation no tool returned, is
   rejected and retried once. If it still fails it is shown in red as unverified.
3. **Secrets**: the MCP server redacts every tool result, and the question and briefings
   are redacted too, all before any model call.
4. **Unknown beats a guess**: unresolved edges are first-class data.

### 7:45-8:30 The trace file
```bash
F=$(grep -l '"event": "answer"' runs/*.jsonl | tail -1); echo "$F"   # newest run with answers
jq -c 'select(.event=="node_end" or .event=="route") | {event, node, from: .frm, to, ms, reason}' "$F"
jq -c 'select(.event=="tool_call") | {node, worker, tool, args, result_chars, latency_ms}' "$F"
jq -c 'select(.event=="answer") | {question, accepted, path, total_tokens, seconds}' "$F"
```
(`F` skips skipped or failed runs, which also leave a small trace file.)
Say: "Every run is logged as JSONL: node transitions and routing reasons, each tool call
with its node, worker, arguments, size and latency, each citation check, and tokens and
time per question. Raw tool results are not logged, only their size and evidence spans;
the final answers are. These files feed the Week 3 evals and cost tracking."

### 8:30-9:15 (optional) The graph
Neo4j Browser:
```cypher
MATCH p=(f:Function {project_id:'demo'})-[:CALLS_HTTP]->(e:Endpoint)<-[:EXPOSES]-(h) RETURN p
MATCH (t:DbTable {project_id:'demo'})<-[r:READS|WRITES]-(f) RETURN t, r, f
MATCH p=(r:Report {project_id:'demo', name:'monthly_revenue'})-[:DEPENDS_ON|CALLS*1..5]->(x) RETURN p
```

### (optional, ~1 min, replaces the graph segment) Real legacy code, not our fixtures
```bash
uv run lma ingest real-targets/oscommerce      # osCommerce 2.3.4: 702 PHP files, 3 apps, ~5 s
uv run lma ingest real-targets/eshop-legacy    # MS eShop: MVC + Web Forms + WCF, Roslyn, ~4 s
```
Say: "This is the same pipeline on real open-source legacy code, fetched read-only at a pinned commit:
- 0 parse errors;
- 41 tables shared between osCommerce's three apps, and 0 HTTP links, which is correct because they share a database;
- for eShop, EF table mappings across three different .NET stacks.

Real code broke 13 things that our fixtures never showed, several of them silently. Each one is fixed and has a test."
Don't run `lma ask` on these live (20–55 s each). The answers and traces are in
`docs/real-repo-run.md` and `docs/evidence/oscommerce|eshop-legacy/`.

### (optional, if a key is set) Same questions, different model
```bash
make demo ARGS="--worker generic --model openai:gpt-5.1"     # or gemini:..., ollama:qwen3
```
Say: "Same workflow, same MCP tools, same citation check. Only the answerer's worker
changed, to a LangGraph ReAct agent through the gateway. This is how Week 3 compares
models." Without the provider key in `.env` it prints `skipped: OPENAI_API_KEY not found`
and exits cleanly. Don't run it live unless you've rehearsed it.

### 9:15-10:00 Lessons and what's next
- **Latency**: graph tools are cheap [ms]. Time goes to model turns, about 2-4 s each.
  The levers are fewer turns (better tool descriptions, one composite tool), lower effort
  for simple questions, and prompt caching (already most of the input tokens).
- **Guardrail lesson**: the citation check caught real uncited summary sentences. Tightening
  the prompt halved retries, and the check stays as the backstop.
- **Architecture**: LangGraph orchestrates; the core (graph, MCP server, gateway) imports no
  framework (a test enforces it), so frameworks or models can change without touching
  discovery.
- **Deterministic first pays off**: moving planning and briefings into graph-query nodes
  cut the run from ~60 s to ~45 s, and first-attempt citation passes went from 1/3 to 3/3
  (now 4/4 with Q4). Q4 needs one tool call because `analyze_report` does the analysis
  deterministically; the model only explains it.
- **Model-agnostic**: workers are chosen per node (`--worker`, `--model`,
  `LMA_NODE_WORKERS`). The Claude worker runs on the Claude Code login (or an API key,
  Bedrock or Vertex); the generic worker runs on any OpenAI-compatible or Anthropic model,
  including self-hosted.
- **Real code**: osCommerce (PHP) and eShopModernizing (.NET) both ingest with 0 parse
  errors, and the agent's answers match hand-checked ground truth (4/4, every citation valid).
  On real repos, tokens grew before milliseconds did; focused briefings cut one question from
  192k to 67k tokens.
- **Next**: hierarchical summaries, compact tool results, WCF service-reference linking, and
  the 50+ question eval set seeded from the EXPECTED.md files.

## Optional: the web page instead of the terminal

`make ui` opens http://127.0.0.1:8420. Start it after the warm-up `make demo`, in a
second terminal, and keep the terminal demo as the main path.
- Same workflow and trace, shown as a diagram and a timeline. Good for the Q3 (dynamic
  call) and demo-secret (guardrail retry + redaction) cases.
- Click a citation to show the exact source lines: the strongest "every claim is evidence" moment.
- Scorecard: agent vs. graph only, with the same checks as `lma eval`. The **Golden set**
  tab shows 12/13 vs 1/13.
- If the model is down: pick the case and press **Recorded run** (no model call).
- After an answer, **Show in graph** switches to the Graph tab with the cited nodes and
  edges highlighted (e.g. Q3: checkout → place_order → notify_customer → `$handler`, red
  and dashed = UNRESOLVED). Click a box: every connection with its file:line evidence.
- Rehearsal on 2026-12-05: demo-dynamic-call 14.1 s, 12/12 citations, pass (baseline fail);
  demo-secret 28.4 s, attempt 1 rejected, attempt 2 13/13, pass, secrets redacted.

## If something breaks
| Symptom | Fix |
|---|---|
| `Neo4j is not reachable` | `make up`, then `uv run lma ingest demo-targets/` |
| `AUTH: ... run claude and log in` (exit 3) | run `claude`, log in, `uv run lma doctor` |
| `ANTHROPIC_API_KEY was set in the shell; ignored` | harmless; `unset ANTHROPIC_API_KEY` |
| `model: ...` rate limit or server error (exit 2) | rerun once; else play the fallback recording or use the no-model fallbacks below |
| Q4 answer fails or the model is down | no-model fallbacks below |
| Too slow | `LMA_EFFORT=medium make demo` |
| No answers, only counts | `make demo ARGS=--no-llm` shows the deterministic part only |
| `Postgres (checkpointer) is not reachable` | `make up`, or `make demo ARGS="--checkpointer memory"` |

No-model fallbacks (copy as-is):
```bash
# a committed full run (works even if runs/ is empty): 4/4 verified, 60.6 s
jq -r 'select(.event=="answer") | "\n## " + .question + "\n" + .answer' docs/evidence/make-demo-run.jsonl
# the newest full `make demo` run's verified answers (4 questions), from its trace file
jq -r 'select(.event=="answer") | "\n## " + .question + "\n" + .answer' "$(grep -l '"questions": 4' runs/*.jsonl | tail -1)"
# Q4's analysis straight from the tool (chain, stats, smells, ranked proposals)
uv run lma tool -p demo analyze_report '{"report_name": "monthly revenue"}'
```

## Command reference
```bash
uv run lma ingest demo-targets/          # graph + counts (no LLM)
uv run lma ask -p demo "question"        # one question through the workflow, live trace
uv run lma ask -p demo "question" --approve        # human approval gate after the planner
uv run lma ask -p demo "question" --worker generic --model ollama:qwen3   # model swap
uv run lma mcp -p demo --demo            # the same 5 tools over stdio MCP (.mcp.json: lma-demo)
uv run lma tool -p demo <tool> '<json>'  # one tool call through the MCP server, no LLM
uv run lma doctor                        # Neo4j, Claude Code login, Postgres
make demo                                # ingest + the 4 demo questions
make ui                                  # demo web page on http://127.0.0.1:8420
```
