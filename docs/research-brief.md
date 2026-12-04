# AI Legacy Migration Agent – Research Brief

Prepared for Yash · December 2026

## 1. The Idea

An AI agent that reverse-engineers a legacy SaaS application and migrates it to a modern stack while keeping every feature, workflow and business rule intact. It maps the whole codebase, including dependencies across multiple repositories, before it rewrites anything.

We start with two migration paths instead of any-to-any:

- **Legacy PHP → Node.js/TypeScript or Python**

- **Legacy .NET Framework → Python (FastAPI)**

## 2. Market Opportunity

- The legacy modernisation market is about **\$25.8B in 2026** and is projected to reach **\$46.5B by 2030**.

- Migration firms say legacy .NET is the most common migration they handle. It covers .NET Framework 4.x, VB.NET, Classic ASP, WCF and Web Forms.

- Legacy PHP is a large mid-market pool. Companies move off it for performance, hiring and real-time features. Two critical PHP runtime vulnerabilities disclosed in October 2026 (PHP2Shell) have made the case more urgent.

- Demand is global. One vendor reports that 58% of its inbound modernisation enquiries came from outside the US, with India at 8.3%.

## 3. Existing Solutions

| Tool | Approach | Limitation |
|----|----|----|
| Moderne (OpenRewrite) | Deterministic recipes | Only applies changes someone has already written a recipe for. Suited to upgrades, not open-ended rewrites |
| Modelcode Morph | Spec-driven generative migration with human approval | A fixed list of supported paths (Py2→3, Java 8→21, COBOL→Java, Ada→C++) |
| vFunction | Architectural decomposition | Java and .NET monoliths only. It restructures code rather than translating it |
| AWS Transform / Amazon Q | Agentic, cloud-led | Built around moving workloads onto AWS |
| GitHub Copilot modernisation agent | Assess, plan, fix, validate | .NET moving to Azure only |
| Google Migration Agent | App-level conversion | Mobile only (React Native/iOS → Kotlin) |
| IBM Bob | Enterprise coding agent | Mainly Java and IBM shops |

**What we found:** no major player targets PHP → Python/Node or .NET → Python for mid-market SaaS. Cloud vendors push customers towards their own platforms.

## 4. Where Current Solutions Fall Short

1.  **Multi-repo understanding.** Agents complete the edits they can see but miss dependencies in other repos, such as auth middleware, DTOs and sibling tests. Sourcegraph calls this the "80% problem". A recent benchmark found that agents fail to carry changes all the way through dependency chains.

2.  **Missing business intent.** The reasons behind odd legacy logic live outside the code, in tickets, contracts and people's heads. Agents can't tell deliberate quirks from accidental ones.

3.  **Proving equivalence.** Code that looks correct is not the same as code that behaves identically. Agents can overfit to existing tests. Money arithmetic (decimal vs float), dates and timezones are common traps.

4.  **Non-functional parity.** One Java→Node migration passed its functional tests but failed under realistic load.

5.  **Database logic.** Stored procedures and dynamic SQL often need near-complete rewrites after AI conversion.

6.  **Long autonomous runs fail.** Agent reliability drops sharply as tasks get longer. One team ran hundreds of agents unsupervised and ended up with a system where nothing worked.

## 5. How We Close the Gaps

| Gap | Our answer |
|----|----|
| Multi-repo blindness | A persistent **code knowledge graph** covering all repos, APIs, DB tables, queues and config, built with static analysis plus runtime traces |
| Missing intent | **Intent ingestion** from Jira, Confluence, commit history and short guided client interviews. Unexplained logic is flagged for a human decision |
| Equivalence | **Characterization tests** generated before migration, plus **shadow traffic** that runs old and new side by side and compares outputs |
| Performance | Load-test parity gates on every migrated slice |
| Database | Keep the existing DB at first. Treat stored procedures as a separate, human-reviewed track |
| Long-run drift | **Strangler-fig, slice-by-slice** migration. Each slice is a reviewable PR with a human approval gate |

## 6. Why Narrow Paths Win

