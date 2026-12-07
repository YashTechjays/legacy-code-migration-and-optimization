# Proposed D28: Rector as upgrade reviewer, runtime tracing in Mode B recordings

## D28 · 2026-12-08 · Rector (dry run) and Xdebug traces
- **Rector is a reviewer, never an editor** (`lma rector`, image `lma-rector:2` = Rector 2.9.3 on
  PHP 8.3.37, `--network none`, read-only mount, `process --dry-run --output-format=json`). Level
  sets up to `--to` (default 8.3); the proposed diff goes to runs/, never to the checkout.
- Each proposed change is classified by a fixed table (`lma/adapters/php/rector_rules.yaml`):
  removed / meaning-changed / deprecated / modernize / risky-modernize; any other rule is
  `unclassified`, never guessed. Unparsable files are excluded and listed.
- Feeds: `removed` findings bound the legacy PHP runtime from above, as evidence (`lma env` reads
  the saved report; Mode B runs Rector before resolving). Removed / meaning-changed / deprecated
  findings in an endpoint's files go into the Mode B spec notes (`--no-rector` turns it off).
- Rector has no rule for `mysql_*`: the resolver's own pattern still carries that bound.
- **Runtime tracing is opt-in** (`lma trace-calls`, `lma modeb --trace`): the PHP recipes carry
  Xdebug (2.5.5 for 5.6, 3.5.3 for 8.3) installed but not loaded; a traced run loads it, the router
  starts one computerized trace per case, argument values are not kept.
- Only observed facts are written: a seen CALLS edge becomes `runtime-confirmed` (run id, trace
  file, line, cases); a seen dynamic call site gets CALLS edges to its observed targets (the
  UNRESOLVED edge stays and lists them). Unseen edges are reported "not observed in N cases",
  never removed. A call the graph cannot explain is a reported missing edge, never added.
- Found by the first osCommerce trace (`/contact_us.php`): 74 call sites with no graph edge and no
  UNRESOLVED edge: 28 `new X` on PHP 4 style constructors, 46 method calls whose name several
  classes define (`lma/graph/resolve.py` drops them). Open: link PHP 4 constructors; keep
  ambiguous method calls as UNRESOLVED edges with their candidates.

## CLAUDE.md lines that should change
- "Current state" Built list: add "Rector dry-run reviewer (`lma rector`, lma-rector:2) feeding the
  resolver bound and Mode B spec notes; opt-in Xdebug traces in Mode B recording (`lma
  trace-calls`, `lma modeb --trace`) -> runtime-confirmed CALLS edges and settled dynamic calls."
- Architecture layer 2: "Runtime tracing (Xdebug / OpenTelemetry) later" -> "Runtime tracing:
  Xdebug function traces during Mode B recording (PHP, opt-in); OpenTelemetry later."
- Layer 4 "compare with runtime calls where available": add "(PHP: `lma trace-calls`)".
- D25 "Rector later, only with a PHP -> PHP 8 path" -> "Rector as a dry-run reviewer (D28); applying
  its changes still needs a PHP -> PHP 8 path."
- Commands: `make rector`; `lma rector <target> --repo R [--to 8.3] [--skip RULE]`;
  `lma trace-calls <target> --repo R [--endpoint E] [--legacy-image I] [--database D]`;
  `lma modeb ... [--trace] [--no-rector] [--legacy-image I] [--run-tag T]`.
- Open decisions: PHP 4 constructors and ambiguous method calls in the graph (above); rebuild
  the shared lma-php:5.6 / 8.3 tags from the new recipes (Xdebug added, not loaded).
