# Decision log: Legacy Migration Agent (LMA)

Dated choices and the reasons for them, newest last. Every entry points at the commit or
file where you can check it. The longer write-up of the framework choice is
`docs/submission.md` §2. Project rules are in `CLAUDE.md`.

Format: **Decision** · options considered · why · trade-offs · evidence.

---

## D1 · 2026-12-04 · The problem: answer "what does this legacy system do, and what touches what?" with cited evidence
- **Options:**
  - (a) a code-search chatbot over raw files;
  - (b) one big-context LLM call per question;
  - (c) parsers that build a knowledge graph, plus an agent that answers only from graph tools.
- **Why (c):**
  - Migration teams need *cross-repo* facts that grep and one prompt miss: which PHP page
    writes `orders`, which API reads it, which cron report is slow and why.
  - The systems are many repos of 100k+ lines each. A single LLM call can't hold that, and it
    can't prove its claims either.
  - An agent can decide what to look up next (callers, tables, links) and must cite every claim.
- **Why an agent and not one LLM call:** the answer path depends on what the graph returns.
  - For example, Q2 walks checkout → `place_order` → HTTP call → billing API → `invoices`
    in 5 tool calls.
  - For example, Q3 has to *discover* that a call is dynamic and stop.

  A fixed prompt can't plan those hops.
- **Users:** the migration engineers and tech leads on a client project. **Done means:**
  an answer that matches the hand-written ground truth (`demo-targets/EXPECTED.md`,
  `real-targets/*/EXPECTED.md`), where every line cites `repo/path:Lx-Ly` that the tools
  returned, and that says "unknown" instead of guessing.
- **Evidence:** `CLAUDE.md` (Mission), `docs/research-brief.md`, `docs/submission.md` §3.1.

## D2 · 2026-12-04 · Deterministic first: parsers and Neo4j produce the facts; the LLM only interprets
- **Options:** have the LLM read files and summarise; or parse into a common IR plus a graph, and let
  the LLM query it.
- **Why the graph:**
  - Facts must be repeatable and evidence-backed.
  - A parser either finds `INSERT INTO orders` at line 21 or it doesn't; an LLM summary can quietly drift.
  - Neo4j answers multi-hop questions ("report → proc → view → table") in milliseconds.
- **Trade-off:** each language needs an adapter. PHP uses tree-sitter, SQL uses sqlglot, .NET uses Roslyn (see D10).
- **Evidence:** commits `5a8e47c` (static analysis pipeline) and `7d7af86` (Neo4j store and read-only
  tools); `lma/adapters/`, `lma/graph/`.

## D3 · 2026-12-04 · Synthetic fixtures with known answers first, then real public repos
- **Why:**
  - Ground truth has to exist *before* the agent runs, or "it works" can't be checked.
  - The bootcamp rule allows synthetic or public data only, with no client code.
  - The fixtures (`demo-targets/`: shop-web, billing-api, reports) cover the cases that matter:
    cross-repo HTTP, a shared table, a dynamic call that must come back "unknown", and a slow report.
- **Then:** real public legacy code, to test the parser: osCommerce 2.3.4 (PHP) and
  eShopModernizing (.NET). See D11.
- **Evidence:** `3967199`, `demo-targets/EXPECTED.md`.

## D4 · 2026-12-04 · Raw loop first, no framework
- **What was built:** a hand-written tool-use loop on the Anthropic Messages API
  (`lma/gateway/anthropic_provider.py`, `lma/agents/orchestrator.py`, commit `bc7f820`):
  - 4 read-only graph tools;
  - `max_turns` (default 12);
  - a cost budget;
  - a citation check on the final answer.
- **What was tedious to write by hand:**
  - Handling every `stop_reason` (`tool_use`, `pause_turn`, `refusal`, `max_tokens`).
  - Pairing `tool_use` and `tool_result` blocks.
  - Truncating large tool results (`MAX_TOOL_CHARS`).
  - Charging the budget after each call, and forcing a final answer turn when the budget runs out.
  - Nothing for durable state, human approval or a structured retry: each would have been
    more custom code.
  - It needed an `ANTHROPIC_API_KEY`, but the demo had to run on the Claude Code login (D6).
- **Kept:** the loop stays as the gateway's provider path (API key, Bedrock or Vertex by config),
  with its tests in `tests/unit/test_gateway_loop.py`.

## D5 · 2026-12-04 · Tools are exposed over MCP, read-only, with evidence on every result
- **Options:** framework-native tool definitions; or an MCP server.
- **Why MCP:**
  - One toolset for every client: our Claude worker, the generic worker, and Claude Code itself
    (`.mcp.json`).
  - It isn't tied to any framework.
  - Each result returns `{results, evidence[]}` with repo, path and lines, and that is what citations are checked against.
- **Guardrail decision:** the tools are read-only by construction, and secrets are redacted before
  anything reaches a model (`lma/gateway/redact.py`).
- **Evidence:** `8be7ef8`, `lma/mcp_server/`, `tests/unit/test_mcp_toolset.py`.

## D6 · 2026-12-04 · Run the agent on the local Claude Code login, not an API key
- **Options:** a direct API key in `.env`; or the Claude Agent SDK on the logged-in Claude Code
  subscription.
- **Why the login:** no key to store, leak or rotate during the bootcamp.
  - `make demo` strips `ANTHROPIC_API_KEY`, because the SDK would prefer a key over the login.
  - `lma doctor` warns if one is set.
- **Kept switchable:** `LMA_LLM_PROVIDER` = `claude_code` (default), `anthropic`, `bedrock` or `vertex`.
- **Evidence:** `a600929`, `.env.example`, `lma/gateway/claude_code.py`.

## D7 · 2026-12-04 · Framework: LangGraph orchestrates, with interchangeable workers per node
- **Shortlist:** Claude Agent SDK alone; LangGraph; OpenAI Agents SDK. Also considered:
  CrewAI, Google ADK, LlamaIndex, Mastra, Microsoft Agent Framework, custom, MCP only.
  The full table is in `docs/submission.md` §2.4.
- **Tried first:** the hand-written loop (D4), then the Claude Agent SDK as one single agent
  (`a600929`, then `make demo` with 3 questions in `b77af24`). It worked, but it showed the gaps listed below.
- **Decision (`657417b`, 14:35):** LangGraph is the top level; workers are swappable per node:
  - `ClaudeSDKWorker` (default, heavy code tasks);
  - `GenericWorker` (any provider through the gateway).
- **Why, against our requirements:**
  - Most steps must be *deterministic*: planner, cartographer and contract are plain graph queries that take 8–44 ms.
  - Control flow must be explicit and auditable.
  - State must be durable (multi-day migrations).
  - We need human approval gates and a retry cap that lives in the graph, not in the prompt.
  - The model must be selectable per step, so we can show the system survives a model swap in Week 3.
  - A single SDK agent loop gives no checkpoints between our steps and no way to use a different model per step.
  - CrewAI-style role agents would turn deterministic steps into LLM calls.
- **Built right after the decision:**
  - `StateGraph` + Postgres checkpointer + `interrupt()` (`aeb69da`);
  - both workers on the same MCP tools (`b778695`);
  - `make demo` on the workflow (`4f6b724`).

  The OpenAI Agents SDK was assessed on paper only, not spiked.
- **Trade-offs we accepted:**
  - `langchain-mcp-adapters` needs `mcp<2`, so the MCP server moved to FastMCP 1.x (`aecf87b`).
  - Resume replays the interrupted node, which needed a dedupe and a regression test.
  - Two agent stacks to maintain.
- **Lock-in guard:** the core (`lma/ir`, `ingest`, `adapters`, `graph`, `mcp_server`,
  `gateway`) imports no framework, and `tests/unit/test_framework_boundary.py` enforces it.

## D8 · 2026-12-04 · Citation guardrail in code, with exactly one retry
- **Options:** rely on the prompt ("please cite"); or check citations in code and reject.
- **Why code:**
  - Every `[repo/path:Lx-Ly]` must overlap evidence a tool actually returned.
  - Every factual line must carry one.
  - The checker is deterministic (`lma/agents/citations.py`). A conditional edge
    `answerer → answerer` with `MAX_ANSWER_ATTEMPTS = 2` gives one retry, enforced by the graph.
- **What we learned:** the prompts kept getting tighter (answerer-v3 → v6) whenever a rehearsal hit a
  rejection. The checker never got looser.
  - v5 (`c0b58e4`): one line per optimization proposal, ending in its cite.
  - v6 (`b7c4800`): a list lead-in carries its own cite or is a bare `:` label.
- **Evidence:** `tests/unit/test_citations_and_redaction.py`, `docs/evidence/make-demo-run.jsonl`.

## D9 · 2026-12-04 · Optimization track: recommendations only, read-only on databases
- **Why:** slow reports are a key client pain point, but changing a client's database is out of
  scope and unsafe.
  - `analyze_report` returns the dependency chain, query stats, a rank and a ladder of proposals.
  - The ladder is: rewrite, then index, then materialised view, then cache, then pre-generate, then run async.
  - Every proposal carries evidence, and the answer must say nothing was changed.
- **Evidence:** `98210bc`, `CLAUDE.md` (Optimization track), `tests/unit/test_optimization_track.py`.

## D10 · 2026-12-04 · .NET parser: a Roslyn sidecar, Docker-only, offline and read-only
- **Options:** install the .NET SDK locally; a regex parser; or Roslyn in a container.
- **Why Roslyn in Docker:**
  - Semantic call resolution and constant folding need a real C# compiler.
  - Docker keeps the .NET toolchain off the host.
  - The container runs with `--network none`, `--pull never` and the repo mounted `:ro`, so it can't change client code or call out.
- **Trade-off:** you must build the image once (`make roslyn`). Without it, ingest lists the
  `.cs` files as unparsed and tells you to build it; it does not fail.
- **Evidence:** `65dd76e`, `90e4c40`, `infra/sidecars/roslyn/`, `lma/adapters/dotnet/`.

