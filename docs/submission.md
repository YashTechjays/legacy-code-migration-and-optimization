# Week 1 submission: Legacy Migration Agent (LMA)

Every number in this document comes from a real run whose trace is committed in
`docs/evidence/` (the demo in `make-demo-run.jsonl`, real legacy repos in `oscommerce/` and
`eshop-legacy/`). To reproduce it: `make up && make demo`. The expected
answers are written down beforehand in `demo-targets/EXPECTED.md`.

Contents:
1. Framework used
2. Why this framework: the decision and the alternatives
3. Real-time use case and architecture
4. What's working
5. Latency lessons
6. Guardrail lessons
7. Honest gaps and next steps

---

## 1. Framework used

**LangGraph** runs the workflow. A **custom MCP server** provides the tools. The step that
writes the answer uses one of two interchangeable workers:

| Layer | What we use | Where in the repo |
|---|---|---|
| Workflow | **LangGraph** `StateGraph` with conditional edges, a retry edge, the `interrupt()` approval gate, and a Postgres checkpointer (`langgraph-checkpoint-postgres`) | `lma/agents/workflow/graph.py`, `session.py` |
| Worker A (default) | **Claude Agent SDK** on the local Claude Code login (subscription, no API key) | `lma/agents/workers/claude_sdk.py` |
| Worker B (other models) | **LangGraph ReAct agent**: any model through our gateway (OpenAI, Gemini, Bedrock, self-hosted OpenAI-compatible or Ollama) | `lma/agents/workers/generic.py` |
| Tools | **Custom MCP server** (Python `mcp` SDK, FastMCP): 5 read-only tools | `lma/mcp_server/` |
| Knowledge | **Neo4j 5** (code graph), **Postgres + pgvector** (checkpoints; embeddings later) | `lma/graph/`, `infra/docker-compose.yml` |

In the form: **LangGraph**, plus **Custom MCP** if more than one choice is allowed.

---

## 2. Why this framework: the decision and the alternatives

### 2.1 What the problem demands
LMA reverse-engineers large legacy systems: many repos, more than 100k lines each, PHP and
.NET. It then migrates them while keeping every feature and business rule. The research
brief (`docs/research-brief.md`) and the project rules (`CLAUDE.md`) set these hard
requirements for orchestration:

| # | Requirement | Why it matters here |
|---|---|---|
| R1 | **Deterministic first.** Parsers and graph queries produce the facts; an LLM only interprets them. | A migration that invents a dependency breaks production. Most steps must not be LLM calls at all. |
| R2 | **Explicit, inspectable control flow.** | Reviewers and clients must see which step ran, why, and in what order. Agents talking freely to each other can't be audited. |
| R3 | **Durable state across long runs.** | Migrating one repo takes hours to days. A crash or restart must resume, not start again. |
| R4 | **Human approval gates.** | The brief says "humans act at approval gates". Nothing risky goes ahead without sign-off. |
| R5 | **Model-agnostic, with a different model per step.** | Clients may require self-hosted models for their code. Week 3 must show the system survives a model swap. |
| R6 | **Loops with a retry limit.** | An uncited answer is rejected and retried exactly once; later, migrate, test, fix, retest. |
| R7 | **One toolset for every client.** | Our agents, Claude Code and future UIs must call exactly the same read-only tools. |
| R8 | **Python.** | The analysis stack is Python: tree-sitter, sqlglot, the Neo4j driver, FastAPI. |

### 2.2 Why LangGraph met them

