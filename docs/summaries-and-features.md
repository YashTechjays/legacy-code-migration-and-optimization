# Hierarchical summaries and the feature mapper

Two parts of the knowledge layer that CLAUDE.md listed as not built: `lma/summarise`
(bottom-up summaries function -> file -> module -> repo, cached) and the Feature mapper
(business features + plain-language rules). Both follow "deterministic first": the graph
supplies every fact, the model only interprets, and a claim survives only with a citation
to lines the model was shown.

## Commands

```
uv run lma summarise <target> [--repo R] [--path PREFIX] [--max-level function|file|module|repo]
                              [--worker claude|gateway|none] [--model M] [--effort low]
                              [--max-calls 200] [--max-cost 2.0] [--concurrency 4]
uv run lma features -p <project> [--worker claude|gateway|none] [--max-features N]
                                 [--max-calls 100] [--max-cost 2.0] [--no-write]
                                 [--expect tests/fixtures/features/demo_expected.yaml]
uv run lma tool -p demo get_summary '{"node_id": "place_order"}'
uv run lma tool -p demo list_features '{"query": "orders", "include_members": true}'
```

`--worker none` makes no model call: summaries report what is cached; features get a
deterministic name and no rules. Reports go to `runs/summaries-*.json` and
`runs/features-*.json`.

## How summaries work (lma/summarise/units.py, engine.py)

- **Units.** Function level: Function nodes with a location (named functions and the
  file-level `#main` code) plus stored procedures and views. File level: File nodes that
  hold such units. Module level: the .NET project (Module node) that CONTAINS the file,
  else the file's top directory (synthetic id `Dir:<repo>:<dir>`, no node is added to the
  graph). Repo level: Repo nodes.
- **Facts from the graph, with evidence:** calls, callers, tables read / written, HTTP
  calls, entry points handled, UNRESOLVED edges (shown as "target not known statically"),
  config / session keys, includes, report membership.
- **Input.** Function-level units see their source (at most 150 lines) plus their facts.
  Parents see only their children's summaries and their own facts, never raw code; a
  parent whose children are missing (cap, stale, failure) is skipped.
- **Stale source.** If the file on disk no longer matches the File node's content_hash,
  the unit is skipped as `stale`: its citations would point at the wrong lines.
- **Cache** (`lma_summary_cache` + `lma_summaries` in Postgres). Key = sha256(project |
  prompt version | model | digest of the input). The input digest covers the node's
  content_hash, its location, its facts and its children's summaries. Unchanged code and
  graph give the same key, so no model call. The project is part of the key, so nothing
  crosses projects. A parent is re-summarised only when a child's summary text changes.
- **Caps.** Model calls and USD per run, checked before each call. Calls already in flight
  can overshoot the USD cap by at most (concurrency - 1) calls. A login failure stops the
  run.
- **Harness.** Secrets are redacted (`lma.gateway.redact`) before the call, and again
  inside the backend. Source goes through `lma.gateway.injection.annotate`, so lines that
  read like instructions to an AI get a notice. The run lists the units affected.
- **Citations** (`citations.py`). The model answers in JSON: summary, claims with one cite
  each, unknowns. A claim is kept only if its cited range lies *inside* a span the model
  was shown: the unit's source, a fact's evidence, or a child's cite. Containment is
  stricter than the answerer's overlap check. Dropped claims are counted and kept in the
  record with the reason. A bad cite inside the summary text is removed from it.
- **Embeddings:** not built. There is no embedding model here (no key, no local model),
  so nothing is embedded.

## How the feature mapper works (features.py, naming.py, feature_store.py)

Deterministic clustering (no model):
1. **Entry points:** every Endpoint (page, route, cron job) with the functions that
   EXPOSE it, and every Report with the code it DEPENDS_ON.
2. **Grouping:** entries with the same handler code form one group (a page and its
   rewrite route; a report and its page or cron job).
3. **Closure:** CALLS / DEPENDS_ON, plus file-level code of included files when it does
   something. It collects tables, HTTP calls out (the walk stops there: the callee is
   another feature), UNRESOLVED edges (surfaced, never followed) and config keys.
4. **Shared code:** a function reached by at least max(3, 25% of groups) goes to a
   per-repo "shared code" feature instead.
5. **Merge (same repo):** handlers in the same class, or signatures (handlers + functions
   reached by at most 3 groups + tables those write) that share at least 2 items with
   Jaccard >= 0.5. The first version also counted tables written through shared code
   (e.g. `whos_online`); that chained 40+ osCommerce pages into one feature, so it was
   dropped.
6. **Links:** feature -> feature over HTTP; features that share tables.

