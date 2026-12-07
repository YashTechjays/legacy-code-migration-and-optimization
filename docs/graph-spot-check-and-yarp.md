# Graph spot-check by a model, and YARP routes per endpoint

Two gaps from CLAUDE.md, built on 7 Dec 2026: graph verification step 3 ("spot-check a
sample with a second model ... report the share confirmed") and per-endpoint YARP routes
for Mode A .NET web units (delivery, strangler-fig). Every number below was measured in
this repo; the evidence is in `docs/evidence/graph-spot-check/`.

## 1. `lma spot-check`: a model checks a sample of CALLS edges

```
uv run lma spot-check <target> [--n 100] [--seed 7] [--min-per-stratum 8] [--repo R]
    [--model M] [--effort E] [--concurrency 4] [--max-cost 4.0] [--no-write]
```

Code: `lma/graph/verify/spotcheck.py` (framework-free core), `run_spot_check` in
`lma/graph/verify/run.py`, the Claude one-shot completer in
`lma/agents/workers/claude_oneshot.py`, CLI in `lma/cli_checks.py`.

- **Sample.** CALLS edges are read from Neo4j and stratified by repo x edge confidence
  (static / dynamic/low) x compiler verdict from D17 (`confirmed` / `contradicted` /
  `unverifiable`; PHP edges are `not-checked`, there is no compiler for them). Each stratum
  gets at least `--min-per-stratum` edges (or all of it), the rest in proportion to size.
  Seeded, so a run can be repeated.
- **Prompt.** The caller's source around the cited call line (the whole function up to 80
  lines, else 30 lines either side; the call line marked `>>`) and the callee's definition
  (up to 60 lines), each with repo / path / line numbers. Redacted (`lma.gateway.redact`)
  before it leaves the machine; prompt-injection notices from
  `lma.gateway.injection.annotate`. The system prompt says the code is data.
- **Answer.** JSON: `confirm` / `refute` / `cannot_tell`, a reason, citations, and (v2)
  whether the call binds to the overload shown. A confirm / refute whose citations are not a
  line the model was shown becomes `cannot_tell` (uncited). Unreadable answers too.
- **Rules.** A model verdict never makes an edge confirmed: `verify` and `confidence` are
  not touched. Written onto the edge: `spot_check`, `spot_check_reason`,
  `spot_check_model`, `spot_check_run`, `spot_check_version`; a refuted edge also gets
  `needs_review = true` with the reason, for a person. A cost cap stops new calls.
- **Statistics.** Share confirmed over answered edges with a 95% Wilson interval, per
  stratum and for the sample as drawn; plus a population estimate weighted by stratum size
  (stratified estimator, normal interval, Agresti-Coull variance per stratum, finite
  population correction). Model vs compiler verdict cross-table.
- **Model choice (D25).** If the manifest names an approved `second_model` and its key is
  set, that model is used through `lma.gateway.oneshot`. Otherwise the project's worker
  model (Claude, local Claude Code login), which already processes this code, so no new
  data sharing; the report says it is not an independent vendor. No manifest has a
  `second_model` and there is no Gemini key, so both live runs below used
  `claude-opus-5-5`: a same-vendor check, not a cross-model one.

### Live runs

Effort `medium` (a 4-edge pilot at `high` and at `medium` gave the same verdicts; medium
cost less than half). Costs are the Agent SDK's own figures for the run (the run used the
Claude Code login).

