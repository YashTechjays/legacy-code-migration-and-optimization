# Real-repo run: osCommerce 2.3.4 (open-source legacy PHP)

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

## 5. Not done yet
- A second, independent open-source family, e.g. a PHP app plus a separate API repo, to
  test HTTP linking on real code. osCommerce's apps talk only through the database.
- Language-variant includes (`DIR_WS_LANGUAGES . $language . '/...'`) could be expanded to
  "one of N language files" rather than left unresolved.
- Tool results on real repos are large (`find_db_usage('orders')` is 32k characters).
  A compact result format is the next token saving.