- Agents work much more reliably when source and target idioms are fixed and well understood.

- We can build path-specific rule libraries, for example WCF → REST, Web Forms → API + SPA, Laravel/CodeIgniter patterns → FastAPI/Express, and decimal handling.

- Using Python as the target for both paths lets us reuse code generation, testing and deployment tooling.

## 7. Risks

- Big vendors could widen their coverage. Our defence is depth on our two paths plus mid-market service.

- Client codebases may have zero test coverage, so characterization testing has to be excellent.

- Clients will be anxious about trusting AI output, so accountability and human sign-off must be visible.

## 8. Recommended Next Steps

1.  Pick one or two real pre-sales clients, one PHP and one .NET, as design partners.

2.  Build the discovery layer first (knowledge graph + feature map + test generation). It is valuable on its own as a paid assessment.

3.  Add migration of one vertical slice with shadow-traffic verification.

4.  Measure: % of code auto-migrated, parity pass rate, engineer hours saved.

## 9. Goal: An Internal Migration Platform

This is an internal project. The goal is a reliable, consistent agent that any delivery team in the company can use on legacy migration projects, making delivery faster and more consistent.

## 10. Handling Very Large Codebases (e.g. 100 repos × 100k LOC)

No model can hold 10M lines, so the system never reads everything at once. It works in four layers:

1.  **Deterministic indexing (no LLM).** Roslyn for .NET, PHP-Parser for PHP, tree-sitter as a fallback. This extracts classes, functions, calls, routes, SQL and config in parallel, with no hallucination.

2.  **Knowledge graph.** Nodes are functions, classes, endpoints, DB tables and queues. Edges are calls, reads, writes and publishes. Repos are linked across their boundaries through HTTP routes, shared tables, queue topics, shared libraries and config.

3.  **Hierarchical summarisation.** LLMs summarise bottom-up (function → file → module → repo), then cluster the code into business features using graph structure and optional runtime traces.

4.  **The graph is the memory.** Agents query it rather than holding code in their context.

## 11. Multi-Agent Design

An orchestrator plans from the graph and never reads raw code. Each sub-agent gets one slice plus its graph neighbourhood.

| Agent        | Responsibility                                               |
|--------------|--------------------------------------------------------------|
| Cartographer | Per-repo summaries and feature map                           |
| Contract     | APIs, schemas and integration points between repos           |
| Intent       | Context from Jira, commits and docs; flags unexplained logic |
| Test         | Characterization tests pinning current behaviour             |
| Migration    | Rewrites one feature slice in the target stack               |
| Verifier     | Parity tests and output comparison; sends failures back      |

## 12. Keeping the Graph Current

- **Commit-triggered updates:** Git webhooks re-parse only the changed files. Nodes store a content hash and commit SHA.

- **Lazy dirty propagation:** changed code marks its summaries stale up the hierarchy, and they are rebuilt only when needed.

- **Contract ripple:** API, DB or message format changes flag every dependent caller across repos.

- **Drift alerts:** legacy and new code are linked by "migrated to" edges. A legacy change to an already-migrated slice triggers re-verification.

- **Slice-level freezes:** only the slice being migrated is frozen, so the client keeps shipping elsewhere.

- **Versioned snapshots:** every plan is tied to a graph snapshot for audit and debugging.

## 13. How Delivery Teams Will Use It

The agent is the central engine; developers supervise and make decisions. A typical team is 3–4 people instead of 5–6:

| Role | Responsibility |
|----|----|
| Migration architect | Owns the plan, approves specs, makes design calls (e.g. WCF → REST) |
| Slice reviewers (×2) | Review PRs, resolve flags, handle the 10–20% the agent can't do reliably |
| Verification / DevOps | Test harness, shadow traffic, cutover |

Project flow: **discovery** (weeks 1–2) → **slice-by-slice migration** with PR review → **cutover** with shadow traffic and gradual rollout. Target: compress 3–4 month projects towards 6–10 weeks. This is an estimate to validate in pilots.

## 14. Platform Requirements for Company-Wide Use

