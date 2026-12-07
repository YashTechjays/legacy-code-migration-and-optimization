# Evidence: Rector dry-run reviewer and runtime tracing in Mode B recordings

Measured in this repo on 2026-12-07/08 (agent tag `phx`). No model was called: live spend $0.00.
Synthetic data for the demo; osCommerce's own installer sample rows (open source, not client data)
for osCommerce. Paths are relative.

## A. Rector (dry run only)

Image `lma-rector:2` (`make rector`, infra/sidecars/rector): Rector 2.9.3 (composer 2.11.3 build
stage) on php:8.3.37-cli. Run with `--network none`, `--read-only`, the repo mounted read-only,
`process --dry-run --output-format=json`. Config written per run (`lma/adapters/php/rector.py`):
`withPhpSets(phpXY: true)` = level sets up to `--to` (default 8.3), `--skip RULE` (class names),
vendor / node_modules skipped. Rule table: `lma/adapters/php/rector_rules.yaml` (53 rules with a
kind, 65 style-only rules); anything else is `unclassified`.

```
make rector
uv run lma rector real-targets/oscommerce --repo storefront [--to 8.3] [--skip Rector\\...\\XRector]
# -> runs/rector-<project>-<repo>.json (findings per file and rule) and .diff (never applied)
```

| repo | PHP files | changed | findings | removed | meaning-changed | deprecated | risky | modernize | unclassified | unparsable | runtime below | seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|
| oscommerce/storefront | 702 | 397 | 9253 | 226 | 3249 | 28 | 10 | 5740 | 0 | 0 | 7.0 | 37.3 |
| oscommerce/admin | 218 | 127 | 3312 | 81 | 1315 | 0 | 3 | 1913 | 0 | 0 | 8.0 | 23.1 |
| oscommerce/install | 14 | 10 | 143 | 1 | 97 | 0 | 0 | 45 | 0 | 0 | 8.0 | 6.8 |
| demo/shop-web | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | - | 3.9 |
| demo/billing-api | 2 | 2 | 4 | 0 | 0 | 0 | 0 | 4 | 0 | 0 | - | 4.8 |
| demo/reports | 3 | 2 | 2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | - | 6.0 |

Storefront took 62.3 s on the first run, 39.6 s and 37.3 s later (Rector cache is in a tmpfs,
so not kept between runs). Per-repo summaries: `rector-<project>-<repo>.json` here (by rule, the
removed / deprecated / risky findings, excluded files, runtime bound).

- osCommerce storefront, biggest non-style rules: ReplaceHttpServerVarsByServerRector 2809
  (meaning-changed 5.4: `$HTTP_*_VARS` are no longer filled by PHP; osCommerce fills them itself),
  WrapVariableVariableNameInCurlyBraces 244, Php4Constructor 190, WhileEachToForeach 153,
  RemoveExtraParameters 55, CurlyToSquareBracketArrayString 12 (`$s{0}`), StringifyStrNeedles 6.
- Rector parsed all 702 storefront files; PHPStan could not parse 1 (`$s{0}`, D26).
- First run had 2930 `unclassified` findings (6 rules); they were looked up and added to the table
  (ReplaceHttpServerVars as meaning-changed 5.4, OptionalParametersAfterRequired as deprecated
  8.0, ConsistentImplode as removed 8.0, 6 style rules). Now 0 unclassified on all six repos.
- **Limit:** Rector has no rule for `mysql_*` (demo shop-web: 0 findings although it uses
  `mysql_query`). The resolver's own code pattern still gives that bound.

**Negative control** ([rector-negative-control.md](rector-negative-control.md), also
`tests/integration/test_rector_sidecar.py`):
- PHP 5 file `tests/fixtures/php/rector/legacy/cart.php`: reported, 9 findings: ereg (removed
  7.0, line 25), each() (removed 8.0, line 16), create_function (removed 8.0, line 28), PHP 4
  constructor (meaning-changed 8.0), 5 style. Runtime bound: below 7.0. File unchanged on disk.
