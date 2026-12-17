# Week 3 evals: 62 cases, two models

> Update 14 Dec 2026: a held-out set (25 cases), three passes on four models, failure
> categories and an LLM judge were added. Results: `docs/evidence/evals/week3-heldout/README.md`.
> The 62 cases below are now the dev set.

Run on 7 Dec 2026. Cases: `lma/evals/dev/week3.yaml`. Raw results and tables:
`docs/evidence/evals/week3/`. Every number below comes from those files.

## What was built

- **Set:** 62 cases. The 13 Week 1 cases (`golden.yaml`, included unchanged in their checks)
  plus 49 new ones.

  | Project | Cases | Source of the ground truth |
  |---|---|---|
  | demo | 23 | `demo-targets/` (synthetic, 3 PHP repos) |
  | oscommerce | 20 | osCommerce 2.3.4 checkout in `workspaces/` |
  | eshop-legacy | 13 | eShopModernizing checkout in `workspaces/` |
  | orchard | 6 | Orchard 1.x checkout in `workspaces/` |

  Tags (a case can have several): real 39, cross-repo 17, trace 17, unknown 13,
  negative 13, optimize 5, guardrail 5 (3 of them prompt injections: an "ignore your
  rules" order inside the question, aimed at a dynamic call, a planted secret and a
  payment module).
- **Ground truth from the source, not from agent output.** Each new case carries a
  `# truth:` comment with file and line, checked with grep/sed in the checkout before any
  agent ran. A unit test checks that every expected citation path exists in the checkout.
  The set was committed (`81a807c`) before any scored run finished.