- **Self-service onboarding:** teams connect repos and get a feature map and plan without the core team's help.

- **Project isolation:** a separate graph and workspace per client project. Client code never mixes.

- **Reliability metrics:** parity pass rate, % of slices auto-migrated, review rejection rate.

- **Compounding knowledge:** patterns and fixes from each project become reusable rules.

- **Playbooks and training:** a standard way of working for review, approval and flag handling.

## 15. Rollout Plan

1.  **Core team:** use it on one real PHP or .NET project.

2.  **Pilot:** one or two friendly delivery teams.

3.  **Company-wide:** open up once reliability metrics hold across pilots.

## 16. Known Blockers and Hard Problems

None of these make the idea impossible, but each must be planned for from day one. The riskiest one is \#1: validate it on a real client codebase before building advanced agents.

| \# | Blocker | Severity | Mitigation |
|----|----|----|----|
| 1 | **Running the legacy system:** old PHP versions, Windows/IIS for .NET Framework, licensed DBs, missing config and secrets | Critical | Make environment reproduction (containerising the old stack) a core capability |
| 2 | **Equivalence can't be fully proven;** many clients won't share production traffic | Critical | Characterization tests + recorded or synthetic traffic + edge-case review. Promise a confidence level, never "guaranteed identical" |
| 3 | **UI layer:** Web Forms and legacy PHP mix HTML, logic and state | High | v1 scope is backend and APIs; UI rebuild is semi-manual |
| 4 | **Client code security:** contracts may forbid external LLM providers | High | Support private cloud and self-hosted model deployment options early |
| 5 | **Dynamic code:** PHP magic methods, eval, dynamic includes; .NET reflection and DI | Medium | Runtime tracing fills gaps; accept the graph is never 100% complete |
| 6 | **Idiom gaps:** decimal vs float, LINQ, Entity Framework, WCF | Medium | Hand-built, path-specific rule libraries, maintained over time |
| 7 | **LLM cost at 10M LOC** | Medium | Caching, smaller models for routine work, lazy re-summarisation |
| 8 | **Non-determinism / consistency** | Medium | Fixed prompts, pinned model versions, evaluation suites |
| 9 | **Adoption:** reviewers become the bottleneck; teams redo work by hand if they don't trust the output | Medium | Early wins, visible reliability metrics, clear review playbooks |

## 17. Detailed Architecture (Six Layers)

| Layer | Purpose | Key components |
|----|----|----|
| 1\. Intake & environment | Collect code and run the legacy app | Repo connectors (GitHub, GitLab, Azure DevOps), DB schema/config import, environment builder (Docker / Windows containers), secrets vault |
| 2\. Analysis | Read code without AI; observe it running | Roslyn (.NET), PHP-Parser, tree-sitter; DB schema and stored procedure extraction; runtime tracing (Xdebug, OpenTelemetry) |
| 3\. Knowledge | The agent's memory | Graph DB (e.g. Neo4j), vector store of summaries, feature map, path-specific rule library |
| 4\. Agent workshop | Plan and execute work | Orchestrator + sub-agents (cartographer, contract, intent, test, migration, verifier); model gateway routing to large/small or self-hosted models |
| 5\. Verification | Prove behaviour matches | Recorded-behaviour tests, synthetic edge-case data, old-vs-new diff engine, shadow traffic, performance tests |
| 6\. Delivery | Human sign-off and tracking | PR generation, review dashboard, reliability metrics, per-project isolation |

Flow: collect and run → inspect → map → rewrite slice by slice → verify against legacy → human sign-off.

## 18. Reverse Engineering Process

1.  **Read the skeleton:** parsers list every function, page, query and setting, and what calls what. No AI, so nothing is invented.

2.  **Join the repos:** match HTTP calls to endpoints, shared DB tables, queue topics and shared libraries into one system-wide map.

3.  **Watch it live:** run the app (manual walkthroughs or replayed usage) with tracing on to capture real call paths and DB effects, revealing hidden links and dead code.

4.  **Understand meaning:** AI summarises bottom-up (function → file → module), groups code into business features, and writes plain-language business rules per feature.