| Req | How LangGraph meets it in our code |
|---|---|
| R1 | Graph nodes are plain Python functions. Planner, cartographer and contract are **deterministic Neo4j queries** that take 8–44 ms and need no LLM. Only the answerer calls a model. A role-based multi-agent framework would have pushed us to make every step an LLM "agent". |
| R2 | The workflow is an explicit `StateGraph`: `add_conditional_edges("planner", …)`, `("cartographer", …)` and `("answerer", …)` in `graph.py`. Every node transition is emitted to the trace as a `route` event with its reason, e.g. `"cross-repo: tables orders; question wording"`. |
| R3 | The **Postgres checkpointer** saves state after every node, one thread per question. `tests/integration/test_workflow_postgres.py` checks that state is saved; pausing and resuming with `--approve` against Postgres was tested by hand in rehearsal. |
| R4 | `interrupt({"plan": plan})` in the planner pauses the graph for a human. We resume with `Command(resume=True/False)`. Rejecting the plan ends the run cleanly. |
| R5 | The worker is chosen per node through config (`LMA_NODE_WORKERS`, `--worker generic --model …`). LangGraph doesn't care which model a node uses. |
| R6 | A conditional edge `answerer → answerer` with `MAX_ANSWER_ATTEMPTS = 2` gives exactly one retry. The cap is written into the graph, not left to the model. |
| R7 | LangGraph works with MCP through `langchain-mcp-adapters`, so the generic worker uses the **same MCP server** as the Claude worker. |
| R8 | Python first, mature, widely used, and open source (MIT). It isn't tied to one model or cloud vendor. |

### 2.3 Why not run everything on one framework?
We first planned a single Claude Agent SDK agent as the orchestrator. We changed this to
LangGraph on top with interchangeable workers, and recorded the change as the
"architecture decision" in `docs/week1-plan.md` and `CLAUDE.md`. The reasons:

- **The Claude Agent SDK is the best *inner loop* for code work.** It has a strong tool-use
  loop, native MCP support, built-in context handling, and it runs on the Claude Code
  login (no API key to manage, no key in `.env`). So it is the **default worker**.
- **But a single agent loop isn't a *workflow*.** It has no built-in durable checkpoints
  between our steps, no explicit graph for an auditor to read, and no clean way to run a
  different model in another step. Putting LangGraph on top gives us those, and keeps the
  SDK for what it does best.
- **The generic worker (LangGraph ReAct) exists for model independence.** It runs the same
  task through any provider using the same MCP tools. That serves self-hosted client
  constraints, and the Week 3 two-model evaluation compares the same graph and tools on
  two models.

### 2.4 Alternatives we considered

These are judged against *our* requirements, not as general rankings.

| Option | Why it didn't fit LMA as the top level |
|---|---|
| **CrewAI** | It's built around role-based agent "crews" that delegate to each other. Our steps are mostly deterministic queries (R1) with explicit routing (R2). We would have spent effort working against its agent-centric design. |
| **OpenAI Agents SDK** | A good agent loop built on handoffs between agents. Spiked on 11 Dec (`docs/evidence/framework-spike/`): our MCP tools and a Gemini model worked on the first try, and it can pause for approval and save the paused run. What did not fit: approval is per tool call, not one approval of a plan (R4); there is no explicit graph with routing reasons and a retry edge (R2, R6); tracing uploads to OpenAI by default and there is no cost cap (R5). The Week 1 version of this row said it had no saved state or approval pause; that was a paper judgement and was wrong. |
| **Google ADK** | Strong on Gemini and Google Cloud. Our clients deploy on Azure, AWS and self-hosted infrastructure. We wanted orchestration that is neutral about vendors (R5). |
| **LlamaIndex** | Best at retrieval over documents. Our "retrieval" is a code graph we build ourselves with parsers (R1), so its retrieval layer would duplicate Neo4j. |
| **Mastra** | TypeScript first. Our analysis stack is Python (R8). |
| **Microsoft Agent Framework** | A natural fit for .NET and Azure shops. LMA is a Python platform that must serve PHP and .NET clients alike, on any cloud. |
| **Custom orchestrator (no framework)** | We would have to build checkpointing, resume, interrupts and graph tracing ourselves, which is weeks of work LangGraph already provides. |
| **Custom MCP only** | MCP standardises *tools*, not *workflow*. We use it exactly for that (R7) and pair it with LangGraph for the workflow. |

### 2.5 How we limit framework lock-in
- **The framework stays at the edge.** `lma/ir`, `ingest`, `adapters`, `graph`,
  `mcp_server` and `gateway` never import LangGraph, LangChain or the Agent SDK.
  **`tests/unit/test_framework_boundary.py` enforces this.** If we ever switch
  orchestrators, only `lma/agents/` and the CLI change; the parsers, the graph and the
  tools stay.
- **Tools go through MCP, not a framework's own tool format.** The same server also works
  from Claude Code (`.mcp.json`) and any MCP client.