- Clean PHP 8.2 file `tests/fixtures/php/rector/modern/price.php`: 0 findings. (A first version
  used `private readonly` properties; Rector's 8.2 set proposed `readonly class`, so the fixture
  was made fully 8.2-clean.)
- Unparsable `bad.php` next to the PHP 5 file: `bad.php` excluded and listed as parse-error
  (line 3), `cart.php` still reviewed (Rector reports parse errors and goes on; LMA re-runs
  without the file, at most 3 passes).

**Feeds (deterministic):**
- Environment resolver: `removed` findings at the lowest version are an upper bound with
  evidence. `lma env` reads `runs/rector-<project>-<repo>.json`; Mode B runs Rector before it
  resolves the runtime. osCommerce: storefront < 7.0 (ereg, `paypoint_secpay.php:152`), admin and
  install < 8.0 (each()). The choice did not change (5.6 already, from the `mysql_*` pattern):
  Rector adds evidence and would expose a conflict with a lower bound (unit test: `??` + ereg ->
  min 7.0, max 7.0, flagged).
- Mode B spec notes (`EndpointSpec.upgrade_findings`, `--no-rector` turns it off): removed /
  meaning-changed / deprecated findings in the endpoint's files, grouped by rule. osCommerce
  `/contact_us.php`: "WhileEachToForeachRector (removed, PHP 8.0: each() was removed in 8.0) at
  includes/application_top.php:108; ReplaceHttpServerVarsByServerRector (meaning-changed, PHP 5.4
  ...) at contact_us.php:17, ...". The legacy recording still decides the behaviour.

## B. Runtime tracing during Mode B recording

The recipes `lma/envresolver/recipes/php56.Dockerfile` / `php83.Dockerfile` now carry Xdebug
(2.5.5 from source, pinned by sha256; 3.5.3 from PECL) at `/opt/lma/xdebug.so`, **not loaded**.
Tested as `lma-php:5.6-phx` / `lma-php:8.3-phx`; the shared `lma-php:5.6` / `8.3` tags were not
rebuilt. A traced run (opt-in) loads Xdebug with trace mode, computerized format; the recorder's
router starts one trace per case (`X-LMA-Case` header from the driver, removed from `$_SERVER`).
Xdebug 2 keeps no arguments; Xdebug 3 cuts string arguments to nothing (checked: the PDO
password argument shows as `''...`).

```
uv run lma trace-calls <target> --repo R [--endpoint E] [--legacy-image I] [--database D] [--run-tag T]
uv run lma modeb <target> --repo R --trace [--legacy-image I] [--run-tag T]
```

`lma trace-calls` records each endpoint untraced, then traced, compares the two recordings, parses
the traces (`lma/adapters/php/xdebug.py`), maps calls to graph Functions (`lma/graph/runtime.py`:
caller = innermost function containing the call site, else the file's `#main`; callee by name,
narrowed by the file its code ran in) and writes through `GraphStore` (`set_edge_props`, new
`merge_edges`). Projects `phx-demo` and `phx-oscommerce` (manifests in `targets/`).

| run | image | cases | static edges in scope | runtime-confirmed | dynamic sites | settled (targets) | not observed | missing | untraced = traced |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| demo shop-web `/checkout.php` | 5.6-phx (Xdebug 2) | 11 | 4 | 4 (100%) | 1 | 1 (2) | 0 | 0 | 11/11 |
| demo billing-api `/api/invoice` | 8.3-phx (Xdebug 3) | 9 | 2 | 2 (100%) | 0 | 0 | 0 | 0 | 9/9 |
| osCommerce storefront `/contact_us.php` | 5.6-phx | 2 | 530 | 202 (38.1%) | 0 | 0 | 328 | 74 | see below |
| negative control (demo copy) | 5.6-phx | 11 | 4 | 4 | 1 | 1 (2) | 0 | 1 | 11/11 |

Reports: `trace-phx-*.md` / `.json` here.

