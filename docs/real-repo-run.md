# Real-repo runs: osCommerce 2.3.4 (legacy PHP) and eShopModernizing (legacy .NET)

Sections 1–4 cover PHP, section 5 covers .NET, and section 6 lists open PHP items.

**Goal (Week 1 plan, Phase 8):** run the pipeline on 2–3 *related* open-source PHP repos
and record node and edge counts, parse-error rate, unresolved %, timing, and answer quality
against hand-checked ground truth.

**Target:** osCommerce 2.3.4 (2014, GPL-2.0), a classic PHP 4/5-era shop that uses
`mysql_*`, `each()` and `$HTTP_GET_VARS`. It is three apps that are deployed separately but
**share one MySQL database**: the storefront, the admin panel and the web installer. That
is the same cross-repo shape as our client systems.

**Reproduce:**
```bash
uv run lma fetch real-targets/oscommerce     # shallow clone pinned to 329d51a0c82f -> workspaces/ (gitignored)
uv run lma ingest real-targets/oscommerce    # graph -> Neo4j, ~4 s parse+link
uv run lma ask -p oscommerce "What touches the orders table, across all repos?"
```
- Manifest: `real-targets/oscommerce/manifest.yaml`.
- Ground truth: `real-targets/oscommerce/EXPECTED.md`.
- Traces: `docs/evidence/oscommerce/`.

No osCommerce code is committed to this repo; it is fetched read-only into `workspaces/`.

## 1. Ingest results

| Metric | storefront | admin | install | Total |
|---|---|---|---|---|
| PHP files | 470 | 218 | 14 | **702** (86,755 lines) |
| Parse errors (files) | 0 | 0 | 0 | **0%** (1 file needed the PHP 5 shim, see 3.5) |
| Calls resolved / unresolved | 7,428 / 5 | 4,025 / 4 | 99 / 0 | **99.9%** of in-repo calls resolved (the rest are PHP built-ins) |
| Includes resolved / unresolved | 370 / 121 | 225 / 49 | 9 / 3 | **78%** resolved; the rest depend on `$language`, a runtime value |
| SQL statements with table constants | 1,453 | 479 | 11 | 1,943 resolved after parsing |

| Graph | Count |
|---|---|
| Nodes / edges | 7,265 / 12,395 |
| Functions and methods | 3,289 |
| Entry points (web pages) | 109 |
| READS / WRITES edges (function → table) | 750 / 595 |
| Tables | 54: 50 from `oscommerce.sql`, plus 4 created at runtime by payment modules |
| Tables shared across apps | **41** |
| HTTP links between apps | 0, which is correct: they share the database, not HTTP |
| External hosts | 1 (`www.oscommerce.com`, the admin partner-news widget) |
| UNRESOLVED edges | 206: 166 includes, 31 runtime-built URLs, 8 dynamic calls, 1 external host |

**Timing:** fetch about 6 s (shallow clone), then parse and link **4.1 s**. With the
Neo4j load the whole ingest takes about 7–11 s.

**Migration signals found for free:**
- `each()` is used in 51 files (removed in PHP 8).
- The legacy `mysql_*` driver is used in the installer.
- One file uses `$s{$i}` string offsets (removed in PHP 8).

## 2. Agent results (same workflow, same 5 MCP tools, Claude Agent SDK worker)

| Q | Question | Matches EXPECTED.md | Wall | Tools / turns | Tokens | Citations | Attempts |
|---|---|---|---|---|---|---|---|
| 1 | What touches the `orders` table, across all repos? | **Yes**: every writer in both apps, readers, install untouched, "which payment modules run is configuration" | 20.8 s | 1 / 2 | 67k | 45/45 | 1 |
| 2 | Trace `checkout_process.php`: what does it write? | **Yes**: all 7 tables in order, reads, unresolved payment hooks | 26.1 s | 6 / 7 | 166k | 35/35 | 1 |
| 3 | Which payment module does checkout call in `before_process()`? | **Yes**: "can't be determined statically", cites the `$GLOBALS[$this->selected_module]` dispatch, candidates labelled *possible, not proven* | 27.4 s | 4 / 6 | 79k | 16/16 | **2**: one uncited line was rejected and the retry passed |

## 3. What the real code broke, and the fixes (all committed, with tests)