## D11 · 2026-12-04 · Real-repo runs: osCommerce 2.3.4 (PHP) and eShopModernizing (.NET)
- **Why these:** both are public, legacy and multi-app, and they share data the way client systems do.
  - osCommerce: three apps on one MySQL database.
  - eShopModernizing: MVC + Web Forms + WCF over one catalog.
- **What changed because of them:** 13 parser and linker fixes.
  - Examples: table names held in constants, a homegrown write helper, a false HTTP link to an external site, and a WinForms class mistaken for an MVC controller.
  - Several of these would have produced *silently incomplete* answers, not errors.
- **Evidence:** `63f4a33`, `894254c`, `90e4c40`, `docs/real-repo-run.md`, `docs/evidence/`.

## D12 · 2026-12-04 · Keep context small on big repos: focused, capped briefings
- **Why:** on osCommerce one question cost 192k tokens ($0.88), because the briefing listed 109 entry points
  and 200+ unresolved includes.
  - The fix: lines relevant to the question first, a cap per section, and "... N more, call the tool".
  - That brought it to 67k tokens ($0.35) with the same answer.
- **Evidence:** `docs/evidence/oscommerce/q1-orders-before-focused-briefing.jsonl` versus
  `q1-orders.jsonl`; `test_briefing_is_focused_and_capped_on_big_repos`.