- **Demo dispatch settled:** `$handler($order_id)` at `lib/notify.php:5` ->
  `notify_by_email` (cases post-0..6, post-missing; `case-post-0.xt:66`) and `notify_by_sms`
  (case session-1; `case-session-1.xt:66`). In Neo4j (`phx-demo`): two new CALLS edges,
  confidence `runtime-confirmed`, `settles: Function:shop-web:?$handler`, `rt_run`, `rt_trace`,
  `rt_trace_line`, `rt_cases`, evidence `lib/notify.php:5`; the UNRESOLVED edge stays and lists
  `rt_targets`; the 4 static edges are `runtime-confirmed` with `rt_prior_confidence: static`.
  The case with no session reaches `notify_by_` (no such function): no target, nothing added.
  The `demo` project was not touched (0 edges with `rt_run`).
- `lma modeb --trace --worker none` on the same endpoint (16 cases incl. the PHPStan juggling
  cases): same result, graph writes {confirmed 4, settled 2, unresolved marked 1}.
- **osCommerce `/contact_us.php`:** base data = the installer's 956 INSERT statements (as F1
  records pages; the Mode B synthetic seed fails on osCommerce: "Data too long for column
  'success'"), database name `osCommerce` given with `--database`. 9,339 trace frames over 2
  cases. 202 of 530 static edges in the files that ran were seen (29 of them had been
  `dynamic/low` method-name candidates); 328 are reported "not observed in 2 case(s)" and kept.
  No dynamic (UNRESOLVED) call site lies in those files (storefront has 5, all in the Braintree
  library).
- **Missing edges found (osCommerce):** 74 call sites the graph has no edge for: 28 `new X` on a
  PHP 4 style constructor (method named like its class, e.g. `shoppingCart::shoppingCart` at
  `application_top.php:252`), 46 method calls whose name more than one class defines (e.g.
  `$breadcrumb->add` at `application_top.php:459`, `$mb->isEnabled()` / `execute()` on
  `new $class()` in `osc_template.php:98-101`). `lma/graph/resolve.py` drops such calls without
  an UNRESOLVED edge. Reported only; nothing written.
- **Untraced vs traced:** demo 11/11 and 9/9 identical. osCommerce 0/2, but two untraced visits
  also differ 0/2 (banner history timestamp and random content), so that check is inconclusive
  there; the report shows the baseline next to it.
- **Negative control** (`negctl-notify.php`, `negctl-manifest.yaml`): `notify_by_sms` calls
  `notify_audit()`, declared inside `eval()`, which the graph cannot have. Report: "MISSING edge
  Function:shop-web:notify_by_sms -> notify_audit at lib/notify.php:17 (callee not in the graph;
  cases session-1)"; not written (run with `--no-write-graph`, and `write_runtime` never writes
  missing edges: unit test). The first run also listed `eval` itself; eval is now treated as a
  language construct like include.

## Tests

- `make verify`: ruff, ruff format, mypy --strict clean; 435 unit tests passed.
- New unit tests: `tests/unit/test_rector.py` (7), `tests/unit/test_runtime_trace.py` (10; parser
  on real Xdebug 2.5.5 and 3.5.3 fixture traces, mapping, not-observed, negative control, graph
  write with a fake store, demo dispatch).
- Integration (`-m ""`): `tests/integration/test_rector_sidecar.py` 3 passed;
  `tests/integration/test_traced_recording.py` 2 passed with `LMA_TRACE_IMAGE=lma-php:5.6-phx`
  (real traced recording of the demo checkout; Neo4j write + read-back under project
  `phx-it-runtime`, deleted afterwards). Without an Xdebug image the recording test skips.

## Limits

- Rector's rule table is LMA's own reading of each rule; a new Rector version may add rules
  (they show as `unclassified`). Per-change lines come from Rector's `changes`; changes derived
  from another one have no line (reported as 0).
- Rector does not flag `mysql_*`.
- Tracing is PHP only; the recorder sees only the code the cases reach (2 cases on osCommerce).
- The case header is visible to `getallheaders()` in the legacy app.
- osCommerce traced recording needs the installer sample data and `--database`; Mode B's own
  synthetic seed does not fit its schema (not changed here).
- The shared `lma-php:5.6` / `lma-php:8.3` images must be rebuilt from the new recipes before
  `--trace` works without `--legacy-image` (`lma env` only builds missing images).