| # | Found on osCommerce | Symptom | Fix |
|---|---|---|---|
| 3.1 | Table names live in constants (`"from " . TABLE_PRODUCTS`), defined in another file | Only **16 READS / 6 WRITES** across ~2,000 queries | SQL that uses constants is resolved after the repo's constants are known: **750 / 595** |
| 3.2 | Writes go through a homegrown helper: `tep_db_perform(TABLE_ORDERS, $data)` | Order creation invisible | Manifest `table_helpers: {tep_db_perform: W}`. It is explicit per project and never guessed; this is the "homegrown frameworks" edge case (brief, section 25 #17). |
| 3.3 | Constants built from constants (`DIR_WS_CLASSES = DIR_WS_INCLUDES . 'classes/'`); runtime base dirs (`DIR_FS_CATALOG`) | 329 unresolved includes | Transitive constant resolution; runtime base dirs match by path suffix at low confidence: **173** unresolved, all depend on `$language` |
| 3.4 | UI text: `'Delete products from this manufacturer?'` | A table called `this` | Prose that starts with a capitalised word is not SQL |
| 3.5 | PHP 5 `$s{$i}` string offsets (removed in PHP 8) | The whole file rejected by the parser (13 errors) | Same-length rewrite to `$s[$i]`, kept only if it removes errors; the file is flagged `removed_syntax` |
| 3.6 | An admin widget fetches `http://www.oscommerce.com/index.php?...` | A **false** HTTP link to *our* `/index.php` in two apps | A public host is an external service: reported as UNRESOLVED "external host", not linked. Repos can declare `hosts:` |
| 3.7 | 109 entry points, 200+ unresolved includes | A briefing listing everything cost **192k tokens / $0.88** for one question | Briefings list the lines relevant to the question first and cap each section: **67k / $0.35**, same answer and time |
| 3.8 | One git repo holds three apps | No way to ingest it | Git connector: `lma fetch`, pinned commit, `subdir`, `exclude`, one shared clone; schema files can live in a repo and get citations |

## 4. Lessons
- **Synthetic fixtures prove the design; real code proves the parser.** All eight issues
  were invisible on our own demo repos, and four of them (3.1, 3.2, 3.4, 3.6) would have
  produced silently wrong answers rather than errors. Every one now has a unit test, and the demo answers are
  unchanged.
- **Scale shows up in tokens first, not in milliseconds.** The graph and tools stayed fast
  (tool calls 30–105 ms, parse 4 s), but context size grew about 20× until briefings were
  focused. The same principle as the brief ("one slice plus its graph neighbourhood")
  applies inside our own workflow.
- **"Unknown" held up on real code.** The payment-module dispatch really can't be resolved
  statically, and the agent said so, citing the exact dispatch line.

## 5. .NET: eShopModernizing (Microsoft's legacy .NET Framework samples)

**Target:** github.com/dotnet-architecture/eShopModernizing @ `63bc9ec4414d`. It has three
legacy apps over one catalog: an **MVC 5** app, a **Web Forms** app, and an **N-tier WCF service
with a WinForms client**, all using EF6. These cover four of the brief's .NET source shapes in
one repo. (The MVC folder also holds `eShopPorted`, Microsoft's EF Core port, which gets parsed too.)

**Adapter:** a Roslyn sidecar (`infra/sidecars/roslyn`, .NET 10, Microsoft.CodeAnalysis 4.14).
It runs in Docker with the repo mounted **read-only** and **no network**
(`--pull never --network none`). It works syntax plus semantic model, without building the project,
so it does not need NuGet restore or a Windows SDK: "reading never depends on running".
The sidecar emits JSON, and `lma/adapters/dotnet` turns that JSON into the same IR the PHP adapter produces.

**Reproduce:**
```bash
make roslyn                                   # build the sidecar image once (~1 min)
uv run lma fetch real-targets/eshop-legacy
uv run lma ingest real-targets/eshop-legacy   # ~3.4 s parse+link
uv run lma ask -p eshop-legacy "What reads and writes the Catalog table, across all three apps?"
```

| Metric | eshop-mvc | eshop-webforms | eshop-ntier | Total |
|---|---|---|---|---|
| C# files | 47 | 36 | 30 | **113**, 0 parse errors |
| Types / methods | 49 / 156 | 37 / 82 | 38 / 169 | 124 / 407 |
| Routes | 25 (attribute + conventional) | 10 (`.aspx` pages) | 10 (WCF `[OperationContract]`) | **45 routes → 32 endpoints** |
| Calls resolved (semantic) | 106 | 56 | 54 | 216 |
| Graph | | | | 668 nodes / 933 edges, 8 tables, **3 shared** |

**Timing:** parse and link take **3.4 s** for all three repos, one container each. With the Neo4j load the ingest takes 3.7 s.

**What it extracts (each item has a unit test on `tests/fixtures/dotnet/legacy-orders`):**
- Calls are resolved by Roslyn's semantic model, so `_repo.Find(id)` goes to the field's
  declared type and not to a name guess.
- Routes:
  - Web API/MVC attribute routes: `RoutePrefix`, `Route`, `HttpX`, `~/`, `[controller]`, with `{id:int}` normalised to `{id}`.
  - Conventional MVC routes, at low confidence.
  - Web Forms `.aspx`: `Page_Load` plus the `(sender, e)` handlers.
  - `.ashx` handlers, ASMX `[WebMethod]`s and WCF `.svc` `[OperationContract]` operations.
- SQL: C# `const` strings and interpolations are **folded at compile time**. `SqlCommand` and
  `CommandType.StoredProcedure` give `StoredProc` nodes, and a table name built at runtime is flagged.
- **Entity Framework:**
  - `DbSet` usage (`.Add`, `.Remove`, `Entry(x).State`, LINQ reads) becomes READS/WRITES.
  - Table names come from `ToTable(...)`, then `[Table]`, then EF6's pluralising convention. A convention-derived name is low confidence.
- HTTP client calls (`HttpClient` and its JSON extensions, `WebClient`, `WebRequest.Create`) go into the same linker as PHP.
  The fixture proves a **C# → PHP** cross-stack link to `billing-api`.

**Agent result:** "What reads and writes the Catalog table, across all three apps?" **matches
`real-targets/eshop-legacy/EXPECTED.md`**:
- MVC and Web Forms use `catalog` (ToTable, static confidence).
- N-tier uses `catalogitems` (EF convention, low confidence).
- It is **unknown** whether those are the same physical table.

The run took 54.0 s, 8 tool calls (10–157 ms each), 100k tokens and **35/35 valid citations**, in 2 attempts: the first draft had one uncited line and was rejected. Trace: `docs/evidence/eshop-legacy/q1-catalog-table.jsonl`.

**What the real code broke (fixed, with tests):**

| # | Found on eShopModernizing | Symptom | Fix |
|---|---|---|---|
| 5.1 | SQL in a `const string` passed by name (`new SqlCommand(SelectSql)`) | Query invisible | Constant folding also follows identifiers and member access |
| 5.2 | WinForms `CatalogController` (not MVC) | Fake `/Catalog/...` routes | A controller needs the `Controller` suffix **and** a controller base type (or `[ApiController]`) |
| 5.3 | WCF service class with `Dispose()` | `Dispose` exposed as an endpoint | `.svc` routes are limited to `[OperationContract]` methods on the service's interfaces |
| 5.4 | Updates through `db.Entry(item).State = Modified` with `var item` | Writes missed | The entity type is resolved through `var` declarations |
| 5.5 | Three apps, three table-naming styles (ToTable / `[Table]` / convention) | Tables would look unshared, or wrongly shared | Mapping precedence ToTable > `[Table]` > convention; the convention is low confidence and the agent says so |

**Not covered yet on .NET:**
- The WinForms → WCF link goes through a generated `Connected Services` client (`CatalogServiceClient`).
  It needs a "WCF service reference → `.svc` endpoint" rule in the linker.
- EDMX (database-first) models and `.config` connection strings are not read yet. They would
  settle the "same physical table?" question the agent correctly left as unknown.
- Razor views (`.cshtml`) and `.aspx` markup are not parsed, so there are no Screen nodes yet.

## 6. Not done yet (PHP)
- A second, independent open-source family, e.g. a PHP app plus a separate API repo, to
  test HTTP linking on real code. osCommerce's apps talk only through the database.
- Language-variant includes (`DIR_WS_LANGUAGES . $language . '/...'`) could be expanded to
  "one of N language files" rather than left unresolved.
- Tool results on real repos are large (`find_db_usage('orders')` is 32k characters).
  A compact result format is the next token saving.