**Naming (model).** The model sees entry points, the feature's own tables, HTTP links,
unresolved calls, and each member's current summary (or a capped source slice when there
is none). It returns a name, a description, rules with cites, and unknowns. Rules are
checked like summary claims; the rest are dropped and listed in the run report, never
written to the graph. Feature naming uses the same cache.

**Graph.** Feature nodes with ids from the primary entry point, so they are stable across
runs. Each run replaces the project's features. BELONGS_TO edges carry a role
(entry / handler / member) and the member's location as evidence. Re-ingesting a project
removes its features; run `lma features` again.

**MCP tools.** `get_summary(node_id)` and `list_features(repo?, query?, include_members?,
limit?)` are read-only and schema-validated (pydantic constraints in the MCP schema, plus
the same checks in-process). Both return evidence. `get_summary` flags a summary as stale
when the node's content_hash changed. Neither is in DEMO_TOOLS, so the workflow workers
cannot call them yet.

## Live runs (7 Dec 2026, claude-opus-5-5 via the local Claude Code login, effort low)

| run | units / features | model calls | cost (USD, measured) | claims or rules kept / dropped | re-run |
|---|---|---|---|---|---|
| `lma summarise demo-targets` | 44 (21 function, 12 file, 8 module, 3 repo) | 44 | 1.4063 | 228 / 0 | 44/44 cache hits, 0 calls, 0.7 s |
| `lma features -p demo --expect ...` | 7 entry points -> 4 groups -> 4 features | 4 | 0.1889 | 32 / 0 | 4/4 hits |
| `lma summarise real-targets/oscommerce --repo storefront --path includes/functions/password_funcs.php` | 9 (6 function, 1 file, 1 module, 1 repo, partial) | 9 | 0.3315 | 48 / 0 | 9/9 hits |
| `lma features -p oscommerce --max-features 3` | 109 entry points -> 109 groups -> 100 features (98 + 2 shared) | 3 | 0.2426 | 23 / 0 | not re-run |

Plus one smoke call (0.0106). Total spend: 2.18 USD. The first demo run took 93.1 s at
concurrency 4. Redactions: 2 on demo and 2 on the osCommerce slice; the demo's fake
secrets (`DB_PASS`, `$checkout_api_key`) appear in no prompt or report (checked with
grep and by a unit test). The graph now holds 4 Feature nodes / 21 BELONGS_TO edges on
`demo` and 100 / 1,506 on `oscommerce`.

**Accuracy against demo-targets/EXPECTED.md:** 34/34 checks pass
(`tests/fixtures/features/demo_expected.yaml`, written from Q1-Q4). What the checks cover:
- **Clusters:** 4 distinct features; the rewrite route and the reports join their
  entries; members; exact own tables read / written; checkout -> invoice over HTTP;
  `$handler` surfaced as unresolved; `notify_by_email` / `notify_by_sms` in no feature.
- **Rules:** a rule citing each key line (orders INSERT `checkout.php:12`, invoices INSERT
  `invoice.php:9`, the daily window `daily_revenue.php:6`, the procedure call
  `monthly_revenue.php:6`).
- **No guessing:** no rule picks a notification channel. The checkout feature lists the
  dynamic call as unknown, as EXPECTED Q3 requires.

I read all 32 demo rules against the cited lines and found none that contradicts the code.
The model also listed the join multiplicity in `v_monthly_revenue` as an unknown, the
quirk D24 found by measurement. On osCommerce there is no ground truth for features. Only
the 3 named features were read by hand; they look plausible, but this is not measured
accuracy.

Evidence: `docs/evidence/summaries/` (the four first-run reports and `reruns.json`).

## Limits and what is not done

- Embeddings are not built (see above).
- Function summaries do not include their callees' summaries, only callee names. This
  keeps the function level parallel and the cache stable.
- A changed child summary invalidates every ancestor up to the repo. The unit test with an
  edited file shows 5 of 44 units re-summarised; this was not measured live.
- Module and repo summaries from a filtered run are marked `partial` and show up as such
  in `get_summary`.
- Cost per call (about 0.03 USD with Opus) dominates; the whole of osCommerce (3,289
  function-level units) was not summarised. A cheaper model per level is an open choice.
- osCommerce clustering:
  - 2,092 named functions are reached from no entry point, mostly class methods behind
    unresolved `$obj->method()` calls. They are reported, not attached.
  - Some merges are questionable (e.g. `admin/mail.php` + `admin/orders.php` + the
    Moneybookers activation page).
- The first demo feature run (4 calls) took more than 3 minutes of wall time; the cause
  was not investigated.
- `get_summary` / `list_features` are not in DEMO_TOOLS or the golden set, so no eval
  measures whether they help answers.