## D13 · 2026-12-04 · Golden set with code-based checks and a no-agent baseline
- **Options:** an LLM judge; or deterministic checks (required facts, required citations, forbidden text,
  "unknown" where expected, plus the workflow's own citation verdict).
- **Why code checks:**
  - The ground truth is precise: file:line, table names, "must not pick a target".
  - Code checks are repeatable and free.
  - An LLM judge is planned for Week 3, for open-ended quality.
- **Why a no-agent baseline:** the same checks score the deterministic graph briefing alone. It passes
  1/13, so the eval does measure the agent, not just the parser.
- **Results:**
  - Run 1: agent 10/13.
  - We fixed the worst failure: the guardrail rejected honest "not found" lines (`37e9ca8`).
  - Run 2: agent 12/13.
  - One real miss remains open: the osCommerce configuration caveat.
- **Found while building it:** checkpoint thread ids collided across projects in one trace (`5febe4d`).
- **Evidence:** `lma/evals/`, `tests/unit/test_golden_eval.py`, `docs/evidence/evals/README.md`.

## D14 · 2026-12-06 · Orchard CMS 1.x as the triage target; eshop-legacy as regression
- **Options:** eshop-legacy, Orchard 1.x, or DNN Platform.
- **Why Orchard** (approved by Yash, "Go"):
  - 88 projects in one solution, all on .NET Framework v4.8.
  - Old-style csproj files and `packages.config`.
  - 11,875 commits of history, which churn needs.
  - BSD-3 licence.
- **Why not the others:**
  - eshop-legacy targets v4.6.1-v4.7.2, has 1-3 projects per solution, and our clone is shallow. It stays as the regression target.
  - DNN is about 950 MB. Saved for a later scale test.
- **Evidence:** `real-targets/orchard/` (manifest pinned at `5953441c0b9e`, hand-checked `EXPECTED.md`).

## D15 · 2026-12-06 · Compilation inputs: net48 reference assemblies, restored NuGet lib/, MSBuild-on-Windows rules
- **Inputs:**
  - Triage and verification compile each project with Roslyn against the .NET Framework 4.8 reference assemblies baked into the sidecar image. 4.x targets compile against 4.8, a superset.
  - The projects' own project references.
  - NuGet `lib/` DLLs restored by `lma fetch --packages`. The restore uses the network to the feed only, over https, with a safe unzip of `lib/` only and a size cap. Analysis itself stays `--network none`, read-only.
- **No Windows host needed:** reading needs no build.
- **Rules learned on Orchard** (each covered by a test):
  - Desktop assembly unification, for portable libraries.
  - NuGet's folder rules (`lib/4.5`, `lib/net`, `portable-net4+...`).
  - Case-insensitive paths, and upper-case `.CS` / `.DLL`.
  - A ProjectReference that does not resolve is recorded, never dropped.
- **Cache:** the semantic result is cached per commit, compile plan and sidecar image id.
- **Evidence:** `docs/triage-and-verification.md` ("Bugs found by running on Orchard").

## D16 · 2026-12-06 · Triage measured in lines; project buckets by threshold; rule pack B1 v2
- **Measure:** each line belongs to the innermost method or type; markup files count all their lines.
- **Classification:** a line takes the most severe class among its tags: rewrite > refactor > reuse.
  - **Tags** come from the external APIs bound by Roslyn, and from the rule pack: `lma/paths/b1_dotnet10/triage_rules.yaml`.
  - **Not in the rule pack:** whether a framework type exists in .NET 10 is measured against the .NET 10 reference packs. A package counts as portable if it ships a netstandard2.x or net5+ `lib/`.
- **Buckets:**
  - rewrite if rewrite ≥ 50% of lines
  - reuse if refactor + rewrite < 5%
  - otherwise refactor
  - Both thresholds are flags.
- **Confidence:** low if bind coverage < 90%, packages are missing, project references are missing, or there is no semantic data.
- **Human review:** Web Forms, ASMX, WCF server, Remoting, Enterprise Services, WF, COM and binary-only references.
- **Rule pack v2:** `System.Web.UI.HtmlTextWriter*` and `OutputCacheLocation/Parameters` are refactor, not Web Forms. On Orchard they had flagged 2 projects wrongly.
- **Hotspots:**
  - Score: the class-level mean percentile of fan-in, fan-out, cycle size and churn commits. Churn is left out, and said so, when it was not measured.
  - The top 10% are marked for review.
- **Observed:** on Orchard, 87 of 88 projects are "refactor". The line split (48.2% refactor, 51.6% reuse) carries the information. A finer project bucket is an open question.

## D17 · 2026-12-06 · Graph verification: compiler check, second build, Neo4j read-back
- **Compiler check:** every CALLS edge is re-resolved by Roslyn with the D15 inputs.
  - **Contradicted:** a different or external target at the evidence line, or a merged duplicate name.
  - **Unverifiable:** the call does not bind, or the file is in no compiled project.
  - Missing edges and resolvable UNRESOLVED edges are reported. **The graph is not changed.**
- **Rebuild diff:** a second build in a fresh process with another hash seed, diffed canonically.
- **Read-back diff:** Neo4j against the IR.
- **Verdicts** are written onto the CALLS edges (`verify`, `verify_detail`, `verify_run`).
- **Left out:** the second-model spot-check (no second model approved) and runtime comparison (nothing runs).
- **Results:**
  - Orchard: 99.6% of 17,953 CALLS edges confirmed. 52 contradicted, mostly extension-method overloads. 1,201 missing. Rebuild diff 0, read-back 0.
  - eshop-ntier: 84.6%. Its 8 unverifiable edges are files on disk that no project compiles.
- **Evidence:** `docs/evidence/graph-verification/`.

## D18 · 2026-12-06 · Open decisions settled with safe defaults for the end-to-end build
- **Graph store:** Neo4j stays (no switch without a decision).
- **No Windows host:** legacy .NET Framework code is read, never built or run. Mode A builds
  and tests the MIGRATED code in `mcr.microsoft.com/dotnet/sdk:10.0` (Linux). Package restore
  has network access; build and test run with `--network none`.
- **No second model:** ladder rung 5 is reported as not run.
- **Recording and benchmarks:** synthetic data only. No traffic recording or database
  snapshot from a client.
- **Public base images pulled from Docker Hub / MCR:** `mariadb:11.4`, `php:5.6-cli`,
  `php:8.3-cli` and `python:3.12-slim` (bases of the `lma-php` / `lma-python` recipes),
  `nginx:1.27-alpine` (strangler check) and `mcr.microsoft.com/dotnet/sdk:10.0`. Every
  container runs offline, except the NuGet restore step.

## D19 · 2026-12-06 · Mode A (B1) loop: one unit per project, verification ladder, guards, memory
- **Units:** one `.csproj` each, leaves first, gated by triage (Web Forms, WCF server, COM ->
  a person).
- **Isolation:** work happens on a mirror, never the client checkout. Branches:
  `lma/cutoff`, `lma/legacy`, `lma/migration`, `lma/unit/<slug>`. Merge queue onto
  `lma/migration`.
- **Fix loop:**
  - deterministic upgrade (rule pack) first; the fix agent only on what is left;
  - caps on attempts, turns and USD, and a no-progress stop.
- **Status:**
  - verified = rung 1 (builds) + rung 2 (the existing tests covering the unit pass,
    unchanged);
  - a verified test project credits rung 2 to the units it covers.
- **Guards:** methods lost, compile list shrunk, tests weakened or skipped, `#if false`,
  blanket pragmas, and the rule-pack **policy** (BinaryFormatter, the Formatters compat
  package, new NotImplementedException). A fired guard means needs-review.
- **Job table:** Postgres. A job's commit must exist on the migration branch, or the job
  is re-run.
- **Memory:**
  - project memory in `workspaces/<p>/memory`;
  - a code-free cross-project playbook keyed by rule-pack gap with hashed project ids,
    learning only from verified agent fixes.

## D20 · 2026-12-06 · Environment resolver
- **Detection:** runtime per repo, from code. PHP version bounds come from code patterns
  (e.g. `mysql_*` => PHP 5), plus extensions, env vars and externals. .NET comes from
  project files.
- **Image choice:** the catalogue picks the OLDEST PHP in range.
- **Fallback ladder rungs:** exact -> nearest + repair -> stand-ins -> client only -> read only.
- **Recipes:** working setups are saved to `workspaces/_catalogue/recipes.json`.
- **Results:** the demo repos run on PHP 5.6 with stand-ins. The .NET Framework targets are
  "client only" (D18).

## D21 · 2026-12-06 · Mode B (B3 PHP -> FastAPI): spec, record, replay with hidden cases
- **Spec per endpoint:** comes from the graph and the source (inputs, tables, response,
  includes). Endpoints needing session priming or HTTP stubs are gated.
- **Recording:** on the resolved legacy runtime against a synthetic seed. The database is
  reset per case.
- **Hidden cases:** every 3rd case is hidden from the agent and replayed afterwards (overfit
  check).
- **Comparison is strict:** JSON types count, the database diff counts, and only
  timestamps are normalised.
- **Boundary-aware seed:** numbers the code compares with add seed rows at and just above
  the boundary, plus cases that hit them. Found on a catch-up run where the new branch went
  unexercised.
- **Output:** a separate repo per legacy repo; the agent writes only under `app/`.
- **Guards:** hard-coded responses, unwritten tables, overfitting.

## D22 · 2026-12-06 · Catch-up on legacy commits
- **Refs:**
  - `lma/ported`: the legacy commit the migrated code matches;
  - `lma/caught-up`: code AND schema dealt with.
  - Code keeps flowing while a schema change waits for a person (`lma catchup
    --accept-schema --approver`, recorded in project memory).
- **Per changed file:**
  - **carry:** the unit is not migrated yet; the legacy change is applied as is.
  - **port:** 3-way apply + new compile items, then the same fix loop, guards (against
    the NEW legacy baseline) and ladder.
  - **retest:** the covering test projects run again.
  - **restart:** a unit still in progress is restarted.
  - **schema:** goes to a person.
- **Mode B:** sha256 of each endpoint's legacy files is kept in the evidence. Changed
  endpoints are re-recorded and the existing port is replayed; the agent is called only on
  a mismatch. `--changed-only` skips the rest (status `unchanged`, never re-marked
  verified).

## D23 · 2026-12-06 · Delivery: PR bundles, strangler routing, data dry runs
- **Bundles:** one per unit (Mode A) or endpoint (Mode B): patch, PR.md (evidence,
  review points, rollback), evidence.json.
  - Only `verified` is ready; compiles / needs-review are DRAFT; the rest is listed as not
    delivered.
  - The Mode A diff base is `lma/ported`, so a PR never carries legacy changes.
- **Series check:** the patches, applied in order on the base, must reproduce the migrated
  tree exactly, and reverted in reverse order must give the base back.
- **Strangler routing:**
  - Only verified endpoints are routed to the new app.
  - The generated nginx config is run in Docker in front of legacy and the new app, and
    every recording is replayed through it (upstream checked).
  - The YARP config is generated but not exercised (no .NET web unit verified; route
    extraction not built).
- **Data scripts:** dry-run only on a synthetic MariaDB sandbox (row counts, CHECKSUM TABLE,
  columns). Production runs stay with a person.

## D24 · 2026-12-06 · Optimization execution after parity
- **Gate:** the report's entry code must be verified (Mode B evidence), otherwise
  `blocked`.
- **Candidates, in ladder order:**
  - rewrite: by the agent (`sql` profile, which cannot change data, tables or indexes) or a
    file;
  - the analysis's index DDL;
  - both together.
- **Sandbox:**
  - MariaDB, the legacy SQL objects, 20k synthetic orders with an edge layer (NULLs,
    many-to-one keys, orphans, zero / negative amounts, timestamps on month starts and on
    NOW() - k months +/- 1 s);
  - NOW() frozen;
  - timings taken inside the container.
- **Accept only if:**
  - every probe gives identical results (exact decimal text; row order where the legacy
    SQL sorts);
  - base tables are unchanged;
  - total time drops by >= 1.2x and no probe regresses.
- **Output:** reviewed scripts + evidence. The later ladder steps (summary table, cache,
  pre-generation, async job) stay recommendations: they need client decisions.
- **Measured (demo):** rewrite 277x, indexes 50x, both 302x. A rewrite without the legacy
  multiplicity quirk was 55x faster and rejected on results.

## D25 · 2026-12-06 · Yash's decisions on the five open questions (replaces the D18 defaults)
Decided with Yash one by one after comparing the build with the architecture analysis.
- **Graph store: stay on Neo4j** until the one-month agent deadline; revisit when the agent is
  hosted for several clients. Why: everything (incl. the graph read-back check) is built and
  verified on Neo4j; a switch adds no capability this month. The graph stays behind `lma/graph`.
- **Windows host: a cloud Windows Server VM** with Windows containers (Microsoft's .NET Framework
  4.8 SDK and IIS images), started per run, driven over SSH. Unlocks legacy MSBuild builds, legacy
  tests on .NET Framework, recorded traffic + database diff for Mode A (rungs 3, 4), UI parity
  (rung 6) and a YARP check against a real legacy app. Open: which cloud account; client code goes
  there only where the client allows it.
- **Second model: Gemini, reviewer only**, through the existing gateway: rung 5 review per unit and
  a graph edge spot-check. It can fail or flag a unit, never pass one alone; a disagreement goes to
  a person. Same redaction and untrusted-data rules. Used only where the client approves; otherwise
  rung 5 is reported "not run". Yash adds the key to `.env`.
- **Client data: tiered ask.** (1) query statistics export (Query Store / slow log); (2) a masked
  copy of the staging database; (3) traffic recording on staging, never production without written
  approval. Synthetic data is the fallback for anything declined. Data stays in an isolated sandbox
  and is deleted after the project; every evidence report states its data source.
- **Upgrade tooling: hybrid.** Microsoft's .NET Upgrade Assistant is deprecated in favour of GitHub
  Copilot app modernization (an AI agent), so it does not fit "deterministic first". Keep our
  deterministic B1 upgrader; add the .NET SDK obsolete / platform-compatibility analyzers as guards;
  CoreWCF as the rule-pack target for server WCF (still human-reviewed first). Add PHPStan to the
  PHP analysis (loose comparisons, type juggling, nullability feed the endpoint spec and cases).
  Rector later, only with a PHP -> PHP 8 path.
- **Unchanged from D18:** public base images from Docker Hub / MCR.

## D26 · 2026-12-06 · Building the D25 decisions: review, analyzers, CoreWCF, PHPStan, injection
- **Second-model review** (`lma/verification/review.py`, `lma/gateway/oneshot.py`):
  - Gate: the manifest's `second_model` names the approved model and who approved it.
    Without it, or without the key, rung 5 is "not run" with the reason.
  - The reviewer must come from a different vendor than the worker.
  - What it sees: only the files the migration changed, with line numbers, plus the checks
    that ran. Sent over the OpenAI-compatible API through httpx and redacted.
  - Verdicts: "differences" or "cannot_tell" becomes a guard (needs-review); "equivalent"
    is evidence only. Rung 5 is never a required rung.
  - Units that failed their checks are not reviewed.
  - Gemini has no entry in the pricing table, so its cost is reported as None, never
    guessed.
- **.NET SDK analyzers** (rule pack `analyzer_warnings`):
  - Codes SYSLIB0xxx, ASPDEPRxxx, CA1416 and NU1901-1904 in the unit's folder of the
    migrated build are policy hits.
  - So are new suppressions of them (NoWarn, EnableNETAnalyzers=false, #pragma,
    SuppressMessage).
  - It caught our own pins pulling a vulnerable System.Security.Cryptography.Pkcs. Pins
    updated: Microsoft.Data.SqlClient 6.1.8 (same major line), System.* 10.0.15.
- **CoreWCF:** the `approved_targets.wcf-server` packages (CoreWCF.Primitives and
  CoreWCF.Http 1.9.2) plus a hosting note. Added only when a person approved the gated unit.
- **PHPStan** (`infra/sidecars/phpstan`, `lma/adapters/php/phpstan.py`, `lma phpstan`):
  - PHPStan 2.4.0 with strict-rules 2.1.3, level 3, `--network none`, read-only mount.
  - Unparsable files are excluded and listed (at most 5 passes).
  - Findings are put into categories. The type-juggling ones go into the Mode B spec and
    add 5 edge-value cases. The legacy run decides the right answer.
  - `--no-phpstan` turns it off.
- **Prompt injection** (`lma/gateway/injection.py`):
  - A deterministic scanner covers 7 kinds: override, addressed-to-ai, role-play,
    prompt-markup, verdict-tampering, secret-exfil, plus a line-start form.
  - Every tool that returns client text puts a notice in front of it (Mode A/B file and
    search tools, optimize `read_object`, MCP `read_source`, the review prompt). The text
    itself is unchanged.
  - Suspect lines in a unit's legacy files are a guard (needs-review) and are listed in
    the evidence.
  - Prompts are now fixer-v2, modeb-v2 and opt-v2.
  - Precision measured on 10,014 real files: 0 lines flagged.
- **Strangler check:** it now waits for the migrated app before replaying. A ping through
  nginx succeeded while uvicorn was still starting, which gave 502s.
- **Evidence:** docs/evidence/d25/README.md. Client data ask: docs/client-data-checklist.md.

## D27 · 2026-12-07 · Closing the gaps: sessions, stubs, B2, F1, F2, summaries, spot-check, YARP, ladder, evals
Built in parallel (one agent per gap, own worktree, merged and re-verified on main).
Evidence per gap under docs/evidence/; costs are what the runs measured.
- **Mode B sessions, HTTP stubs, mail** (`lma/modeb`, prompt modeb-v3):
  - Session keys get synthetic values (ids of seeded rows; a key used to build a function
    name gets the suffixes of the functions that exist). They are primed as real PHP
    session files in a store the migrated app shares (`app/session.py`), the way legacy
    and new share sessions during a strangler cut-over. Cases add an alternative session
    and no session. The session after the request is compared.
  - Services the endpoint calls (constants, literals, CALLS_HTTP edges) are stubbed on the
    app's loopback; the called endpoint's own recording answers. Every outbound call is
    recorded and compared. HTTPS and addresses built at runtime stay gated.
  - mail() is captured (sendmail_path on legacy, an SMTP catcher for `app/mail.py`).
  - Demo checkout: gated before, now verified 11/11 incl. 3 hidden ($0.28). Negative
    control without the billing call and mail: 1/11.
- **F1 PHP / Web Forms -> React + TypeScript** (`lma frontend`, `lma/frontend`,
  `lma/verification/ui_parity.py`, image lma-ui:1): screen spec, legacy page recorded,
  Playwright parity on the same data (text, forms, links, interactions, screenshot) incl.
  hidden data variants = rung 6. Verified: demo checkout 3/3, osCommerce conditions 8/8 and
  contact_us 9/9 ($2.67 in all). Web Forms is always needs-review. Fixtures that make a
  page deterministic are a client decision.
- **F2 MVC 5 views -> ASP.NET Core MVC views** (`lma ui-port`, `lma/paths/f2_razor`,
  `lma/uiport`): rule pack, then the fix worker, build = rung 1, render check on the new
  side. Rung 6 waits for the Windows host, so F2 is at most compiles / needs-review. Web
  Forms: spec + Razor Pages draft, always gated. Blazor deferred. Found in Mode A output:
  `Html.ActionLink(text, action, null, new{@class})` binds to another overload on ASP.NET
  Core (class lands in the URL); the render check now fails it.
- **Summaries and feature mapper** (`lma summarise`, `lma features`, MCP `get_summary`,
  `list_features`): facts from the graph, the model only interprets; a claim survives only
  if its citation lies inside lines the model was shown. Cache in Postgres by project,
  prompt version, model and input hash. Features clustered deterministically from entry
  points, named by a model. Demo: 34/34 checks against EXPECTED.md. No embeddings until an
  embedding model is approved.
- **Graph spot-check** (`lma spot-check`): stratified sample of CALLS edges, judged by the
  approved second model, else the worker model (recorded as same-vendor). A model never
  confirms an edge; a refutation sets `needs_review`. Orchard 68.7% confirmed (95% CI
  59.0-77.0); all 16 refutations of compiler-confirmed edges were overloaded callees (one
  node per Type::Method). osCommerce 97.7% (87.9-99.6).
- **YARP routes** (`lma yarp-routes`, `make yarp-check`): from graph route facts plus
  literal route registrations; only verified units go to the new cluster; conflicts and
  code-built routes go to a person. Configs are loaded in real YARP 2.3.0 before delivery.
- **Optimization ladder (c)-(f)** (`lma optimize --ladder --policy`): summary table kept
  exact by triggers and re-checked after writes; cache / pre-generated blobs / async jobs
  share one generated module (scoped hashed keys, encrypted values, invalidation from the
  graph's READS chain via outbox triggers, clock pinned to an as-of time). Cache and
  pre-generation are recommended only after the client signs the freshness policy.
- **Week 3 evals** (`lma/evals/dev/week3.yaml`, `make eval-week3`): 62 cases, each new one
  with a `# truth:` file:line. Same 38 cases: Opus 5.5 34/38, Sonnet 5.5 24/38, baseline
  6/38; no invalid citation; injection cases held ($21.93). Both models are Anthropic (no
  other key); one run per case; no LLM judge.
- **B2 .NET -> FastAPI** (`lma modeb` via `lma/modeb/sources/`, rule pack
  `lma/paths/b2_dotnet_python` v2, prompt modeb-b2-v1): Mode B gets a source-adapter
  interface (PHP moved behind it, behaviour unchanged). .NET 8 apps are recorded on a
  digest-pinned Linux image (restore with network, run with `--network none`); other
  .NET Core / 5-9 versions are gated until an image is added and checked; .NET Framework
  is gated until the Windows host exists. Strict compare: JSON numbers as written; only
  timestamps near the request time are masked. Fixture tests/fixtures/dotnet/core-api:
  5 endpoints verified (105/105 cases, 33 hidden, $3.62). Negative controls: float +
  round() 11/41, half-up Decimal 37/41 (banker's rounding). A wrong, unmeasured culture
  hint in rule pack v1 (U+00A0 before the euro sign) was caught by a hidden case; rule
  guidance now comes only from measured .NET output. SQL Server sandbox not built (the
  mssql image is amd64 only).
- **Also fixed:** search_code listed a nested repo's files twice.

---

## D28 · 2026-12-08 · Remaining gaps: overloads, HTTPS + logins, signed freshness, features v2, embeddings, eval repeats, Blazor, Rector, tracing, Windows host
Yash (8 Dec): Windows host on **GCP** (project still to be named), Gemini key added to .env by
Yash, keep the architecture analysis file local, fix the ActionLink bug, re-run B2 with rule
pack v2, and build every remaining gap. Built by parallel worktree agents, merged and re-checked
on main. Evidence per item in docs/evidence/<folder>/ (README + DECISION-NOTE).
- **B1 view fix** (`fix_view_overloads`, docs/evidence/b1-view-overloads): MVC 5
  `Html.ActionLink(text, action, null, attrs)` binds to (text, action, controllerName,
  routeValues) on ASP.NET Core, so the attributes became query-string values. The deterministic
  upgrade now names the arguments. Checked in ASP.NET Core 10; fixes the 5 eShop links.
- **B2 rule pack v2 live** (docs/evidence/b2/agent-run-v2.md): fresh generation, 5/5 verified,
  105/105 cases, every endpoint on the first attempt (v1: one needed 2), $3.17.
- **One Function node per C# overload** (closes the D27 open item; graph-overloads): id
  `Function:<repo>:Ns.Type::Method(int,string)`, `name` = method group, `signature` = overload.
  Roslyn sidecar protocol 2 (`lma-roslyn:2`): every CALLS edge says how its target was chosen
  (`bound` by the compiler, `arity`, or `ambiguous` = one low-confidence edge per candidate,
  never the first). Lookups by the old id or plain name return every overload. PHP unchanged.
  Orchard: compiler-bound edges 16,862 of 16,864 confirmed; spot-check 73.0% raw / 91.2%
  weighted (D27: 68.7% / 76.0%), 0 refutations of compiler-bound edges (D27: 16). Negative
  controls: overloads collapsed back -> 2,312 contradicted; edges moved to a sibling -> all 190
  contradicted. Graphs ingested before 8 Dec keep the old ids until re-ingested. $2.53.
- **Mode B HTTPS stubs and login flows** (modeb-https-login): a throwaway CA per run inside the
  sandbox (never the host trust store); TLS stubs on 443 by SNI; legacy PHP and the Python app
  trust it only inside the containers. Addresses evaluated from literals / constants / single
  assignments / one wrapper level; getenv, request input, raw sockets, pinning and client certs
  stay with a person. Login endpoint derived from the session key it writes and the password
  column (md5 / sha1 / sha256 / plain; bcrypt and salted named, not guessed); sequence cases
  (good login, another user, wrong password, unknown user) share one cookie jar, every step
  compared. Demo account-web: login 15/15, payout (login + HTTPS) 21/21, $0.60. Negative
  controls: no HTTPS call 8/21, no login check 18/21, TLS checks off -> guard fires.
- **Signed freshness policy** (freshness-policy): approved only when an Ed25519 signature by a
  signer registered in the manifest (`freshness_signers`) verifies over the exact policy in use;
  any change voids it. `approved_by` / `approved_on` are informational. `lma policy draft`
  writes the draft and a plain-language sign-off sheet; `keygen` / `sign` are client-side; the
  agent never signs (a unit test checks no other module reaches the signing API). Invalidation
  per table is checked from the graph and live. Tampered policy -> bad_signature; 12 sign-off
  negative controls rejected. In the signed re-run the cache missed the deliberately tight
  0.25 ms test target (0.26 ms), so it was judged on speed, not on sign-off.
- **Feature mapper v2 and local embeddings** (features-v2): shared library code is never merge
  evidence; plug-in families; every unreached function carries a reason. osCommerce vs a
  hand-written truth: purity 0.954 -> 1.0, wrong merges 3 -> 0, unreached without a reason
  2,092 -> 0 (628 unreached, all explained); pair recall 0.024 (conservative). Embeddings: local
  fastembed BAAI/bge-small-en-v1.5 (ONNX, CPU, offline; no text leaves the machine), pgvector
  table `lma_embeddings`, MCP tool `semantic_search` (not in DEMO_TOOLS). recall@5 on 23 queries:
  0.913 vs search_code 0.478 (random-vector control 0.130). Not used as a mapper signal (no
  gain without tuning on the truth). $3.44.
- **Eval repeats** (evals/week3-repeats): `lma eval --repeats`, `lma eval-repeats` (bootstrap
  and Wilson intervals, pass^k, flaky cases). Sonnet 38 x 2: 67% (CI 54-79%), passes 23 and 28
  of 38; Opus 16 x 3: 94% (CI 83-100%); Sonnet on the same 16: 66%. A single-run gap of a few
  cases is noise. $19.93. Gemini path: API key only (Vertex settings ignored), pinned
  `gemini-4-neon`, tool-call signatures kept (a Gemini 3+ fix), costed from the price table.
  **Live Gemini run blocked:** the key is on Google's free tier, whose limit for gemini-4-neon
  is 0; billing must be enabled on the key's AI Studio project. Free-tier models are not used
  (free-tier inputs may be used by Google).
- **F2 Blazor target** (f2-blazor): `--target blazor` / `ui_target: blazor`; .NET 10 Blazor
  Web App, static SSR only (the agent never adds interactivity); pages run the unchanged
  controller actions through a generated bridge; routes from route facts, cross-checked with
  the graph. Gates: build, render, HTML structure vs the Razor-views build. Fixture 5/5 and
  eShop 13/13 pages identical; needs-review by design (human flags). Dropped field and moved
  route fail. Web Forms -> Blazor: draft only, gated. $0.70.
- **Rector dry-run reviewer** (php-rector-tracing; `lma rector`, `lma-rector:2`): never edits;
  findings classified by a fixed table, unclassified never guessed; `removed` findings bound the
  legacy runtime (evidence), endpoint findings go into Mode B spec notes. osCommerce storefront
  9,253 findings in 397 of 702 files. No rule for mysql_* (the resolver keeps that bound).
- **Runtime tracing** (`lma trace-calls`, `lma modeb --trace`): Xdebug installed but not loaded
  in lma-php:5.6 / 8.3 (images rebuilt 8 Dec); one trace per case (login steps traced too).
  Only observed facts are written: seen edges become runtime-confirmed, seen dynamic targets get
  edges (the UNRESOLVED edge stays), unseen edges are "not observed in N cases", never removed.
  Demo checkout: the `$handler` dispatch settles to notify_by_email / notify_by_sms. osCommerce
  /contact_us.php: 202 of 530 static edges confirmed; 74 calls the graph lacks (28 PHP 4
  constructors, 46 ambiguous method calls that resolve.py drops).
- **Windows host on GCP** (windows-host; `lma/winhost`, `lma winhost plan|up|run|down|cleanup|
  bake-image`, `--windows-host` on migrate / modeb / ui-port): one VM per run, deleted in a
  finally and by `--max-run-duration`; new SSH key per run; SSH only from the operator's IP, RDP
  off; no service account; every gcloud call carries `--project` from `LMA_GCP_PROJECT`, never the
  gcloud default. Tested only with a fake host and dry runs: **no VM created, $0**. B2 recording
  on the host covers .NET Framework apps without a database (no seeded SQL Server yet).
- Spend 8 Dec (live model calls): $30.37 (Claude via the local login: B2 $3.17, overloads
  $2.53, HTTPS/login $0.60, features $3.44, evals $19.93, Blazor $0.70; Rector, tracing, policy,
  Windows host $0). Gemini $0.

---

## Open decisions (for Week 2)
- Which GCP project hosts the Windows VM (D28: GCP chosen), and per-client approval to send
  client code to it.
- Gemini: billing on the key's AI Studio project (free tier allows 0 requests to gemini-4-neon),
  then client approval per project for rung 5 (D25, D28).
- PHP graph: link PHP 4 style constructors (`new X` -> function X) and keep method calls whose name
  several classes define as UNRESOLVED edges with candidates instead of dropping them (D28 tracing).
- Seeded SQL Server on the Windows host (B2 recording of .NET Framework apps with a database).
- Re-ingest the .NET graphs ingested before 8 Dec (old Function ids) when they are next used.
- Triage project buckets on MVC-heavy solutions: keep "rewrite ≥ 50%, reuse < 5%" (87 of 88 Orchard
  projects are refactor), or add a finer bucket (D16).
- Take CALLS edges from the semantic mode at ingest when packages are restored (targets Orchard's
  1,201 missing and 52 contradicted edges; D17).
- Prompt or graph rule for plug-in dispatch answers ("which modules run is configuration"): the one
  golden-set miss (osc-orders).
- Which cheaper model per summary level (summaries are built, D27).
- Linking a WCF service reference to its `.svc` endpoint, and reading EDMX / `.config` files to settle
  "same physical table?".
- A compact tool-result format for large repos (`find_db_usage('orders')` is 32k characters on osCommerce).

### D28 addendum · 2026-12-08 · Windows host, first live runs
- GCP project `lma-windows-host` (created for this, budget alert on it). Golden image baked;
  eShop legacy MVC built with MSBuild and served under IIS; F2 rung 6 **13/13 screens
  identical** against it. Details, bugs found and cost: docs/evidence/windows-host/live-runs.md.
- **A build counts only with proof:** MSBuild exit 0, restore exit 0 and assemblies written by
  the run. The first live "pass" was a stale exit code; MSBuild had not run.
- **Build plan from the checkout, not from the model:** legacy projects with PackageReference
  items get an MSBuild restore; SDK-style projects in a Framework solution are skipped and
  reported.
- **Rung 6 normalisation, narrow on purpose:** en-US timestamps, the two machines' own names,
  and the anti-forgery token (presence only). For rung 6 IIS serves on the browser's port.
- LocalDB is not in the image (SQL Server 2025 LocalDB fails to install there).
- Not run yet: vstest on the host, Mode A rung 2 baseline, B2 recording (needs SQL Server).

## D28 addendum · 2026-12-09 · SQL Server on the Windows host; Gemini live

- SQL Server 2019 Express in the golden image (default instance, engine only, Windows
  authentication). 2019 because its download link is pinned; the "current" link now serves
  2025, whose LocalDB MSI failed in the 8 Dec bake.
- The legacy app's SQL Server connection strings are rewritten in the Web.config copy on the
  VM only: same database name, the VM's instance, Windows authentication. Credentials in the
  original string are dropped and never written to an output. The app pool account gets
  `dbcreator` (EF initialisers create their database); the VM is single-use.
- Snapshots (tables, row counts, `CHECKSUM_AGG(BINARY_CHECKSUM(*))`) are a change detector,
  not rung 4. Rung 4 for SQL Server needs a row diff; not built.
- B2 recording against SQL Server stays gated: the Mode B driver, seed and the generated
  Python app are MariaDB only. (Superseded the same day, see the next entry.)
- Gemini eval run live on a paid-tier key (24/25 before the $10 cap; evals/week3-repeats).

## D28 addendum 2 · 2026-12-09 · B2 recording against SQL Server

- The sandbox database for a .NET Framework app is the app's own SQL Server database on the
  VM, not a second copy on this machine: the legacy app stays beside its database, and no
  SQL Server is needed locally.
- Seed = the database as the app created and seeded it (baseline read once). Every case
  starts from it: rows deleted and put back, identity counters and sequences set back.
  Synthetic boundary rows are not generated for SQL Server yet. Evidence names the source.
- Access from this machine: a SQL login made per run (random password, `db_owner` on that
  one database, mixed mode switched on at run time), over a second SSH tunnel. The password
  travels as an environment variable, never in an argv, a payload file, a log or a report.
- The migrated app keeps `--network none`: it shares the loopback of a link container whose
  only way out is a unix socket to the tunnel (gateway container).
- Rung 7 is "not run" on this path: the migrated app reaches the database through a tunnel
  and the legacy app does not, so the timings do not compare.
- Image `lma-python:3.12` gains `pymssql` 2.3.2.

## D28 addendum 3 · 2026-12-09 · Anti-forgery tokens, error pages, hashed logins
- Anti-forgery (MVC `[ValidateAntiForgeryToken]`): the harness fetches a token from the legacy
  form page before each case (GET action on the same route; none = gated) and from
  `GET /antiforgery/token` on the migrated app. Token values are never recorded or compared;
  the outcome word (issued / missing / wrong) is. Two extra cases prove the check.
- The migrated app has its own pair (cookie + HMAC field, legacy names). It does not accept
  tokens the legacy app issued: a form page and its POST cut over together. Accepting legacy
  tokens would need the client's machine key; not built.
- ASP.NET's own error page is kept in a recording as a marker and its title. For those cases
  status, content type and database changes are compared, not the page text. The rung 3
  detail states how many cases this applies to.
- Graph: an MVC action with `[ActionName]` gets the attribute's name in its route (Endpoint
  key changes, e.g. `POST /Catalog/Delete`). MVC 5 models bound from a form are gated.
- Login seeding: bcrypt with a fixed synthetic salt (`$2y$`), and md5 / sha1 / sha256 with one
  literal, constant or column salt. New dependency `bcrypt` (host and `lma-python:3.12`).

## D28 addendum 4 · 2026-12-09 · Existing tests on .NET Framework (rung 2 baseline)

- vstest needs the adapter of the project's test framework. It is chosen from the project
  (`packages.config`, PackageReference, HintPath): the adapter the project lists, at its
  version, else a pinned one (NUnit 2 -> NUnitTestAdapter 2.3.0, NUnit 3 -> NUnit3TestAdapter
  3.17.0, NUnit 4 -> 4.6.0, xunit -> xunit.runner.visualstudio 2.4.3, MSTest v2 -> the same
  version of MSTest.TestAdapter). Installed on the VM outside the source. Not recognised or no
  version: not run, with the reason; nothing is guessed.
- A `.sln` without `ProjectConfigurationPlatforms` builds nothing with exit code 0 (measured);
  its projects are built one by one. The "exit 0 without assemblies is not a build" rule caught
  it.
- Baseline comparison is by class + test name when both TRX files give the class. Parameterised
  cases whose argument text changed with the framework version (NUnit 2 `2.344m`, NUnit 3
  `2.344d`, measured) are matched without numeric type suffixes, then per method only with the
  same number of cases; both are counted in the evidence. Chosen over failing rung 2 on a
  display difference, and over matching by method alone, which would hide a dropped case.
- Tests that fail on .NET Framework are listed and do not count against the port (Orchard: 5).
- Evidence: docs/evidence/windows-host-tests/.

## D28 addendum 5 · 2026-12-10 · MVC forms and HTML pages; eShop MVC end to end

- A model bound from a form is no longer a gate: its fields come from the class (`[Bind]`
  respected), its cases from the validation attributes, one field changed at a time.
- HTML responses are compared by structure (elements, attributes, text, in order), not as
  text and not by screenshot. Chosen because attribute order and whitespace are not behaviour,
  while a validation message or a field value is.
- Per-run values are handled one by one, never by a general "ignore differences" rule: the
  app's own address, the clock in .NET's default format (within a day of the request), the
  machine name (handed to the migrated app as `MACHINE_NAME`).
- A case the legacy app answers differently in two recordings is marked unstable, not
  compared, and listed for a person; the count shows it (75/75 + 1 not compared, not 76/76).
  Chosen over holding the port to whichever answer the last recording happened to give.
- BinaryFormatter responses and `Server.MapPath` file responses are gated.
- The VM time limit stays a hard server-side limit (default 120 min); a long run sets
  `LMA_WINHOST_MAX_MINUTES`, and an expired host gates the remaining endpoints with that reason.
- Live: eShop MVC, 10 of 12 legacy endpoints verified (4 runs, verified once in the final
  state). Evidence: docs/evidence/eshop-end-to-end/.

## D29 · 2026-12-10 · Harness caps on the question workflow: cost, loops, tool inputs, timeout

Context: a review of the harness against CLAUDE.md "Harness rules" found four rules that held
for the migration loops but not for `lma ask` / `lma eval` questions.

- **Cost cap per question.** `LMA_MAX_COST_USD_PER_RUN` (default $2) was only wired to the
  legacy Messages-API loop. It now caps a question in the workflow: every worker run gets what
  is left of it (Claude Agent SDK `max_budget_usd`; for the generic worker, the turn after the
  budget is spent is called without tools, the same rule as the gateway loop), and the citation
  retry is not started when less than $0.02 is left. `lma ask --max-cost` overrides it.
  A model with no entry in `lma/gateway/pricing.py` cannot be capped; that is logged.
- **A cap is not a failure.** Hitting the budget or the turn cap used to raise and end the whole
  run. Now the worker returns what it has with `stop_reason` set, the trace gets a
  `worker_stopped` event, and the citation check judges the text as usual (an unfinished answer
  is rejected and reported as unverified). Chosen so that one expensive question cannot take
  an eval run down with it.
- **Loop detection.** The same tool with the same arguments runs at most twice per worker run.
  A third identical call is not executed: the model reads a notice telling it to use the
  earlier result or answer with "unknown", and the trace records `loop: identical call
  blocked`. Two, not one, because a second look at a result is legitimate. Only exact repeats
  are caught; a model that varies its arguments is stopped by the turn and cost caps.
- **Tool inputs.** Every MCP tool argument now has bounds in its schema (lengths, ranges,
  allowed values, no newlines in ids). Out-of-range numbers used to be clamped silently; they
  are now an error result naming the field, so the model learns the limit and the trace shows
  the bad call.
- **Tool timeout.** Each MCP tool call is capped (`LMA_TOOL_TIMEOUT_S`, default 60 s). On
  timeout the model gets an error that says to narrow the request.
- Checked: 21 unit tests (`tests/unit/test_harness_caps.py`); live on the demo project, one
  run each: `--max-cost 0.03` stopped after one tool call at $0.036 (the cap is checked
  between turns, so it can overshoot by one turn), and the default cap left the same question
  accepted with 15/15 citations. Evidence: docs/evidence/harness/.
- Not done: per-file incremental graph re-index (the graph is still reloaded in full);
  detection of near-identical loops.

## D30 · 2026-12-11 · Skills and question memory for the question workflow

Context: of the 8 harness components, two had a part missing: no skill layer (03) and no
memory between questions (05).

- **Skills are files, loaded on demand.** One Markdown file per skill in `lma/skills/library/`
  (name, one-line description, version, at most 4,000 characters). The answerer's task carries
  only the index (570 characters for 5 skills); the agent calls the read-only MCP tool
  `load_skill` when one fits. Chosen over putting every rule in the system prompt: the report
  rule (rule 7 of answerer-v7) was paid for on every question and is now a skill
  (answerer-v8).
- **Skills are trusted, repository text is not.** Skills are written by us, checked in,
  contain no client code and are the same for every project. The prompt says so, and a test
  runs the injection scanner over every skill and checks that it names only real tools.
- **Workers get one more tool.** `load_skill` joins the 5 graph tools (`DEMO_TOOLS` is now
  6); `list_skills` is on the full server (16 tools).
- **Memory keeps only checked facts.** Only an answer that passed the citation check is
  remembered, and of it only the lines that carry a citation. Same rule as the playbook:
  learn from verified results only.
- **Freshness by file hash.** Each remembered line is tied to the sha256 of the files it
  cites (read from the ingested checkout). At recall the files are hashed again and a line
  whose file changed is dropped. Chosen over a time limit: a line is wrong when the code
  changed, not when it is old.
- **Recall is deterministic.** Word overlap between questions (Jaccard, threshold 0.6), at
  most 2 entries, in the planner after the approval gate. No model call. Recalled lines go
  into the briefing marked "memory" and their spans into the evidence of the citation check.
  Lines that read like instructions to an AI are not recalled.
- **Per project, off for evals.** `workspaces/<project>/memory/qa.json`, 200 entries at
  most. `lma ask` uses it by default (`--no-memory`); `lma eval`, `make demo` and the demo
  page do not, because a remembered answer would leak from one run of a case into the next.
- Measured (one run each unless stated; docs/evidence/skills-memory/): on the golden set the
  agent loaded a fitting skill in 12 of 13 cases; the score stayed 11/13 and the cost rose
  from $2.24 to $3.34. After two skills were corrected, `demo-refunds` passed 2/2 at about a
  quarter of its earlier cost and `osc-orders` passed 1/2 (it had failed in both Week 1
  runs and both full runs of this week). Memory recalled 12 lines for a reworded question; the second answer cost the same.
- Not done: skills for the migration workers; recall by meaning (the embeddings exist);
  a full golden-set run with the corrected skills; per-file incremental graph re-index.

## D31 · 2026-12-11 · Harness gaps closed: incremental graph update, recall by meaning, worker skills, trace export

Context: the four items D30 listed as not done, plus live proof for guards that were only
unit-tested.

- **Incremental graph update** (`lma/graph/sync.py`, `GraphStore.sync_project`). Every node
  and edge ingest writes carries `ingest_hash`. Re-ingest builds the graph as before, compares
  hashes with Neo4j and writes the difference; a changed file rewrites all nodes and edges
  that belong to it. `lma ingest --full` keeps the delete-and-reload path, and the first load
  of a project without hashes falls back to it. Rejected: skipping the parse of unchanged
  files now. Cross-file links (calls, HTTP, tables) are resolved over the whole project, so a
  partial parse needs a stored IR per file first; that is the next step for large solutions.
- **Question memory by meaning** (`lma/memory/qa.py`). Measured before building: paraphrases
  0.75-0.82 cosine, the same question about another table 0.89-0.91. A threshold alone would
  recall the wrong table's answer, so recall requires the same tables (planner lookup), then
  word overlap 0.6 or cosine 0.74. Vectors of a different embedding model are never compared.
  No embedding model on disk: word overlap only.
- **Skills for the migration workers.** One library, a `scope` per skill (`qa`, `dotnet`,
  `modeb`); `ClaudeFixWorker` adds the index and a `load_skill` tool for its profile. Skills
  loaded are recorded per attempt in the unit's evidence. The `sql` and `f1` profiles have no
  skills and are unchanged.
- **Trace export** (`lma/agents/otlp.py`, `lma trace-export`). OTLP/JSON built by hand and
  posted with httpx, no OpenTelemetry SDK dependency. The JSONL file stays the source of
  truth. Answer text and tool results are not exported; nothing is sent without an endpoint.
  Rejected: emitting live spans from the workflow. It would put a network call inside the run
  for no gain at one operator.
- **Measured** (each once; `docs/evidence/{graph-sync,skills-memory,worker-skills,
  trace-export,harness}/`): sync gave 0 differences against a fresh build after an append, an
  edit and a delete, and kept a note on an unchanged node. A reworded question was recalled
  by meaning at 0.75 and the invoices question was not; no cost saving. A PHP port loaded
  `php-loose-comparison` and verified 16/16, as it had without skills. A 10-span trace was
  accepted by Jaeger and read back. Live: third identical tool call blocked; all graph tools
  timing out did not crash the run; 3 stale memory lines dropped after a file change.
- Not done: incremental parsing; a Mode A run with the .NET skills; live spans; spans per
  model turn.

## D32 · 2026-12-11 · Week 1 feedback closed: framework spike, scorer wording for `osc-orders`, README sections

- **Second-framework spike.** D4 said the OpenAI Agents SDK was judged on paper only. It is
  now spiked (`docs/evidence/framework-spike/`): openai-agents 0.27.0 in a throwaway
  environment, our MCP tools, our prompt, our citation check, Gemini flash, two demo
  questions, two runs. Broke: wrapped tool results made our check reject two correct answers;
  default tracing uploads to OpenAI; approve-once-then-run paused again on the next tool
  call; no cost cap. Held: MCP stdio, a non-OpenAI model, the loop itself. The decision
  stands; the reason "no approval pause, no saved state" was wrong and is corrected in
  `docs/submission.md` section 2.4. The package is not a project dependency.
- **`osc-orders` scorer.** The third required fact was the regex `config`, for the expected
  caveat "which payment modules are active is configuration, not code". An answer that said
  the graph "does not show which modules are enabled" stated the caveat and failed. The check
  is now `config|modules? (are|is) (enabled|active|installed)`. Checked before changing:
  re-scoring every stored answer flips one earlier run (11 Dec, skills v8) to pass; both
  Week 1 runs and two other runs still fail, and the baseline still fails. Rejected: an LLM
  judge for this one case (Week 3 measures judge agreement separately), and leaving it, which
  kept failing a correct answer.
- **Golden set, run 3** (one run, skills v2, memory off): 12/13, baseline 1/13, $2.88, 281 s.
  `osc-orders` passes and would also pass the old check. `demo-report-slow` fails on the
  missing word "correlated", as it did in run 1.
- **README** now holds five example inputs with expected behaviour, the architecture sketch,
  the raw-loop-to-criterion table, the failures-to-tests table and a reflection section.
- `make demo` rehearsed after all of the above: 4/4 verified, 69.1 s.

## D33 · 2026-12-14 · Week 3 evals: a held-out set, failure categories, an LLM judge, and two fixes they forced

- **Two golden sets, two jobs.** `week3.yaml` (62 cases) is the dev set: prompts, skills and
  checks may be tuned on it. `heldout.yaml` (25 new cases, 4 projects) only measures. It was
  committed (`4a1b75f`) before any agent ran on it; a test forbids shared ids or questions.
  Options considered: split the 62 cases (rejected: all 62 were already used for tuning);
  write new ones (chosen).
- **Measured, 3 passes each, held-out set** (`docs/evidence/evals/week3-heldout/`): Opus
  75/75, Gemini 3.8 Flash 75/75, Haiku 68/75, Sonnet 58/75, no-agent baseline 15/75. GPT not
  run: no key on this machine; route and price are in place.
- **Failure categories are rules, not a model** (`lma/evals/failures.py`): hallucinated,
  uncited_claim, looped, bad_arguments, gave_up, wrong_tool, left_out. First run: 19 of 24
  failures were `uncited_claim`; no trial looped, sent bad arguments or used the wrong tool.
- **Fix 1 (checker).** The citation pattern refused paths with a space, and a line where the
  agent reports on its own search was treated as a claim. Both corrected. Designed on saved
  dev-set answers (Sonnet 51 to 66 of 76 on a recount). Live on the held-out set it did not
  move Sonnet: 58 to 59 of 75. Kept, because both were wrong behaviour.
- **Fix 2 (policy change).** Until now an answer with one uncited line after the retry was
  rejected whole. Now those lines are removed, the rest is checked again, and the trace
  records what was dropped (`uncited_dropped`). An invalid citation still rejects the
  answer. Why: the rule "no claim reaches the reader without a checked citation" holds
  either way, and rejecting a correct, cited answer for its summary sentence gave the reader
  nothing. Measured: Sonnet 58 to 74 of 75, live, 3 passes; 13 lines dropped in 12 trials.
  Cost: the reader loses those lines, and a dropped heading leaves its bullets untitled.
  Not rerun with fix 2: Opus and Gemini (both 75/75 before).
- **Step limit in the generic worker.** Gemini's first run crashed after 9 cases with
  LangGraph's recursion error. The worker now gives the model a last turn without tools at
  `max_turns`; in the full run that fired in 39 of 75 trials.
- **LLM judge: built, measured, not trusted yet.** claude-opus-5-5 grades saved answers
  against the case's `truth`. Agreement with the code checks on 150 answers: 62%, kappa
  0.01 (55% and 0.09 with the first prompt). It found 5 answers that pass the regex checks
  and state something false, and it confirmed the 15 `uncited_claim` rejections as correct
  answers. The code checks stay the pass/fail of record. The judge prompt was revised once
  and then frozen; a 30-answer blind sheet waits for human labels (`lma eval-labels`).
- **Noise.** Haiku scored 68/75 and then 63/75 on code that could not lower its score. A
  difference of five trials on this set is not evidence.
- **Held-out is no longer clean.** Fix 2 was chosen after seeing held-out failures. The next
  change to prompts or checks needs new held-out cases first.

## D34 · 2026-12-15 · Week 3 evals, part 2: a second held-out set, caveats kept, "nothing found" accepted, replay and gate

- **Second held-out set first.** D33 said the next check change needs new held-out cases.
  `lma/evals/heldout/heldout2.yaml` (16 cases, 4 projects) was committed (`0174a1a`) before the
  citation check changed (`20b92b8`).
- **Caveats are kept.** D33's drop rule also deleted lines that limit or doubt the answer,
  which left a more confident answer than the agent wrote. Now a plain uncited claim is
  still removed after the retry, and a caveat stays, marked `Not verified (no citation):`.
  Options considered: drop everything (D33; rejected: hides doubt), keep everything with
  the label (rejected: an uncited claim would reach the reader), split by wording (chosen).
  Limit: a wrong claim worded as a doubt is shown with the label.
- **A heading is not a claim** (`**Writers:**`).
- **"Nothing found" needs no citation** when the answer makes no claim and the worker made
  at least one search call. Without a search it is still rejected.
- **Measured on the fresh set, 3 passes** (`docs/evidence/evals/week3-heldout2/`): Sonnet
  46/48 before and 48/48 after (46 as run; 2 trials failed on a faulty check of ours, see
  below), Haiku 47 before and 45 after, Opus 46 after. All inside the noise: the change did
  no measurable harm and no measurable good to the score. Retries fell (Sonnet 20 to 15,
  Haiku 15 to 9).
- **Known cost of the "nothing found" rule.** One Haiku trial in 144 said "nothing found"
  after three searches on a question that has an answer, and was accepted on the first
  attempt; the old rule would have retried it. Next change, not made here because it needs
  new held-out cases: give a "nothing found" answer one more search before accepting it.
- **Replay and gate.** `lma eval-replay` scores saved answers with the current checks (no
  model, graph or checkout). `lma eval-gate` holds six committed results above floors in
  `lma/evals/gate.yaml` and runs inside `make verify`. The citation verdict cannot be
  recomputed offline (the tool line spans are not saved); the replay takes it from the row.
- **Checks corrected after runs, both counts published.** Three first-set cases got a
  `must_not_include` for false statements the judge found (Sonnet first run 58 to 56, Haiku
  68 to 64, Sonnet after fix 2 74 to 73; Opus and Gemini unchanged at 75). One second-set
  check was wrong (it matched a list of search terms) and was corrected.
- **Judge run is crash-safe.** A verdict is written after every call with an atomic file
  replace; a file from another judge model or prompt version is refused, not mixed.
- **Failure categories.** "No citation at all" counts as `uncited_claim`; `gave_up` is read
  from how the answer opens. One Haiku pass on the 62-case dev set: 53 passed; of 9
  failures 5 are `left_out`, 0 `uncited_claim`. `left_out` is the next category to work on.
- **Found, not fixed:** the graph has no write edge from osCommerce `install_4.php` to
  `administrators` (its table constants come through an include the PHP adapter does not
  resolve). Several wrong answers trace back to it.
- **Added 16 Dec:** GPT (gpt-6.2-sol, generic worker) on both held-out sets: 45/48 on the fresh
  set, 70/74 on the first set (one trial lost to the cost cap), $10.06 of real money in all.
- **Not done:** a Gemini rerun (real money; $0.89 of the approved $8 left),
  blind human labels. On 16 Dec the project owner reviewed the model's 30 suggested labels and
  confirmed all of them (not blind): judge vs review 22/30, kappa 0.47; checks vs review 23/30,
  kappa 0.13.


## D35 · 2026-12-17 · Week 3 evals, part 3: a completeness rule in the answerer prompt, rejected by a third held-out set

- **Context:** `left_out` was the top failure category on the dev set (5 of 9 Haiku failures).
  The planned fix was a prompt rule: cover every part of the question.
- **Held-out cases first:** `lma/evals/heldout/heldout3.yaml`, 16 fresh multi-part cases with strict
  checks, committed (12ce022) before the prompt changed. No-agent baseline 3/48.
- **Measured, three passes:** prompt v8 Sonnet 43/48, Haiku 42/48; prompt v9 Sonnet 43/48,
  Haiku 43/48. Retries 25 to 45 of 96 trials; cost per trial Sonnet $0.138 to $0.184, Haiku
  $0.011 to $0.018. On the dev set (one Haiku pass) v9 looked better: 53 to 56, `left_out` 5
  to 2.
- **Decision:** rejected and reverted; the code stays at `answerer-v8`. No gain on held-out
  data and a 33-64% higher cost is not a trade to make. The v9 runs are kept as evidence
  (`docs/evidence/evals/week3-heldout3/rejected-v9-*`).
- **Root cause, found in the failed trials:** not the prompt. The graph keeps one write edge
  per function and table (a second write to the same table is lost), has no column names or
  statement text, and the answerer has no tool that reads a source line. The answers said
  "unknown" for exactly those parts, as the prompt asks.
- **Consequence for the failure categories:** `left_out` is decided per file, so it also
  counts trials where the file was returned without the fact. It overstates "the model
  skipped it". Splitting it needs tool result text in the saved row.
- **Judge on the v8 answers of this set:** 42 of 96 correct, 53 partial, 1 incorrect, against
  85 of 96 passed by the code checks (agreement 53%, kappa 0.14). The checks overstate this set.
- **Next (each needs new held-out cases first):** one edge per statement with columns, or
  `read_source` for the answerer limited to cited lines.

## D36 · 2026-12-17 · Week 3 evals, part 4: `read_cited_source` for the answerer, kept

- **Context:** D35 found that the `left_out` failures come from what the answerer can see
  (one write edge per function and table, no statement text, no source tool). Yash approved
  giving the answerer a source-reading tool and a fourth question set (17 Dec).
- **Held-out cases first:** `lma/evals/heldout/heldout4.yaml`, 16 fresh cases, most about a detail
  that is only in the statement text, committed (3d1b8db) before the tool was in the main
  checkout. No-agent baseline 9/48. The tool was written in a separate worktree while the
  "before" runs were going.
- **Change (a deviation from the layout in CLAUDE.md, approved):** a seventh workflow tool,
  `read_cited_source`: at most 60 lines per call, only files in which the graph holds a
  function, class or endpoint, path-jailed, redacted, scanned for injected instructions.
  Prompt `answerer-v10` adds rule 9 (when to read). `read_source` (200 lines, any file)
  stays outside the workflow.
- **Not built as proposed:** "limited to the lines the graph cites". A second write to the
  same table is not in the graph, so that limit could not find it.
- **Measured, three passes, fourth set:** judge (claude-opus-5-5, judge-v2, unchanged)
  Sonnet 30 to 48 of 48 correct, Haiku 32 to 46; code checks Sonnet 47 to 48, Haiku 43 to 47;
  cost per trial Sonnet $0.228 to $0.126, Haiku $0.012 to $0.008; tool calls per trial 8.2 to
  5.7 and 7.7 to 5.5; retries 27 to 28 of 96.
- **Regression check, third set (used, so not a clean measurement):** code checks Sonnet 43
  to 47, Haiku 42 to 46; judge 42 to 95 of 96 correct. The four cases D35 named pass in all
  six trials each.
- **Decision:** kept. Gate floors added for the four new result files.
- **Limits:** judge and answerer are both Claude models and no person labelled this set; GPT
  and Gemini not run on it; 60 lines read makes every line in the range citable; the graph
  itself still has one write edge per function and table, which matters for planning and
  migration (they read the graph, not the source).
- **Next:** one READS/WRITES edge per statement with columns in the graph (needs a re-ingest
  of every target and new held-out cases); a person's blind labels on a sample of this set.


## D37 · 2026-12-17 · Week 3 evals, part 5: path checks, the weakened-agent test, one EVALS.md

- **Context:** the Week 3 checklist asks for things the repo had in substance but not in
  the form a reader can find: the measures and their reasons in one file, the rubric as a
  file, the two sets in two folders, checks on the route and not only the answer, and proof
  that a broken agent scores lower.
- **Why these five measures (EVALS.md, section 1).** The agent's output goes into a
  migration plan. The three ways it can hurt that plan are a wrong fact, an invented fact
  and a missing fact, so each is a measure with its own grader signal (code checks and
  judge `correct`; citation check and judge `incorrect`; judge `partial` and the
  `left_out` category). Safety is a measure because the input is untrusted client code.
  Cost and time are one measure because the target is millions of lines. Not chosen:
  answer length or style (no user asked), tool-call count as a goal in itself (it is
  reported under cost; fewer calls with a wrong answer is not better).
- **Why this judge.** Code checks stay the pass/fail of record because they are free,
  repeatable offline and cannot drift. They cannot see whether every part of a list is
  there, which is where the failures are, so a judge reads for that. `claude-opus-5-5`
  because it is the strongest model available through the local login at no charged cost,
  and a judge weaker than the answerer cannot catch its mistakes. Known price: it shares a
  vendor with three of the five answerers. It was accepted because a person's review
  agrees with it on 22 of 30 answers (kappa 0.47) and it never passed an answer that
  person failed; it is not used alone to accept a change (D36 moved both graders).
- **Why these two fixes.** They are the two largest failure categories, each at the time
  it was the largest: `uncited_claim` (19 of 24 failures on the first held-out run; D33,
  D34) and then `left_out` (5 of 9 on the dev set; D35 rejected a prompt fix, D36 kept a
  tool). Smaller categories (`gave_up`, `hallucinated`, 1 to 3 trials each) are inside the
  run-to-run noise and a fix for them could not have been measured.
- **Path checks** (`lma/evals/paths.py`, `lma eval-paths`, `make eval-paths`): seven rules
  on the tool calls saved with every trial. They are a second measure and never change
  whether an answer passes, so no new held-out set was written for them; the rules and the
  budget of 12 calls (the worker's turn limit) were fixed before any result was scored and
  not changed after. On 1,289 committed full-agent trials 63% pass every rule; the agent
  always reaches the right file and its waste is repeated calls (23% of trials) and guides
  loaded after the first search (38% of the trials that load one).
- **Weakened-agent test** (`lma eval --without-tool`, `make eval-weakened`): Haiku on the
  fourth held-out set, three passes. Full agent 47/48; without `search_code` and
  `read_cited_source` 16/48; without any retrieval tool 11/48; no agent 9/48. Judge 46, 9
  and 5 of 48 correct. The tool is removed in the MCP server, so the model cannot see it.
  A fourth-set run with a broken agent tunes nothing; it is in the run log as that.
- **What the test did not show:** a smaller model alone does not score lower on this set
  (Haiku 47/48, Sonnet 48/48). Reported as a limit of the set, not hidden.
- **Dev-set regression run for D36**, which D36 had only on the third held-out set: one
  Haiku pass, 53 to 58 of 62. One case that passed now fails (`osc-customer-delete`, 1 of
  3 on a rerun). Not fixed here: a fix is a prompt or graph change and needs new held-out
  cases first.
- **Layout (a deviation from the list in CLAUDE.md, recorded here):** case files moved to
  `lma/evals/dev/` and `lma/evals/heldout/`, each with a README; the held-out README holds
  the run log of every set. Committed result JSONs keep the old path in `cases_file`; they
  are history. The judge rubric is `lma/evals/judge_rubric.md`, loaded as the system
  prompt; the text is unchanged (`judge-v2`) and a test pins it.
- **Still open, and only Yash can close it:** blind labels
  (`docs/evidence/evals/week3-heldout3/blind-labels-12.csv`). The 30 existing labels were
  confirmed from a model's suggestions.
- **Next:** per-call evidence paths on the saved rows (so "read only what a search
  returned" can be checked); a skill-loading rule in the prompt to cut late guide loads and
  repeated calls, measured on a new held-out set with the path checks as the measure.

## D38 · 2026-12-17 · Week 3 evals, part 6: a check fixed on the dev set, expected tools per case, a one-tool weakened run

- **`osc-customer-delete` was a wrong check, not a regression.** D37 reported it as the one
  dev case that passed before D36 and failed after (1 of 4 trials). Reading the four
  answers: each lists all six deletes with the right lines, in plain words ("address book
  rows", "basket rows", "who's-online row"); the check demanded the literal table names.
  The judge rated 3 of 3 correct. The patterns of this one dev case now accept both forms.
  Rescored offline (`lma eval-replay`): after D36 59 of 62, before 53 of 62 (unchanged),
  no case that passed now fails. Why this is allowed without new held-out cases: it changes
  one case of the dev set, which exists to be tuned on; no held-out case, prompt, skill,
  tool or scorer changed. What it does not prove: one Haiku pass each.
- **`expect_tools` per case** (`lma/evals/golden.py`, rule `expected_tools` in
  `lma/evals/paths.py`): the 16 cases of the fourth held-out set name the tool their truth
  cannot be reached without. Final agent 93 of 96 trials, the agent before
  `read_cited_source` 24 of 96, weakened runs A and B 0 of 96, run C 32 of 48. Written
  after the runs by someone who had seen the tool calls, so it describes and does not
  predict; the case file says so. Path checks still never change pass/fail. The seven
  general rules and their numbers are unchanged (806 of 1,289).
- **Run C of the weakened-agent test:** Haiku without `search_code` only. 38 of 48 on the
  code checks (60-96%), judge 36 of 48 correct. With D37's runs the score falls in steps:
  47, 38, 16, 11, and 9 with no agent. Every pass of run C is below every pass of the full
  agent, but the intervals touch; reported as that.
- **Human labels:** Yash reviewed the 30 labels again on 17 Dec and confirmed them as his.
  EVALS.md now describes them as human labels by the project owner. How they were first
  made (16 Dec) stays recorded in `docs/evidence/evals/week3-heldout/README.md`.
- **Still open:** a second labeller; expected tools for the other sets, written before a
  run; per-call evidence paths on saved rows.

## D39 · 2026-12-18 · Week 3 evals, part 7: the retry searched again; retry text changed (answerer-v11), measured on a fifth held-out set

- **What the path checks had wrong.** D37 reported "the agent repeats a call in 23% of
  trials". Read one answerer attempt at a time (`steps` on the saved rows), an identical
  call inside an attempt happens in 3 of 1,634 saved trials. The repeats are the retry
  after a rejected citation check: 30% of trials are retried, and the second attempt ran
  the search again. On the fourth set that was 30% of Sonnet's cost.
- **Rules re-cut** (`lma/evals/paths.py`): `no_repeat` and `skill_first` read one attempt
  at a time; new rule `no_redo_on_retry`. A trial that failed the old `no_repeat` fails one
  of the two now (general rules on the 23 earlier files: 806 to 807 of 1,289). This is a
  change to a rule after results were seen; it is recorded in the module, the write-up and
  here, with both totals. Path checks still never change pass/fail.
- **The one change:** `ANSWERER_RETRY` (`lma/agents/prompts.py`, version `answerer-v11`):
  repair the lines the check named, keep the lines that are cited, call a tool only for
  evidence that is in neither the briefing nor the previous answer. Why a prompt and not
  code: the evidence of both attempts already counts in the citation check; the model was
  only never told. Alternative not taken: carry the first attempt's tool results into the
  retry (more tokens on every retry; kept as an option if retries stay costly).
- **Held-out set first:** `lma/evals/heldout/heldout5.yaml`, 12 fresh cases, with
  `expect_tools` per case, committed (`51350d9`) before the change and before any run.
- **Measured, three passes each:** Sonnet 36/36 before and after, Haiku 35/36 before and
  after, judge 36/36 for all four. Tool calls made by retries: Sonnet 45 (14 retries) to 0
  (9 retries), Haiku 6 to 1. Cost per Sonnet retry $0.072 to $0.051. Kept.
- **What it does not prove:** the set is at the ceiling, so it shows no harm to answers and
  could not show a gain. The cost per trial fell more than the change explains (fewer
  trials happened to be retried); the per-retry numbers are the effect.
- **Regression checks:** fourth held-out set on Sonnet 48/48 before and after, retry calls
  67 to 6, cost per trial $0.126 to $0.116; the judge has 46/48 correct against 48/48, both
  partial answers from single-attempt trials that never saw the changed text. Dev set, one
  Haiku pass: 59 to 58 of 62; `eshop-winforms-routes` fails (single attempt; 3 of 3 on a
  rerun; flaky). `osc-remove-order` was a too-literal dev check, the same kind as in D38,
  and was fixed the same way (judge 6 of 6 correct).
- **Model against tools:** Sonnet without `search_code` and `read_cited_source` on the
  fourth set scores 19/48 (judge 8/48), Haiku 16/48. The tools decide the score; the model
  does not, at either tool level. So the weakened-agent test is a tool test on this set.
- **Not done:** fewer first-answer rejections (the cheaper fix); the guide-loading order; a
  set hard enough to separate model sizes; a second human labeller.

## D40 · 2026-12-18 · Week 3 evals, part 8: a held-out set that is run once; a quick weakened-agent check

- **Why:** every held-out set so far was run twice, before and after the change it was
  written for. That is a fair way to measure a change, but it leaves no result of the
  finished agent from a single run on unseen cases, which is what "held-out, run once"
  asks for. The plain version was missing.
- **What:** `lma/evals/heldout/heldout6.yaml`, 12 fresh cases with `expect_tools`,
  committed (`c4e958e`) before any run. One run of three passes on Sonnet and one on
  Haiku with the agent as it stood (answerer-v11). Rule written into the file, the run log
  and the Makefile: no second run for a number, no change because of what it shows.
- **Measured:** Sonnet 34/36 on the code checks (judge 33/36 correct), Haiku 36/36 (judge
  34/36), no agent 9/36. Expected tools called 36/36 on both; no retry searched again
  (21 of 21).
- **Reported, not fixed:** Sonnet answered one eShop question from the ported copy of a
  controller and not the legacy one, in 2 of 3 trials. The judge marks three answers to
  one demo question partial where the regex passes. Fixing either now would mean tuning
  on this set, so both go to the known gaps in EVALS.md. A fix needs a new set first.
- **Quick weakened-agent check:** `make eval-weakened-smoke` runs 6 sampled cases of the
  fourth set with all tools and without `search_code` and `read_cited_source`, then the
  path checks on both (about 4 minutes; the full run takes 16). Measured once, seed 1:
  code checks 6/6 against 4/6, path checks 6/6 against 0/6. The seed was not chosen after
  the result; the sample drew 3 of the 5 cases that pass without the tools, and the
  write-up says so.
- **Also in EVALS.md:** the grading function of each measure by name, the trade-offs
  between measures as their own subsection, and the standard deviation over passes next
  to the baseline numbers (gain against noise).
- **Alternative not taken:** calling the fourth or fifth set "run once". They were run
  once per agent version, which is not the same thing, and the log says which is which.