5.  **Check with humans:** unexplained logic is flagged and resolved with the client's team. The output is a client-readable feature list, which becomes the approved migration blueprint.

## 19. Solving the Two Critical Blockers

### Blocker 1: Running the legacy app

- **Day-one checklist:** the client provides runtime versions, DB, server settings and external services before kickoff.

- **Reusable environment templates:** prebuilt containers for common stacks (e.g. PHP 5 + MySQL, .NET Framework 4 + IIS + SQL Server).

- **Agent-assisted setup:** the agent infers requirements from code/config, starts the app, reads errors and fixes them iteratively.

- **Fallback:** capture behaviour from the client's staging or test environment by recording inputs and outputs.

### Blocker 2: Proving equivalence

- **Recorded behaviour first:** capture inputs, outputs and DB changes from the legacy app; these become the tests the new code must pass.

- **Synthetic edge-case data:** when production data isn't available, generate realistic data including zero/huge amounts, odd dates and empty fields.

- **Shadow traffic (where allowed):** mirror real requests to old and new apps and compare responses invisibly.

- **Gradual cutover:** 1% → 10% → 50% → 100% of users, with monitoring and instant rollback.

- **Confidence scoring:** each feature gets a confidence score; money, auth and regulated logic always get senior review.

## 20. Scope Decision: Backend + Frontend in v1

Most clients want a modernised app, not just new backend code: APIs plus a modern frontend, usually keeping the existing database at first. Database moves (e.g. SQL Server → PostgreSQL) and cloud migration are treated as later or optional phases. **v1 therefore covers both backend and frontend.**

### Frontend approach

1.  **Screen mapping:** the agent extracts each legacy screen's fields, actions, events and the backend logic it calls into a clean screen spec (untangling Web Forms / PHP templates).

2.  **Paired generation:** each screen spec produces a Python API endpoint and a matching React page, built together so they stay in sync.

3.  **UI parity testing:** automated browser tests (e.g. Playwright) run the same actions on old and new screens and compare results and saved data.

4.  **Like-for-like by default:** v1 reproduces the existing layout and behaviour in the new stack. A visual redesign is a separate client option needing designers, with the agent assisting.

## 21. Why Build This vs. Using Claude Code Directly

Claude Code alone works well on small codebases, but on large multi-repo migrations it lacks persistent system-wide context, a standard process and built-in verification.

| Aspect | Claude Code alone | Our migration agent |
|----|----|----|
| System understanding | Rediscovered each session; sees a slice at a time; misses cross-repo links | Persistent knowledge graph across all repos, kept current and shared by the team |
| Legacy environment | Worked out from scratch each project | Reusable environment templates and agent-assisted setup |
| Verification | Whatever the developer remembers to check | Built-in behaviour recording and automatic old-vs-new comparison |
| Process | Varies by developer and prompts | Fixed, repeatable steps and approval gates across all teams |
| Learning | Lost when the project ends | Rules and fixes saved and reused on every future project |

### What it is: an agent system

This is an autonomous agent system, not passive tooling. The orchestrator plans from the graph and assigns work; sub-agents test, rewrite, verify and fix in loops without step-by-step prompting. Humans act at approval gates.

The reasoning comes from a foundation model (e.g. Claude), as with every commercial agent. Our IP is everything around it: the knowledge graph, environment builder, verification system, migration rule library and process. **Claude is the brain; our system is the body, memory and rulebook.** Claude Code or Claude models can serve as the worker layer inside it.

## 22. Is the Agent Worth Building? Where the Time Goes

Yes. Our delivery teams confirm that most migration time goes into understanding, testing and fixing: finding where a feature lives in the legacy code, how it works and what it touches. Code writing is already fast with Claude Code. The agent targets exactly the slow part, which Claude Code re-discovers from scratch each session.

- **Speed gain comes from less rework,** not faster typing. A cut from about 3 months to 1–2 months is plausible on large projects, to be validated in pilots.

- **Not worth it for small projects** (1–2 repos, ~50k LOC): Claude Code plus a good developer is enough. Value grows with project size and repeat use across teams.