- **Workers sit behind one `Worker` protocol** (`lma/agents/workers/base.py`: `run(task,
  on_tool) -> WorkerResult`). Adding a third backend means adding one class.

### 2.6 Costs of this decision, stated honestly
- **A dependency constraint.** `langchain-mcp-adapters` requires `mcp<2`, so we moved the MCP
  server from mcp 2.x `MCPServer` to 1.x `FastMCP`. The tools are the same and only the
  server API changed.
- **Resume semantics to learn.** On resume, LangGraph re-runs the node that was
  interrupted, so our trace logged the planner and the approval prompt twice. We fixed it
  by detecting replay (`_is_replay` in `graph.py`) and added a regression test.
- **Two agent stacks to maintain** (the SDK and ReAct). We accept this because model
  independence is a requirement, not a nice-to-have.

---

## 3. Real-time use case and architecture

### 3.1 The use case
Engineers and leads on a legacy migration need to understand a system they didn't write:
many repos, no documentation, and business rules hidden in SQL and cron jobs. Today that
takes weeks of manual code reading before a migration estimate. LMA answers their questions
**live, in plain English, with an evidence trail anyone can check**:

| Question (from `make demo`) | What the engineer needs | What LMA returns |
|---|---|---|
| "What touches the `orders` table, across all repos?" | Blast radius of a schema change | Every reader and writer, by repo, file and line, including views and stored procedures that read it |
| "Trace checkout: what happens end to end?" | One flow across services | The chain from PHP page to `place_order` to an HTTP call to billing-api `/api/invoice` to `create_invoice` writing `invoices` |
| A question about the dynamic `$fn()` call | Where static analysis stops | "Can't be resolved statically", with candidates labelled *possible, not proven*, stored as an UNRESOLVED edge |
| "Why is the monthly revenue report slow and how would you optimize it?" | Performance work during the migration | Dependency chain, query stats, impact rank (1 of 2), the specific SQL problems by line, and 6 ranked proposals, each with an estimate and a citation; **recommendations only** |

**What "real-time" means here:**
- Answers come in **10–20 s** per question.
- The **trace streams live** while the agent works: each node transition and tool call
  (tool, arguments, latency) appears as it happens, so the audience and a reviewer can
  watch what it is doing.
- **Approval is interactive.** With `--approve`, a human accepts or rejects the plan before
  the agent spends any tokens.

**Who it serves:**
- delivery leads, for estimates and risk maps
- engineers, for impact analysis before changing code
- client DBAs, for slow-report fixes they can review and sign off

### 3.2 The architecture

```
 demo-targets/  (4 repos: shop-web, billing-api, reports, db schema; manifest.yaml)
      │  deterministic parsers: PHP (tree-sitter), SQL views/procs, crontab, .htaccess,
      │  report registry, query stats  ──>  one common IR (nodes + edges + evidence)
      ▼
 Linker: HTTP call -> route, shared tables, views/procs -> tables; unmatched -> UNRESOLVED
      ▼
 Neo4j knowledge graph  (every node/edge carries repo, path, line_start, line_end)
      ▼
 Read-only MCP server (5 tools; secret redaction; every result carries evidence)
   search_code · get_neighbourhood · find_db_usage · find_cross_repo_links · analyze_report
      ▼
 LangGraph StateGraph  (Postgres checkpoint after every node)
   planner ──(interrupt: approve?)──> cartographer ──(cross-repo?)──> contract ──> answerer
                                                     └────────────(no)──────────────┘   │
                                     answerer <──(citation check failed, 1st try)────────┤
                                                                         accepted ──> END
      ▼
 Worker for the answerer: ClaudeSDKWorker (default) | GenericWorker (any model)
      ▼
 Citation check against tool evidence ─> answer + live trace (runs/<ts>.jsonl)
```

### 3.3 What each part does and why
- **Parsers build one common IR.** The PHP adapter (tree-sitter), the SQL adapter (sqlglot) and the .NET adapter
  (a Roslyn sidecar in an offline, read-only container) all emit the same nodes and edges, so tools and agents don't care about the source language.
  Adding a language means adding an adapter, not changing the agent. Every IR node carries
  repo, path and line, and that is where citations come from.