| | orchard (C#) | oscommerce (PHP) |
|---|---|---|
| prompt | spotcheck-v1 | spotcheck-v2 |
| CALLS edges in the graph | 17,953 | 5,507 |
| sampled / answered / not run (cost cap) | 100 / 99 / 1 | 50 / 43 / 7 |
| confirm / refute / cannot_tell | 68 / 22 / 9 | 42 / 1 / 0 |
| uncited answers | 0 | 0 |
| share confirmed, sample (95% Wilson) | 68.7% (59.0-77.0%) | 97.7% (87.9-99.6%) |
| share confirmed, weighted to the graph (95%) | 76.0% (66.8-85.2%) | 99.3% (81.5-100.0%) |
| cost | $2.60 | $1.13 |

Total model spend for this work, pilots included: $0.11 + $0.05 + $2.60 + $1.13 = $3.88.

**Orchard, per compiler verdict.** Compiler-confirmed edges: 64 confirm, 16 refute, 4
cannot_tell (76.2%, 66.1-84.0%). Compiler-contradicted: 6 of 8 refuted by the model, 1
confirmed, 1 cannot_tell. Unverifiable: 3 confirm, 4 cannot_tell (1 not run).

**What the orchard refutations are.** A deterministic check against the Roslyn semantic
output (`docs/evidence/graph-spot-check/orchard-overload-analysis.md`): all 16 refutations
of compiler-confirmed edges have an overloaded callee, and none of the 55 compiler-confirmed
edges with a single-declaration callee was refuted (52 confirm, 3 cannot_tell). The graph
has one Function node per `Type::Method`: overloads share it and its line range is one of
them, and D17 compares method name and file, not overload. Prompt v1 asked whether the call
binds to the declaration shown, so these say "different overload", not "wrong method".
This is a real limit of the graph (overload granularity), worth a decision; it is not
evidence that 16-24% of call edges point at the wrong method. Prompt v2 (used for
oscommerce) states the granularity and asks the overload question separately. Orchard was
not re-run on v2 because of the cost cap.

**oscommerce.** One refuted edge, a `dynamic/low` method call resolved by name:
`Braintree_Xml_Parser::_iteratorToArray` -> `Braintree_ResourceCollection::rewind` at
`includes/modules/payment/braintree_cc/Braintree/Xml/Parser.php:56`; the model reads the
receiver as a built-in `SimpleXMLIterator`. Flagged `needs_review` in Neo4j. The 7 edges
not run are all in the `storefront | static` stratum (cost cap).

Evidence: `spotcheck-orchard-20261207T065432Z.{json,md}`,
`spotcheck-oscommerce-20261207T065823Z.{json,md}`. Neo4j now holds 99 orchard and 43
oscommerce `spot_check` verdicts, 23 with `needs_review`.

## 2. `lma yarp-routes`: one YARP route per endpoint

```
uv run lma yarp-routes <target> --repo R [--app UNIT ...] [--assume-migrated UNIT ...]
    [--move PATH ...] [--validate]
```

`lma deliver --mode A` now writes the same config (`strangler.yarp.json`) and
`yarp-routes.md` instead of a legacy-only fallback. Code: `lma/delivery/yarp.py`,
`lma/delivery/yarp_check.py`, `infra/yarp-check/` (`make yarp-check`), `yarp_routes` in
`lma/delivery/run.py`.

- **Facts from the graph.** The .NET adapter now keeps the raw routing facts of each
  action on its EXPOSES edge (additive; Endpoint node keys unchanged): controller, action
  (`[ActionName]` honoured), area (`[RouteArea]` or `Areas/<X>/`), MVC vs Web API, MVC 5 /
  Web API 2 vs ASP.NET Core attribute semantics, the unnormalised template (constraints,
  optional parameters, `~/`, `[controller]`), declared verbs (Web API: verb from the action
  name). The unit of a handler is its Module (.csproj) from Module -CONTAINS-> File, or
  the project folder when the project lists no files.
- **Route tables from source.** `MapRoute`, `MapHttpRoute`, `MapPageRoute`, `IgnoreRoute`,
  `EnableFriendlyUrls` and `AreaRegistration` (`AreaName`) are read from the unit's C#
  files after stripping comments; positional and named arguments; string literals and
  anonymous-object defaults / constraints only. A non-literal template is reported, not
  guessed. Files that build routes in code (`IRouteProvider`, `RouteDescriptor`,
  `new Route(...)`) are listed and flag the unit's conventional routes.
- **Template conversion.** Conventional routes are instantiated per controller / action:
  `{controller}/{action}/{id}` with defaults gives `/`, `/Home`, `/Home/Index/{id?}`; a
  route without `{controller}` reaches only its default controller; controller constraints
  filter; an optional parameter followed by a required segment becomes required; Web API
  routes keep the verb as `Methods`. Attribute templates keep constraints that ASP.NET Core
  also has; others are dropped and flagged (the route then matches more than legacy).
  Web Forms pages route by file (plus the folder for `Default.aspx`, extensionless paths
  with FriendlyUrls, and `MapPageRoute` URLs); ASMX / WCF route the service file and its
  sub-paths, since SOAP picks the operation by SOAPAction and a service lives in one unit.
- **Clusters.** One route per (template, methods). A route goes to `migrated` only when its
  unit's Mode A evidence says `verified`; `--assume-migrated` / `--move` are previews and
  the status says so. Unmatched requests go to legacy (`/{**catch-all}`, order 100000).
- **For a person.** The same route from two units (kept on legacy), routes that overlap a
  route on the other cluster (YARP decides by precedence, legacy by registration order),
  route tables not found (template default assumed; kept on legacy if moved), code-built
  routes, dropped constraints, Async-suffixed action names (ASP.NET Core strips the suffix
  by default).
- **Check (`--validate`).** `lma-yarp-check:1` (.NET 10 SDK image + Yarp.ReverseProxy
  2.3.0) loads the generated config with the real YARP, offline (`--network none`), with
  two stub backends, and replays probes through it: one per route (a sample URL from the
  template), the same URL upper-cased, a wrong-method probe for method-restricted routes,
  and an unknown path. Probes are asserted except where routes on different clusters
  overlap (recorded, not asserted). A hand-made invalid template is rejected by YARP at load
  (`InvalidOperationException: Unable to load or apply the proxy configuration`) and a
  wrong cluster fails 3 probes, so the check can fail.

### Results (`docs/evidence/graph-spot-check/yarp/`)

| case | routes | handlers | to migrated | flagged | YARP loaded | probes asserted / passed |
|---|---:|---:|---:|---:|---|---|
| eshop-mvc, evidence only (unit `compiles`) | 11 | 12 | 0 | 0 | yes | 25 / 25 |
| eshop-mvc, preview: 3 routes moved | 11 | 12 | 4 | 0 | yes | 25 / 25 |
| eshop-webforms, preview: 2 routes moved | 14 | 10 | 2 | 0 | yes | 28 / 28 |
| eshop-ntier, preview: WCF unit assumed verified | 2 | 10 | 2 | 0 | yes | 5 / 5 |
| eshop-mvc, two apps (legacy MVC + eShopPorted) | 17 | 24 | 3 | 17 | not run | - |
| orchard, evidence only | 309 | 530 | 0 | 309 | yes | 692 / 692 |

- eshop-mvc: `{controller}/{action}/{id}` with defaults Catalog / Index gives `/`, `/Catalog`
  and `/Catalog/Index/{id?}`; `[HttpPost, ActionName("Delete")] DeleteConfirmed` merges into
  `/Catalog/Delete/{id?}` (the graph's Endpoint name `POST /Catalog/DeleteConfirmed` is not
  the URL legacy serves; Endpoint keys were left unchanged); the attribute route keeps its
  constraint (`/items/{catalogItemId:int}/pic`); Web API gives `/api/Brands/{id?}` for GET
  and DELETE.
- Routing both MVC apps in the eshop-mvc repo at once flags all 17 routes: 11 are defined
  by both units (kept on legacy), and the ported app's 3 attribute routes overlap the
  legacy Web API routes.
- Orchard builds its routes in code (module `Routes.cs` with `RouteDescriptor`, modules as
  areas) and has no `MapRoute` in most module projects: every route is flagged and stays on
  legacy. The 309-route config still loads in YARP and routes the asserted probes as
  generated. Test projects that reference MVC are not treated as web apps.

## Limits

- No independent second model ran: both live runs used Claude (`claude-opus-5-5`), the
  worker model. The numbers are agreement of one model with the graph, not cross-vendor.
- Orchard ran on prompt v1 and oscommerce on v2; they are not directly comparable. The
  orchard refutations are mostly overload granularity (measured above).
- The weighted interval for oscommerce is wide (81.5-100%) because strata are small.
- The model sees one call site per edge (the graph's evidence line), not every site.
- YARP: route tables are read from string literals only; code-built routes (Orchard) are
  not extracted; MVC 5 areas without `AreaRegistration` / `[RouteArea]` are not detected;
  one config per repo, no `Hosts` match, so separate web apps on separate hosts need
  `--app`; regex / range constraints get no probe; the check runs YARP with stub
  backends, not the legacy and migrated apps themselves (no web unit is verified yet).