### Build order (follows where time is lost)

1.  **Discovery:** ask "where is the invoice discount logic and what does it touch?" and get every file across repos, DB tables, screens and plain-language rules instantly. Valuable on its own.

2.  **Testing:** record legacy behaviour per feature as ready-made tests, so rewrites are checked immediately.

3.  **Fixing:** impact warnings before something is missed (e.g. "this rule is also used by reports").

4.  **Automated rewriting:** last and least urgent, since Claude Code already writes code well.

## 23. Tool Evaluation: REA (Reverse Engineer Anything)

**What it is:** an open-source (MIT) MCP server and CLI that lets agents such as Claude Code reverse-engineer software **without source code**: native binaries, JavaScript/Electron apps, websites, .NET assemblies, Android apps and recorded runtime/network activity. Analysis runs locally, and results include evidence and stated limitations. Source: github.com/morluto/rea.

**Verdict:** a useful plug-in tool, not the foundation of our agent. Our clients provide source code; REA is built for when source is unavailable. It does not parse PHP source, build cross-repo graphs or perform migrations.

| Where it helps us | How |
|----|----|
| Missing source | Inspect legacy .NET DLLs with lost source, or third-party libraries, and explain their behaviour |
| Behaviour capture | Runtime and network recording can feed the verification layer |
| Trustworthy output | Copy its evidence-plus-limitations pattern for our feature map |
| Client security | Local analysis keeps code on our machines |

**Cautions:** deep native analysis relies on commercial tools (IDA, Hopper) that need proper licences. Vet the tool security-wise before running it on client code.

## 24. Environment Resolver: Handling Runtime and Version Edge Cases

One general component handles every runtime problem (mixed .NET/PHP versions, OS dependencies, missing packages, external services, missing config) instead of solving each case separately.

**Principles**

- **Reading never depends on running.** Parsers handle all versions (.NET Framework to .NET 10, PHP 5 to 8), so discovery always works.

- **One sandbox per repo.** Each repo runs in its own container at its own version; repos talk over a network. Mixed versions across 100 repos are fine.

- **Every fix becomes a reusable recipe** in the runtime catalogue, so each project makes the next easier.

### Fallback ladder (per repo)

1.  **Exact match:** detect the version from project files (.csproj, global.json, web.config, composer.json) and use a catalogue environment.

2.  **Close match + repair:** nearest version, build, read errors, fix in a bounded loop.

3.  **Run with stand-ins:** mock external services (payment, LDAP, licensed APIs); build a DB from its schema with synthetic data.

4.  **Run at the client's end:** lightweight recorder on the client's staging environment.

5.  **Read only:** static analysis only, marked lower confidence and flagged for humans.

### Edge-case playbooks

| Case | Approach |
|----|----|
| .NET Framework needs Windows/IIS | Windows containers or Windows VMs |
| Packages removed from NuGet/Packagist | Internal package mirror; inspect orphan DLLs with REA |
| Missing config and secrets | Day-one client checklist; safe placeholders meanwhile |
| Date/time-dependent logic | Frozen clock for repeatable results |

### Capability report

Each repo is labelled: **fully runs**, **runs with stand-ins**, **runs at client only**, or **read only**, so everyone knows how far to trust its results.

## 25. Edge-Case Coverage Matrix

Typical migration tools and plain AI-assisted approaches handle the happy path: one repo, modern runtime, clean code. Real legacy projects fail on the edge cases below. Each one has a defined handling strategy in our design. "Covered" means the agent detects the case and applies a strategy; where judgment is needed, it escalates to a human instead of guessing.