- **The linker joins repos.**
  - Outbound HTTP URLs are normalised and matched to route definitions in other repos
    (`CALLS_HTTP`).
  - Shared tables connect writers in one repo to readers in another.
  - Views and procedures get `DEPENDS_ON` edges to their tables.
  - Anything unmatched becomes an `UNRESOLVED` edge. We surface it; we never drop it.
- **Neo4j** answers multi-hop questions such as "report → PHP → proc → view → table" in one
  Cypher query, in milliseconds.
- **The MCP server** is the agent's only access to the code. Its tools are read-only by
  construction, redact secrets before returning, and return `{results, evidence[]}` so
  every fact has a source.
- **The LangGraph nodes:**
  - **planner** finds the symbols, tables and repos mentioned in the question, decides
    whether the question spans repos, and pauses for approval if asked to.
  - **cartographer** builds a per-repo briefing: entry points, functions and tables in
    scope.
  - **contract** builds a cross-repo briefing: HTTP links, shared tables and unresolved
    calls. It is skipped for questions about one repo.
  - **answerer** is the only LLM step. Its worker calls the MCP tools and writes the
    answer. A citation checker then verifies that every `[repo/path:Lx-Ly]` in the answer
    appears in the tool evidence. If not, the graph loops back once with the list of
    problems.
- **The trace** is one JSONL event per node start and end, route, tool call, citation
  check and answer, including tokens and the equivalent API cost.

### 3.4 One question end to end (Q4, from the evidence trace)
1. The **planner** finds the report `monthly_revenue` and sends the question on to the
   cartographer, then the contract node. Each step takes about 10–40 ms and needs no LLM.
2. The **answerer**, using the Claude Agent SDK, calls one tool:
   `analyze_report {"report_name": "monthly_revenue"}`, which takes **32 ms**.
3. The tool walks the graph: Report → `web/monthly_revenue.php` → `CALL sp_monthly_revenue_report`
   → view `v_monthly_revenue` → tables `orders` and `invoices`. It adds the query stats
   (2,140 calls, avg 9,200 ms, p95 18,400 ms) and ranks the report by calls × avg_ms: rank
   1 of 2. It lists the SQL problems by line: cursor loop, query in loop, correlated
   subquery, filters that can't use an index, `SELECT *`, `NOW()`. It then builds the
   optimization ladder: rewrite → index → summary table → Redis cache → pre-generate →
   async job. Each step carries evidence, an estimate labelled "needs benchmark", and a risk.
4. The model writes the answer in **2 turns**. The citation check finds **34/34 citations
   valid**, and the answer is accepted on the **first attempt in 20.4 s**.
5. The answer ends: *"nothing was run against or changed in any database."*

---

## 4. What's working

### 4.1 End-to-end results (`docs/evidence/make-demo-run.jsonl`)

| Q | Question | Wall | Tool calls | Turns | Tokens (cache read) | Citations | Attempts |
|---|---|---|---|---|---|---|---|
| 1 | What touches `orders`? | 10.6 s | 1 | 2 | 9,080 (5,423) | 18/18 | 1 |
| 2 | Trace checkout | 16.0 s | 5 | 6 | 21,539 (12,886) | 23/23 | 1 |
| 3 | Dynamic call | 13.3 s | 3 | 4 | 12,019 (6,354) | 15/15 | 1 |
| 4 | Slow monthly report | 20.4 s | 1 | 2 | 16,369 (6,784) | 34/34 | 1 |
| | **Total** | **60.6 s** | **10** | | | **90/90** | **4/4 first try** |

The last two full rehearsals were both clean: 64.8 s and 60.6 s, 4/4 accepted on the
first attempt, 0 rejections. Q4 run on its own passed on the first try 4 out of 4 times.

### 4.2 Correctness against ground truth
The expected answers were written in `demo-targets/EXPECTED.md` *before* the agent ran,
and the answers match them:
- Q1 names shop-web as the only writer and lists the readers in billing-api and reports.
- Q2 follows the HTTP hop into billing-api.
- Q3 refuses to guess the dynamic call.
- Q4 gives the right chain, stats and ranking.

Unit tests also pin the ground truth: `test_demo_targets.py` and
`test_acme_ground_truth.py`.