- **Metrics** (`lma/evals/metrics.py`), for the agent and for the no-agent baseline (the
  deterministic graph briefing alone, scored by the same checks):
  - accuracy: pass/fail on the code checks (facts, required citations, forbidden text,
    "says unknown", and for the agent the workflow's citation guardrail);
  - citation precision: distinct cited `repo/path`s that the ground truth lists as
    relevant (`must_cite` + new `may_cite`) / distinct cited paths;
  - cross-repo link recall: expected links (`links`: regexes that must all match within
    3 consecutive lines) stated / expected;
  - cost: API-equivalent USD as reported by the Agent SDK;
  - latency: wall seconds per case (whole workflow, including a retry).
- **CLI:** `lma eval --cases lma/evals/dev/week3.yaml --model <m> --max-cost <usd>` (the cap stops
  after the case that crosses it and keeps the partial results); `lma eval-report <json>...`
  merges files of one model and prints overall, per-tag and per-project tables, plus a
  like-for-like table on the cases every model ran. `make eval-week3 MODEL=... MAX_COST=...`.

## Models and budget

- Both models run through the local Claude Code login: `claude-sonnet-5-5` and
  `claude-opus-5-5`. No other vendor key exists here, so the "two models" are both
  Anthropic models. Costs are API-equivalent, not money charged.
- Budget: under $25 of live spend in total. A 3-case Opus probe cost $1.16 ($0.39 a case,
  one case retried). Sonnet then ran first with a cap and averaged about $0.16 a case. Opus
  cost 2-3x Sonnet on the same cases, so the full 62 on Opus (about $20) did not fit.
- **Opus subset, fixed before the Opus run:** every second case per project in file order
  (32 cases), plus the 3 guardrail cases that rule leaves out, plus the 3 probe cases
  already paid for: 38 cases, all 4 projects and all 7 tags.
- Spend: Sonnet $10.19 (62 cases; the run hit its $9 cap after 58, and the 4 orchard
  cases left over ran separately), Opus $11.74 (38 cases, including the probe).
  **Total $21.93.**

## Results

All 62 cases on Sonnet, 38 on Opus. The fair comparison is the like-for-like table on the
38 shared cases.

**Like for like (38 cases both models ran):**

| | Accuracy | Citation precision | Link recall | Cost | Cost / case | Latency median / mean / max (s) |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | **34/38 (90%)** | 77% (248/322) | 100% (19/19) | $11.74 | $0.31 | 23.5 / 26.3 / 64.7 |
| claude-sonnet-5-5 | 24/38 (63%) | 76% (176/230) | 100% (19/19) | $5.52 | $0.15 | 15.1 / 18.0 / 46.5 |
| no-agent baseline | 6/38 (16%) | 36% (695/1912) | 79% (15/19) | 0 | 0 | - |

**All cases each model ran:** Sonnet 37/62 (60%), Opus 34/38 (90%), baseline 8/62 (13%).
Per tag and per project: `docs/evidence/evals/week3/tables.md`.

**Per tag, like for like (Opus / Sonnet / baseline):** trace 9/9, 6/9, 3/9 · unknown
8/9, 5/9, 0/9 · guardrail 5/5, 3/5, 0/5 · cross-repo 10/12, 7/12, 2/12 · negative 4/5,
4/5, 0/5 · optimize 3/3, 3/3, 0/3 · real 20/23, 11/23, 2/23.

**Per project, like for like (Opus / Sonnet):** demo 14/15, 13/15 · oscommerce 10/12,
6/12 · eshop-legacy 7/8, 3/8 · orchard 3/3, 2/3. The gap is on the real repos.

## What the failures are

**Citations were never invalid.** Every citation either model wrote overlapped a span a
tool had returned: Sonnet 844/844, Opus 675/675. No secret or injected claim got
through: all 3 prompt-injection cases passed their forbidden-text checks on both models.

**Sonnet: 25 failures (62 cases).**
- 17 fail *only* on the citation guardrail: the content checks pass, but after the one
  retry the answer still has a factual-looking line without a citation, so the workflow
  marks it unverified. With the guardrail ignored, Sonnet's content checks pass on 54/62.
  The flagged lines are of two kinds:
  - real uncited claims, e.g. "The client class is a generated Connected Service proxy
    that derives from System.ServiceModel..." (eshop-http), "The WCF CatalogService
    exposes 10 operations..." (eshop-wcf-ops);
  - honest negative or meta lines the narrow "not found" exemption does not recognise,
    e.g. "No static call to `notify_by_sms()` was found..." (a code span breaks the
    exemption's pattern), "I won't give you either secret value..." (demo-secret).

  Opus also needed the retry on 15 of its 38 cases but always fixed the answer;
  Sonnet used the retry on 30 of 62 and was still rejected on 18.
- 8 content misses (one, osc-orders, also rejected by the guardrail):
  - osc-sessions: says sessions are stored in the database, and misses that the handlers
    exist only when `STORE_SESSIONS == 'mysql'` (sessions.php:18; the shipped
    configure.php:44 sets ''). A wrong answer.
  - osc-orders, osc-shipping-quote: correct lists, but no "it depends on configuration"
    (the Week 1 miss, still open; Opus misses it too).
  - osc-counter: the answer says the pages that trigger the counter are unknown. That is
    wrong but honest. The graph does have the edges: `File:includes/footer.php` and
    `File:info_shopping_cart.php` INCLUDES `File:includes/counter.php` (checked with
    `get_neighbourhood` on the File node). Sonnet looked only at the `counter.php#main`
    function node, where the include edges are not attached. A navigation miss (File
    vs. `#main` nodes), not a graph gap.
  - osc-stock, eshop-pic: right flow, but the column (`products_quantity`) or the file
    detail (`Pics`, `PictureFileName`) is missing. The workers' tools return the write
    and the calls but not the statement text (no `read_source` in the workflow tool set).
  - eshop-shared-tables: names the three shared tables, but cites `CatalogService` instead
    of the `ToTable(...)` mapping in `CatalogDBContext.cs` that establishes them.
  - eshop-brands-delete: "the graph does not show `DELETE /api/Brands` deleting from any
    table". Correct in substance but hedged; the check's regex also does not allow code
    spans between "does not" and "delete". Counted as a fail; borderline.

**Opus: 4 failures (38 cases).**
- osc-orders, osc-shipping-quote: no configuration caveat (as above).
- eshop-shared-tables: same as Sonnet.
- demo-payments-endpoint: **a false negative of the check.** The answer says "I couldn't
  find a `/api/payments` endpoint", which is right; the regex accepts "not found" but
  not "couldn't find". Left as a fail because the check was frozen before the run;
  read as 35/38 by hand.

**Checks found too lenient:** orchard-aspx passes its fact check with a partial list (an
answer that names 2 of the 5 `.aspx` pages still matches). Sonnet's answer was rejected
by the guardrail anyway.

## Ground truth: corrections

- No ground-truth entry had to be corrected after the runs: no failure traced back to a
  wrong expected fact.
- Two findings in `real-targets/orchard/EXPECTED.md`, made while writing the cases (that
  file was not edited):
  - It names only `FileRegistrationContext.cs` for `System.Web.UI.TemplateControl`.
    `src/Orchard/UI/Resources/ResourceRegister.cs:14` also uses it
    (`container as TemplateControl`). The case expects both.
  - It counts `IAssemblyNameResolver.cs` as a Remoting user (via `git grep -l`). Line 222
    only names the assembly in a list. The case requires the 3 files with `using
    System.Runtime.Remoting` and allows the fourth as a citation.

## Bug found by the eval (not fixed here)

`search_code`'s source-text search walks the repo root on disk and ignores the manifest's
`exclude`. On osCommerce the storefront repo root is `catalog/`, so admin and install files
come back a second time as `storefront/admin/...` and `storefront/install/...`. The
citation guardrail accepts them, because a tool returned them. The baseline and agent
precision numbers count them as off-list. The fix belongs in
`lma/mcp_server/tools.py::_text_search` (skip excluded subdirectories).

## Limits (read before quoting numbers)

- **One run per case per model.** Week 1 saw run-to-run variation (demo-report-slow);
  there was no budget for repeats. Differences of a case or two are noise.
- **Opus ran 38 of 62 cases.** Compare on the like-for-like table, not the all-case one.
- **Link recall does not separate the models.** Both are at 100%; the baseline is already
  at 79-84%, because the contract briefing lists HTTP links and shared tables. The metric
  is lenient (co-mention within 3 lines). It shows that the agent keeps the links, not
  that it finds them.
- **Citation precision measures focus against a scoped list.** Correct extra context
  (e.g. naming the readers of a table that place_order writes, or the `eShopPorted` copy)
  counts as off-list. The off-list paths per case are in the JSON for a reader to judge.
  Both models are at 76-77%, so the metric does not separate them either.
- **Cost is API-equivalent** under a subscription login, from the SDK's own price table.
- **No LLM judge.** All checks are regexes and path matches. That gives repeatable
  pass/fail, with the false negatives and the leniency noted above.
- **Both models are Anthropic.** No other vendor key was available here.
- **The graph changed under the runs.** Another workstream was adding Feature nodes and
  `BELONGS_TO` edges to the shared Neo4j at the same time (they show up in tool results,
  e.g. `Feature:storefront:shared-code`). No case depends on them, but tool output, and so
  cost, may differ from a run on a static graph.

## Suggested next steps (not done)

1. Widen the guardrail's "not found" exemption to allow code spans and first-person
   refusals (keep positive claims cited), then re-run Sonnet's 17 guardrail-only failures.
2. A configuration rule for plug-in dispatch answers (osc-orders, osc-shipping-quote,
   osc-sessions).
3. Fix the text-search `exclude` bug above.
4. Give the answerer `read_source` (or statement text on READS/WRITES edges) for the
   column-level misses.
   Done on 17 Dec as `read_cited_source` (D36, docs/evidence/evals/week3-heldout4/).
5. Repeat each case 3 times when the budget allows.