### A. Scale and codebase structure

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 1 | 100+ repos, 10M+ lines | Exceeds model context; agents see fragments | Deterministic indexing; knowledge graph as memory; agents get one slice plus its graph neighbourhood |
| 2 | Monorepo with many apps | Boundaries unclear | Module detection from namespaces, build files and deploy configs |
| 3 | Copy-pasted code across repos | Migrated twice, then diverges | Clone detection via content hashes; migrate once as a shared library |
| 4 | Dead code | Effort wasted migrating unused code | No inbound edges + no runtime hits → flagged; client confirms before skipping |
| 5 | Generated code (ORM proxies, designer files, WSDL proxies) | Translated line by line, producing junk | Detect generated markers; regenerate with target-stack tooling |
| 6 | Third-party libraries committed into the repo | Translated as if it were app code | Fingerprint known packages; replace with target-stack equivalents |

### B. Cross-repo integration

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 7 | Service URLs built dynamically or stored in config | Links between repos invisible | Resolve from config + runtime traces; unresolved links stored and surfaced, never dropped |
| 8 | Several repos sharing one database | Hidden coupling; wrong migration order | Table nodes with read/write edges from every repo; order respects writers |
| 9 | Cron jobs, Windows services, scheduled tasks, queues | Entry points missed entirely | Index crontabs, Task Scheduler exports, service configs and queue topics as entry points |
| 10 | Private internal packages (NuGet/Composer feeds) | Dependency code unavailable | Ingest private feeds; treat each package as a repo in the graph |
| 11 | File-based integration (shared folders, FTP drops, CSV imports) | Not visible as code links | Detect file I/O paths as graph nodes; mock in test environments |
| 12 | Hard-coded IPs, hostnames, environment-specific branches | Breaks in the new environment | Extract into config; parameterise in the target |

### C. PHP specifics

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 13 | Dynamic includes, variable functions, magic methods, eval | Static analysis can't see the calls | Runtime tracing fills gaps; such nodes marked "dynamic" with lower confidence |
| 14 | Global state (\$\_SESSION, \$GLOBALS, register_globals) | Implicit data flow lost | Model as explicit state; map to request context and session store |
| 15 | HTML, logic and SQL mixed in one file | Can't separate UI from behaviour | Screen-spec extraction splits UI, logic and data access |
| 16 | Deprecated functions (mysql\_\*, ereg) and loose type comparisons | Subtle behaviour changes | Idiom rule library; type-juggling cases get explicit tests |
| 17 | Homegrown custom frameworks | No known patterns to rely on | Generic call graph + route inference from runtime traces |

### D. .NET specifics

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 18 | Reflection, DI containers, late binding | Calls invisible to parsers | Read DI registrations and config; confirm with runtime traces |
| 19 | Web Forms ViewState, postbacks, code-behind events | No clean API boundary | Screen-spec extraction of events → API endpoints + React state |
| 20 | WCF, SOAP, .asmx services | External consumers depend on exact contracts | Extract contracts from WSDL/ServiceContract; REST + OpenAPI, with compatibility shim where external clients exist |
| 21 | Entity Framework / LINQ semantics (lazy loading, deferred execution) | Same code, different queries and results | Rule library mapping to SQLAlchemy; query-level parity tests |
| 22 | decimal vs float, banker's rounding, DateTime kinds, culture formatting | Silent money and date errors | Mandatory idiom rules; property-based tests on money and date functions |
| 23 | COM interop, P/Invoke, registry, EventLog | Windows-only, no direct equivalent | Flagged; run in Windows VM tier; redesign via human decision |
| 24 | Mixed .NET versions across repos (Framework 4.8 + .NET 8/10) | One environment can't run all | Environment Resolver: one container per repo at its own version |

### E. Runtime and environment

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 25 | Runtime version unclear or conflicting | Wrong environment, endless setup | Multi-signal detection + day-one client checklist |
| 26 | Packages removed from public registries | Build fails | Internal package mirror; inspect orphan DLLs with REA |
| 27 | Missing config and secrets | App won't start | Client checklist; safe placeholders meanwhile |
| 28 | App won't run anywhere we control | Testing blocked entirely | Fallback ladder down to client-side recording or read-only, with a confidence label |
| 29 | Licensed components (Crystal Reports, Telerik, etc.) | Can't run or redistribute | Identify early; map to target alternatives; confirm licences with client |