**Golden-set eval (`uv run lma eval`, 13 cases across 3 projects, code-based checks):**

| Run | Agent | No-agent baseline | Citations valid | Wall | Median per case |
|---|---|---|---|---|---|
| answerer-v6 | 10/13 | 1/13 | 285/285 | 248 s | 20.1 s |
| answerer-v7 (after fixing the worst failure) | **12/13** | 1/13 | 306/306 | 240 s | 17.4 s |

- The baseline is the deterministic graph briefing alone, scored with the same checks. It fails every
  "unknown", guardrail, negative and real-repo case, so the eval measures the agent and not just the parser.
- The one open miss is that osCommerce `orders` leaves out the "depends on configuration" caveat.
- Results, causes and fixes: `docs/evidence/evals/README.md`.

### 4.3 Capabilities demonstrated live

| Capability | How to show it |
|---|---|
| Ingest 4 repos into the graph with counts (files, functions, endpoints, tables, views, procedures, reports, cross-repo links, UNRESOLVED) | `make demo` (first screen) |
| Four questions through the LangGraph workflow with a live trace | `make demo` |
| Human approval gate, with Postgres checkpoint and resume | `uv run lma demo --approve` (answer n, then y) |
| Citation guardrail and its retry edge | `uv run lma demo --reject-first` (forces one rejection, then the retry passes) |
| Secret redaction, with no model needed | `uv run lma tool -p demo search_code '{"query":"checkout_api_key"}'` → `[REDACTED:secret]` |
| Same tools from Claude Code or any MCP client | `.mcp.json` → `lma mcp` over stdio, 5 read-only tools |
| Runs without a model (fallback) | `uv run lma demo --no-llm` and `lma tool … analyze_report` |
| Health check | `uv run lma doctor`: OK for Neo4j, Postgres and the Claude Code login |
| Model swap | `--worker generic --model <name>`. Verified end to end with a scripted model; a live run needs a provider key in `.env`, otherwise it skips cleanly. |

### 4.4 Engineering quality
- **126 unit tests** pass without Docker, a key or `.env`, in about 7 s from a fresh clone.
  **11 integration tests** run against real Neo4j, Postgres and the Roslyn sidecar image.
- `ruff check`, `ruff format --check` and **`mypy --strict`** are clean (`make verify`).
- Small commits, each tested. The architecture decision is recorded in `CLAUDE.md` and
  `docs/week1-plan.md`. The demo script, with fallbacks, is in `docs/demo-script.md`.

### 4.5 Real legacy code, not just our own fixtures
The same pipeline, tools and workflow were run on two open-source legacy systems. Each was
fetched read-only at a pinned commit, and none of their code is committed. Full write-up:
`docs/real-repo-run.md`.

| | osCommerce 2.3.4 (PHP 4/5 era) | eShopModernizing (.NET Framework) |
|---|---|---|
| Shape | 3 apps sharing one MySQL database | MVC 5 + Web Forms + WCF/WinForms, all EF6 |
| Size | 702 PHP files, 86,755 lines | 113 C# files |
| Parse errors | 0 (1 file needed the PHP 5 `$s{$i}` shim) | 0 (Roslyn semantic model, no build needed) |
| Parse + link | 4.1 s | 3.4 s |
| Graph | 7,265 nodes / 12,395 edges, 41 shared tables | 668 nodes / 933 edges, 32 endpoints, 3 shared tables |
| Agent answers vs hand-checked ground truth | 3/3 match, 96/96 citations valid | 1/1 match, 35/35 citations valid |

What the agent got right on real code:
- The osCommerce payment-module dispatch (`$GLOBALS[$this->selected_module]`) cannot be
  resolved statically. The agent said so, citing the dispatch line.
- On eShop, it told apart `Catalog` (mapped with `ToTable`, static) from `catalogitems` (EF
  convention, low confidence), and left "same physical table?" as **unknown**.

Real code exposed **13 issues** that our synthetic repos never showed: 8 in PHP and 5 in .NET.
Several of them would have given *silently wrong* answers rather than errors, for example:
- table names held in constants;
- writes made through a homegrown helper;
- a false HTTP link to an external site;
- a WinForms class mistaken for an MVC controller.

Each issue is fixed and has a unit test.

---

## 5. Latency lessons

