# Feature mapper v2 and local embeddings (8 Dec 2026, agent `feat`)

Projects used: `feat-oscommerce` (copy of osCommerce 2.3.4: storefront, admin, install) and
`feat-demo` (copy of demo-targets). The existing `demo` / `oscommerce` projects and their
Feature nodes were not changed (the demo check below only read them, from cache).

## A. Feature mapper v2

### Ground truth (written before the mapper was changed)
`lma/evals/feature_truth/oscommerce.yaml`: 109 entry points labelled with business features
and areas (each feature has `basis` citations), 60 reached functions with allowed features,
28 unreached functions with a reason (plugin / named_in_text / dead / dynamic_name).
One label was corrected after the first run, with the evidence in the file:
`MCAPI::listSubscribe` is dead, not a plug-in. The dead / named_in_text / dynamic_name labels
are re-checked against the source by `tests/integration/test_feature_truth.py` (it has a
negative control: used functions must fail the dead check).

### What changed (all deterministic; no dynamic call is guessed)
- Resolver: PHP 4 constructors on `new C` (method named like the class), and typed calls
  `$x = new C; $x->m()` when `$x` gets nothing else in that scope (lma/graph/resolve.py,
  lma/adapters/php/adapter.py). Dynamic includes keep a `path_pattern` glob.
- Library cut-off (lma/summarise/merge_rules.py): files loaded by the bootstrap of many
  pages, files included by 2+ files, plug-in candidate files and tables written by many
  groups are not evidence for merging two pages.
- File-name prefix merge: `checkout_shipping` + `checkout_payment` merge when they also
  share own code (reached only by that prefix family) or an uncommon written table.