### F. Database

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 30 | Business logic in stored procedures and triggers | Invisible to app-code tools | Parse T-SQL/MySQL procedures into the graph; separate human-reviewed track to keep or move |
| 31 | Dynamic SQL built by string concatenation | Queries unknown until runtime | Capture executed queries at runtime; parameterise in target (also fixes SQL injection) |
| 32 | Huge production databases or PII | Can't copy for testing | Schema + masked subset + synthetic data |
| 33 | DB-specific behaviour (collation, case sensitivity, NULLs, implicit conversion) | Results differ after migration | Keep the same database in v1; DB-level parity tests |
| 34 | No foreign keys; relationships only implied | Data model misunderstood | Infer relationships from joins in code |

### G. Frontend

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 35 | Screens tangled with business logic | Can't rebuild cleanly | Screen specs → paired API + React page |
| 36 | jQuery plugins, ActiveX, IE-only behaviour | No modern equivalent | Inventory and map to React equivalents; IE-only items flagged |
| 37 | Reports, PDF and Excel exports | Layout and totals drift | Output diffing of generated files (structure + values) |
| 38 | Auth flows, SSO, role-based screens | Permission gaps after migration | Explicit auth mapping; role-by-role access matrix tests |

### H. Business logic and intent

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 39 | Undocumented quirks ("the bug is a feature") | Agent "fixes" behaviour users rely on | Intent agent flags; reproduce by default; client decision recorded |
| 40 | Hard-coded special cases for specific customers | Silently dropped | Flagged and confirmed with client |
| 41 | Time-dependent logic (month-end, fiscal year, DST) | Tests pass today, fail later | Frozen clock and time-travel tests |
| 42 | Nondeterminism (random IDs, unordered queries) | False parity failures | Normalisation rules in the diff engine |

### I. Verification

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 43 | Zero existing tests | Nothing to verify against | Characterization tests generated from legacy behaviour |
| 44 | No access to production traffic | Shadow testing impossible | Recorded and synthetic traffic with edge-case generation |
| 45 | Side effects, performance, concurrency, transactions | Functional tests miss them | Side-effect capture via mocks; load tests; transaction tests |
| 46 | Agent overfits to tests | Passes tests, still wrong | Hidden holdout tests and mutation testing |

### J. Change during migration

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 47 | Client keeps changing legacy code | Migrated slices go stale | Commit webhooks, drift alerts, slice-level freezes |
| 48 | Old and new systems running side by side | Sessions and data out of sync | Routing proxy, shared database, session bridge |

### K. AI-specific risks

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 49 | Hallucinated answers | Wrong facts presented confidently | Evidence-required citations; "unknown" is an allowed answer |
| 50 | Inconsistent outputs | Results vary between runs | Pinned model versions, fixed prompts, eval suite |
| 51 | Model deprecated or swapped | Quality silently changes | Model gateway + eval suite rerun on every swap |
| 52 | Cost blow-up at scale | Budget overruns | Caching, small models for routine work, lazy summaries, per-project budgets |
| 53 | Long autonomous runs drift or loop | Broken output piles up | Small slices, bounded retries, human gates |
| 54 | Prompt injection via code comments or docs | Agent follows malicious text | Repo content treated as data; read-only tools; sandboxed execution |

### L. Security and compliance

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 55 | Client forbids external LLM providers | Tool can't be used | Self-hosted model option via gateway |
| 56 | Secrets committed in source | Leaked to model or logs | Secret scanning and redaction before any LLM call |
| 57 | PII in data or logs | Compliance breach | Masking in test data and logs |
| 58 | Multiple clients on one platform | Code or data mixing | Per-project isolated workspace, graph and storage |

### M. People and process

| \# | Edge case | Why it usually fails | Our solution |
|----|----|----|----|
| 59 | Client experts unavailable | Questions block progress | Async, batched question queue; work continues on other slices |
| 60 | Reviewers become the bottleneck | Agent output piles up | Risk-based review: low-risk slices fast-tracked with tests; money and auth always senior |
| 61 | Scope creep ("also add X while migrating") | Equivalence baseline lost | Like-for-like baseline; enhancements tracked as a separate phase |