**1. The model is where the time goes, not the graph or the tools.**
- MCP tool calls in the trace take **12–32 ms**.
- The deterministic nodes take **8–44 ms** (planner about 11 ms, cartographer 35–44 ms,
  contract about 8 ms).
- The answerer takes **10.5–20.4 s**.

So over 99% of each question is LLM time. *Lesson:* optimise **the number of model
turns**, not query speed. Keeping planner, cartographer and contract deterministic
(requirement R1) is also a latency decision: three extra LLM steps per question would add
several seconds each.

**2. One purpose-built tool beats many generic hops.**
Q2 uses generic tools (5 calls, 6 turns, 16.0 s), because the model walks the graph one
neighbourhood at a time. Q4 asks a harder question but uses `analyze_report`, which returns
chain, stats, rank and proposals in **one call (32 ms)**, so it finishes in **2 turns**.
Each model turn costs about 2–4 s, so collapsing a known multi-hop pattern into one tool is
the biggest latency win available. *Lesson:* when a question pattern repeats, give it a
dedicated deterministic tool.

**3. A rejected answer roughly doubles the time.**
In one rehearsal Q4 was rejected because one sub-bullet had no citation; the retry took it
from **about 20 s to 42 s**. The fix was to make the right output easy, not to retry
harder:
- every proposal now carries a ready-made `cite` field;
- prompt `answerer-v5` (now v6) asks for **one line per proposal, ending with its cite**, with no
  sub-bullets.

Since then Q4 passes on the first try **4/4**. *Lesson:* shape the tool output so a
correct, cited answer is the easiest one to write. Retries are a safety net, not a
strategy.

**4. Fail fast when a dependency is down.**
When Neo4j was down, the driver's built-in retries made the CLI hang for **about 30 s**
with noisy logs, which is fatal in a live demo. Now `GraphStore.check()` calls
`verify_connectivity()` before the workflow starts and stops **in seconds** with "run
`make up`". `lma doctor` checks Neo4j, Postgres and auth before anything runs.

**5. Prompt caching matters.**
On a warm run, **40–60% of each question's tokens are cache reads**: Q1 5,423 of 9,080,
Q2 12,886 of 21,539. The stable system prompt and tool definitions come first so they
cache. The demo script runs one warm-up `make demo` 30 minutes before presenting.

**6. On real repos, tokens grow before milliseconds do.**
On osCommerce, tools still answered in 30–105 ms and parsing took 4 s, but one question cost
**192k tokens / $0.88**, because the briefing listed 109 entry points and 200+ unresolved
includes. Briefings now put the lines relevant to the question first and cap each section
("... N more, call the tool"). That brought it to **67k / $0.35**, with the same answer and time.
*Lesson:* "one slice plus its neighbourhood" applies to our own prompts too, not only to client code.

**7. Measure everything, per question.**
Each answer event records wall time, turns, tool calls, tokens, cache reads and equivalent
API cost: $0.04–$0.10 per question, about $0.30 for all four. Every lesson above came from
reading these traces, not from guessing.

---

## 6. Guardrail lessons

**1. Enforce guardrails in code; prompts are a second layer.**
- **Read-only by construction:** the MCP server has no write tool, so the agent can't
  change code or data however it is prompted. The project rules also make the system
  read-only on client source and client databases.
- **Citation enforcement:** after every answer, a checker compares each
  `[repo/path:Lx-Ly]` with the evidence the tools actually returned. It reports
  `total/valid/invalid/uncited`. An uncited or invented citation is **rejected**, and the
  graph retries **once** with the problems fed back. If the retry also fails, it stops and
  says so; it never presents a bad answer as verified.
- **Redaction before any model call:** the MCP layer masks secrets (keys, passwords,
  tokens) in tool results before they reach any worker, so no model, Claude or otherwise,
  sees them.

**2. Make guardrails demonstrable without depending on the model.**
Redaction only shows in a live answer if the model happens to read the source line that
holds a secret, which is unreliable on stage. We added `lma tool`, which calls the same
MCP server in-process with no model and shows `[REDACTED:secret]` every time, with a
"N redacted" footer. *Lesson:* if a guardrail matters, provide a deterministic way to prove
it.