- Plug-in families (lma/summarise/plugins.py): UNRESOLVED dynamic includes with a literal
  directory group the files they may load (e.g. includes/modules/payment/*.php). A family
  is linked to the loading feature as a candidate only (`loads_plugins`), never merged.
- Admin and catalog stay separate: clusters never cross repos; the score counts area-level
  wrong merges (0 in v2).
- Every unreached function gets a reason (lma/summarise/unreached.py): third_party,
  magic_method, named_in_text (quoted name in source/SQL, with the cite), untyped_dispatch,
  called_by_unreached, no_reference.

### Results on feat-oscommerce (`scores-summary.json`, `score-*.json`)
| mapper | features | purity | wrong merges | pair precision | pair recall | function coverage | function precision | unreached (no cluster) | with reason | reason accuracy |
|---|---|---|---|---|---|---|---|---|---|---|
| D27 mapper, D27 graph (`score-d27-graph-v1.json`) | 99 | 0.954 | 3 | 0.462 | 0.021 | 0.867 | 0.965 | 2,092 | 0 | 0.0 |
| v1 rule on the new graph | 99 | 0.954 | 3 | 0.417 | 0.017 | 0.983 | 0.957 | 1,934 | 0 | 0.0 |
| **v2** | 103 + 22 plug-in families | **1.0** | **0** | **1.0** | 0.024 | **1.0** | **0.992** | **628** | **628** | **0.964** |
| negative control: v2 without the cut-off | 90 | 0.954 | 3 | 0.633 | 0.065 | 0.983 | 0.953 | 628 | 628 | 0.964 |
| ablation: no prefix merge | 107 | 1.0 | 0 | 1.0 | 0.007 | 1.0 | 0.992 | 628 | 628 | 0.964 |
| ablation: no plug-in families | 103 | 1.0 | 0 | 1.0 | 0.024 | 1.0 | 0.992 | 1,934 | 1,934 | 0.357 |

- The negative control scores worse, as required: the 3 wrong merges come back.
- v2 reasons for the 628: no_reference 392, called_by_unreached 135, untyped_dispatch 36,
  magic_method 35, named_in_text 30. 1,317 more functions sit in the 22 plug-in families
  (family accuracy 1.0 against the truth `dirs`).
- The one reason miss is `quote_oanda_currency` (truth: dynamic_name; mapper: no_reference).
  Its name is built at runtime (`'quote_' . MODULE_...`); the mapper does not guess it.
- The one remaining function miss: `order::cart` is reachable from account_history_info
  through the order constructor's branch, so it lands in that feature as well.
- Pair recall stays low (0.024): v2 is precise but conservative. The truth groups many
  pages per feature (e.g. all account pages); v2 only merges pages with shared own code, a
  shared class or a common prefix. More recall needs signals we do not have statically.
- Demo checks: `lma features -p demo --worker none --no-write --expect
  tests/fixtures/features/demo_expected.yaml` = 34/34 (cache only, 0 model calls).
  feat-demo fresh naming: 33/34 (one rule-citation miss from the model without summaries).

## B. Local embeddings and `semantic_search`

- Model: BAAI/bge-small-en-v1.5 via fastembed 0.9.1, weights
  Qdrant/bge-small-en-v1.5-onnx-Q, file model_optimized.onnx, sha256
  51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431, 384 dimensions, CPU.
  Weights fetched once (`lma embed --download`); every other run is offline
  (`local_files_only`, HF_HUB_OFFLINE). Stored model id: `<name>@<sha256[:12]>`.
- Table `lma_embeddings` (Postgres pgvector), key (project, node_id, model) with
  content_hash = sha256 of the embedded text. One document per node: `summary` (model
  summary + claims, plus the facts card for functions/files), `feature` (Feature node name,
  description, rules, entries, tables), `facts` (deterministic card from the graph:
  name split into words, path, callees, callers, tables, external calls). Text is
  secret-redacted first.
- Runs (`embed-runs.json`): feat-oscommerce 3,427 documents (function/facts 2,587,
  file/facts 713, feature/feature 105, feature/summary 22) in 290.8 s, 80 redactions;
  re-run: 0 embedded, 3,427 unchanged, 2.5 s (incremental). feat-demo: 52 documents
  (44 summaries) in 6.4 s.
- MCP tool `semantic_search(query, level?, repo?, limit)`: schema-validated (pydantic +
  in-tool checks), read-only, each hit has score, source and repo/path/lines evidence.
  In ALL_TOOLS, not in DEMO_TOOLS (test).

### recall@5 by file, 23 labelled queries (`lma/evals/semantic_queries.yaml`)
Labels were written from the source layout before either tool was run (basis per query).

| run | search_code | semantic_search | MRR@5 (sc / sem) |
|---|---|---|---|
| model (`recall-semantic.json`) | 0.478 | **0.913** | 0.319 / 0.797 |
| negative control: random query vectors (`recall-control-random.json`) | 0.478 | 0.130 | |
| ablation: same texts, bag-of-words cosine (`recall-ablation-bow.json`) | 0.478 | 0.391 | 0.319 / 0.241 |

By project (model run): feat-oscommerce 18 queries, search_code 0.389, semantic 0.889;
feat-demo 5 queries, 0.8 vs 1.0. Semantic misses: "track which visitors are currently on
the site" (whos_online) and "save the order and run the payment after the customer
confirms checkout" (checkout_process.php: payment modules rank first). The random control
collapses and the bag-of-words ablation over the same texts is far lower, so the gain
comes from the model, not from the cards alone. Bias to note: the queries are plain
language, which search_code (name / keyword search) is not built for; on osCommerce most
hits come from deterministic facts cards, because only 22 + 105 feature texts are
model-written there.

### Embeddings in the mapper: not adopted
`mapper-embedding-signal.json`: merging same-repo feature clusters whose entry-file vectors
have cosine >= t. t = 0.95: 93 features, purity 1.0, 0 wrong merges, pair recall 0.075
(from 0.024). t = 0.92: 4 wrong merges, purity 0.954; t = 0.90: 7 wrong merges. The gain
exists only at one threshold tuned on the same truth it is scored on, with a cliff 0.03
below it, and there is no held-out target. Not used in the mapper.

## Commands
```
uv run lma ingest <feat-oscommerce manifest>                    # project feat-oscommerce
uv run lma features -p feat-oscommerce --truth lma/evals/feature_truth/oscommerce.yaml \
    [--mapper v2|v1|no-cutoff|no-prefix|no-plugins] [--worker none --no-write]
uv run lma features -p demo --worker none --no-write --expect tests/fixtures/features/demo_expected.yaml
uv run lma embed -p feat-oscommerce [--download]
uv run lma tool -p feat-oscommerce semantic_search '{"query": "limit failed logins", "limit": 5}'
uv run python -m lma.evals.semantic_recall [--control random|bow] [--out f.json]
uv run pytest tests/integration/test_embeddings_pg.py tests/integration/test_feature_truth.py -m ""
```

## Cost (local Claude login, no API key)
feat-demo feature naming $0.1663; 22 osCommerce plug-in family names $1.8097; feat-demo
summaries (44 calls) $1.4656. Total $3.44 of the $8 cap. Embeddings: $0 (local model).

## Limits
- Truth is one person's reading of one codebase; 60 + 28 sampled functions, not all.
- Pair recall is low by design (see above). Plug-in links are candidates, not edges.
- osCommerce has almost no function/file summaries in feat-oscommerce (cost), so its
  semantic index is mostly deterministic facts cards.
- Search is an exact cosine scan per project + model (no ANN index; the column is untyped
  so any model dimension fits). Fine at thousands of rows; needs a typed HNSW index per
  model for millions.
- Embedding is CPU-bound: about 12 documents/s on this machine for osCommerce cards.
- 23 queries is a small set; recall numbers have wide error bars.