**3. "Unknown" is a feature, and it needs explicit support.**
For the dynamic `$fn()` call, static analysis can't know the target. The graph stores an
`UNRESOLVED` edge with the reason, the tools return it, and the prompt requires
candidates to be labelled *possible, not proven*. The answer says exactly that. *Lesson:*
the system needs a first-class way to represent what it doesn't know, or the model will
fill the gap with a guess.

**4. Optimization advice must not look like a change that was made.**
Every proposal from `analyze_report`:
- carries the status *"proposal only, not applied"*;
- labels its gain *"estimate, needs benchmark"*;
- states its risk;
- names the parity and benchmark checks it needs.

It also handles risks people tend to miss:
- cache keys include **tenant and role** (row-level security);
- `NOW()` in a view adds an **as-of date** to the key;
- cache invalidation names the exact writer functions from the graph (`place_order`,
  `create_invoice`).

Unit tests pin all of these labels.

**5. Human-in-the-loop must replay cleanly.**
LangGraph re-runs the interrupted node on resume, so our planner logged its start and the
approval request twice. Small as it looks, a duplicated approval in an audit trail is a
real problem. We now detect replay (`_is_replay`) and a regression test checks for it.
*Lesson:* test the approve and reject paths and the resume path, not only the happy path.

**6. Auth and secret hygiene.**
- The agent uses the **local Claude Code login**, so there is no API key in `.env`, code,
  logs or prompts.
- `lma doctor` **warns** if a stray `ANTHROPIC_API_KEY` would override the login.
- `.env` is gitignored.
- The committed evidence trace was checked for secrets, personal paths and emails before
  committing.

**7. The worst parser bugs are silent; only real code finds them.**
On osCommerce, table names live in constants (`"from " . TABLE_ORDERS`) and order writes go
through `tep_db_perform()`. Before the fixes, the graph showed 16 reads and 6 writes instead of 750 and 595.
That would not crash anything: the agent would simply have given a confident, cited,
**incomplete** answer. Citations prove that a claim is real, but not that the answer is complete.
*Lesson:* check graph counts against hand-checked ground truth for every new
codebase family (`real-targets/*/EXPECTED.md`). Week 3 evals add link recall for the same reason.

**8. Repo content is data, not instructions.**
Source text from client repos only reaches the model as tool results. The answerer prompt
makes the graph briefing and tool results its *only* source of truth ("no citation, no
claim"). This is the start of our prompt-injection defence,
and Week 2 extends it.

**9. Guardrails need evals too: ours rejected an honest answer.**
The golden set's negative case asks where refunds are processed; there is no refund code. The agent answered
correctly ("I couldn't find where refunds are processed"), but the citation check rejected that line twice,
because a statement that nothing was found has nothing to cite. Every honest "not found" answer would have failed.
- The fix is narrow: lines that only report an empty search are exempt, and positive claims still need a cite.
  Tests cover both directions.
- Result: 10/13 → 12/13 (`docs/evidence/evals/`).
- *Lesson:* a strict guardrail without an eval just moves the errors from false claims to false
  rejections. Measure both.

---

## 7. Honest gaps and next steps

| Gap | Plan |
|---|---|
| WinForms → WCF calls go through generated service-reference clients and aren't linked yet | Linker rule: `*ServiceClient` → `.svc` endpoint. Also read EDMX and `.config` connection strings to decide "same physical table?" |
| No real *HTTP-linked* PHP family yet (osCommerce apps share a database, not HTTP) | Add a PHP app plus a separate API repo pair; measure cross-repo link recall on real code |
| Large tool results on big repos (`find_db_usage('orders')` is 32k characters) | Compact result format; Week 2 context assembly |
| The cartographer is deterministic; no LLM summaries yet | Week 2: bottom-up summaries cached by `content_hash`, so an unchanged re-run costs $0 |
| Generic worker verified only with a scripted model | Live run once a provider key or a local model is available; Week 3 two-model evals |
| Golden set is 13 cases, run once per prompt version | Week 3: 50+ cases with dev and held-out sets, 3× runs for variance, an LLM judge for open-ended quality, two-model comparison |
| osc-orders misses the "which payment modules run is configuration" caveat in both runs | Week 2: a rule for plug-in dispatch answers |
