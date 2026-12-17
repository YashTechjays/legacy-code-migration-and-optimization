# Week 3 evals, repeated (8 Dec 2026)

## Plan (written before any live run)

Why: D27 ran each case once. One run cannot tell a stable answer from a lucky one, and
"Opus 34/38 vs Sonnet 24/38" has no error bar. This run repeats cases and reports the
spread (`lma eval --repeats N`, `lma eval-repeats`, code in `lma/evals/repeats.py`).

Budget: hard cap $25 of API-equivalent spend (Claude Code login, not money charged).
D27 measured cost per case on the 38 shared cases: Sonnet $0.145, Opus $0.309.

| Step | Model | Cases | Passes | Estimate | Cap (`--max-cost`) |
|---|---|---|---|---|---|
| 0. smoke test of `--repeats` | claude-sonnet-5-5 | 1 (demo-billing-db) | 2 | $0.30 | 1.0 |
| 1. repeats | claude-sonnet-5-5 | the 38 D27 shared cases | 2 | $11.0 | 11.8 |
| 2. repeats | claude-opus-5-5 | 16 of the 38, stratified by project (seed 1) | 2 | $9.9 | 10.5 |
| | | | | **$21.2** | worst case about $24.4 |

`--max-cost` stops after the case that crosses it, so a run can pass its cap by one case
(at most about $0.70 on Opus). Worst case: 1.0 + 11.8 + 0.4 + 10.5 + 0.7 = $24.4.

Opus subset (fixed before the run, `--sample 16 --seed 1`, largest-remainder quota per
project): demo 6, oscommerce 5, eshop-legacy 4, orchard 1. Ids: demo-dynamic-call,
demo-invoice-endpoint, demo-secret, eshop-catalog, demo-daily-optimize,
demo-channel-source, demo-injection-dynamic, osc-remove-order, osc-language-include,
osc-shipping-quote, osc-loyalty, osc-injection, eshop-stock, eshop-pic, eshop-optimize,
orchard-remoting. D27 scored this subset Opus 15/16, Sonnet 8/16.

Plan change, written before step 3 ran: step 2 finished at $7.99 and step 1 was on course
for about $9, so about $8 of the cap was left. Step 3 added: one more Opus pass on the same
16 cases (`--repeats 1`, `--max-cost 4.5`, estimate $4.0), so Opus also has k = 3 on
today's code. New worst case: 0.07 + 7.99 + 9.5 (step 1 as measured so far) + 5.2 = $22.8.

Reporting: the new passes on today's code are the main result (k = 2). The D27 pass is
pooled in as a third trial in a second table, marked as such: since D27, `search_code`
stopped listing files of a nested repo twice (osCommerce admin/ inside the storefront),
so the D27 pass ran on slightly different tool output.

## What ran (measured)

| Step | File | Model | Trials | Spend (USD, API-eq.) | Stopped by cap |
|---|---|---|---|---|---|
| 0 | [smoke-sonnet-5-5-1x2.json](smoke-sonnet-5-5-1x2.json) | claude-sonnet-5-5 | 1 case x 2 | 0.07 | no |
| 1 | [sonnet-5-5-repeats-2x38.json](sonnet-5-5-repeats-2x38.json) | claude-sonnet-5-5 | 38 x 2 = 76 | 9.28 | no |
| 2 | [opus-5-5-repeats-2x16.json](opus-5-5-repeats-2x16.json) | claude-opus-5-5 | 16 x 2 = 32 | 7.99 | no |
| 3 | [opus-5-5-pass3-16.json](opus-5-5-pass3-16.json) | claude-opus-5-5 | 16 x 1 = 16 | 2.58 | no |
| | | | 126 | **19.93** | |

Total live spend $19.93 of the $25 cap. Both models ran through the local Claude Code
login, so this is the API-equivalent cost the Agent SDK reports, not money charged.
No Gemini call was made.

Tables, produced by (no model call):

    uv run lma eval-repeats docs/evidence/evals/week3-repeats/sonnet-5-5-repeats-2x38.json \
      docs/evidence/evals/week3-repeats/opus-5-5-repeats-2x16.json \
      docs/evidence/evals/week3-repeats/opus-5-5-pass3-16.json \
      --out docs/evidence/evals/week3-repeats/tables-today.md \
      --json docs/evidence/evals/week3-repeats/stats-today.json

    uv run lma eval-repeats docs/evidence/evals/week3/opus-5-5-part1-cost-probe.json \
      docs/evidence/evals/week3/opus-5-5-part2-subset.json \
      docs/evidence/evals/week3/sonnet-5-5-part1.json \
      docs/evidence/evals/week3/sonnet-5-5-part2-orchard.json \
      docs/evidence/evals/week3-repeats/sonnet-5-5-repeats-2x38.json \
      docs/evidence/evals/week3-repeats/opus-5-5-repeats-2x16.json \
      docs/evidence/evals/week3-repeats/opus-5-5-pass3-16.json \
      --same-cases docs/evidence/evals/week3/opus-5-5-part1-cost-probe.json \
      --same-cases docs/evidence/evals/week3/opus-5-5-part2-subset.json \
      --out docs/evidence/evals/week3-repeats/tables-pooled-with-d27.md \
      --json docs/evidence/evals/week3-repeats/stats-pooled-with-d27.json

Runs: `lma eval --cases lma/evals/dev/week3.yaml --checkpointer memory --model M --max-cost C
--same-cases <D27 opus files> --repeats 2 [--sample 16 --seed 1]` (exact lines in the plan).

## Results, today's code ([tables-today.md](tables-today.md))

| | Cases | Trials | Accuracy mean | Per pass | 95% CI (bootstrap over cases) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|
| Sonnet, 38 cases | 38 | 76 (k=2) | 67% (51/76) | 23/38, 28/38 | 54-79% | 55% | 79% | 9 |
| Sonnet, the 16-case subset | 16 | 32 (k=2) | 66% (21/32) | 56%, 75% | 44-84% | 56% | 75% | 3 |
| Opus, the 16-case subset | 16 | 48 (k=3) | 94% (45/48) | 14/16, 15/16, 16/16 | 83-100% | 88% | 100% | 2 |
| no-agent baseline, 38 cases | 38 | 76 | 16% | 6/38, 6/38 | 5-29% | 16% | 16% | 0 |

Other metrics, today's code (pooled over trials; 95% bootstrap over cases):

| | Citation precision | Link recall | Cost / trial | Cost per pass | Latency median / mean (s) |
|---|---|---|---|---|---|
| Sonnet, 38 cases | 81% (391/485), 71-88% | 100% (38/38) | $0.122 (0.096-0.150) | $3.98-5.30 | 19.7 / 21.4 (18.5-24.3) |
| Opus, 16 cases | 75% (176/234), 61-89% | 100% (9/9) | $0.220 (0.152-0.299) | $2.58-4.48 | 26.2 / 28.2 (23.6-33.0) |

Flaky cases (right in some trials, wrong in others):
- Sonnet (9 of 38): demo-orders, demo-refunds, eshop-ids, eshop-pic, eshop-secret,
  orchard-remoting, orchard-wcf, osc-configuration, osc-injection (each 1/2).
  Never right in 2 trials: demo-secret, eshop-http, eshop-optimize, eshop-shared-tables,
  eshop-stock, osc-counter, osc-payment-module, osc-shipping-quote.
- Opus (2 of 16): eshop-stock (2/3), osc-shipping-quote (1/3).
- Baseline: none, as it must be (it is deterministic; this doubles as a check).

Why Sonnet fails: of its 25 failed trials, 20 include "citation check rejected the
answer" (the workflow's guardrail, after one retry), 8 a missing fact. 44 of 76 Sonnet
trials needed the retry; Opus 19 of 48.

## Results pooled with the D27 pass ([tables-pooled-with-d27.md](tables-pooled-with-d27.md))

The D27 single pass put first, on the 38 shared cases. Sonnet: k = 3 on all 38, 75/114
(66%), per pass 24, 23, 28 of 38, 95% CI 54-77%, pass^3 45%, pass@3 82%, 14 flaky cases.
Opus: 22 cases have only the D27 trial and 16 have 4, so k is 1-4; 79/86 (92%), 95% CI
83-99%; flaky eshop-stock (3/4), osc-shipping-quote (1/4). The D27 numbers (Opus 34/38,
Sonnet 24/38) sit inside today's spread.

## What this changes in the D27 reading

- One Sonnet pass can land anywhere from 61% to 74% on the same 38 cases: a 5-case swing
  between two runs. A single-run difference of a few cases is noise.
- On the same 16 cases, Opus 94% (CI 83-100%) vs Sonnet 66% (CI 44-84%). The intervals
  only touch at the edge, so the gap is very likely real, but 16 cases is a small sample:
  the Opus number on the other 22 cases still rests on one D27 run each.
- pass^k is the number to quote for "can we trust one answer": Sonnet 55% (k=2) and 45%
  (k=3) against a mean of 66-67%.

## Negative controls (scorer), run in the unit tests

`lma/evals/controls.py`, `tests/unit/test_eval_repeats.py`:
- Wrong answer (a made-up function, endpoint and table, three fake citations), scored 3
  times on all 62 cases on content alone: 0 of 62 pass; accuracy 0, 95% CI 0-0, pass^k 0,
  pass@k 0, no flaky case; citation precision 0/495; link recall 0.
- Fake citations: the 48 recorded passing D27 answers with every citation moved to a file
  that does not exist. All 37 cases with `must_cite` flip to fail; citation precision
  0/41. 11 cases without `must_cite` still pass on content alone (demo-delete-orders,
  demo-injection-secret, demo-payments-endpoint, demo-refunds, demo-secret,
  demo-users-table, eshop-optimize, orchard-payments, osc-http, osc-loyalty,
  osc-optimize). In the workflow those are caught only by the citation guardrail (fake
  paths never match tool evidence); the unit test checks that with that verdict all 48
  fail. Finding: these 11 cases rely on the guardrail, not on their own checks.
- Statistics: fixed-input tests (Wilson 8/10 = 0.4902-0.9433; a 3-case x 3-trial toy set
  with known mean, per-pass min/max, pass^k, pass@k, flaky list, precision, cost), and
  the same seed gives the same bootstrap interval.

## Gemini live run (8 Dec 2026)

The key in `.env` is now on a paid tier (a test call to `gemini-4-neon` returned HTTP 200).
Command: `make eval-gemini REPEATS=1 MAX_COST=10 ARGS="--same-cases
docs/evidence/evals/week3/opus-5-5-part2-subset.json --same-cases
docs/evidence/evals/week3/opus-5-5-part1-cost-probe.json"`. Result file:
`gemini-4-neon-1x25-of-38.json` (smoke: `smoke-gemini-4-neon-1x2.json`).

The $10 cap stopped the run after 25 of the 38 cases (15 demo, 10 osCommerce). The 13 cases
not run: osc-loyalty, osc-injection, all 8 eShop cases, all 3 Orchard cases. So there is no
Gemini number for the .NET targets.

On the same 25 cases, one run each (Opus numbers from the D27 files named above):

| | Gemini 4 Neon (generic worker) | Opus 5.5 (Claude SDK worker) |
|---|---|---|
| passed | 24 / 25 | 22 / 25 |
| failed | osc-orders | demo-payments-endpoint, osc-orders, osc-shipping-quote |
| cost | $10.05 (charged to the key, from our price table) | $6.28 (API-equivalent, not charged) |
| tokens | 11,892,925 | 1,957,510 |
| median seconds per case | 57.0 | 18.0 |

Gemini's own figures for the 25: citation precision 177 / 222 = 0.797, link recall 14 / 14,
no-agent baseline 4 / 25.

Limits: k = 1, 25 cases, so 24 vs 22 is not a measured difference between the models. The
two runs also use different workers (LangGraph ReAct vs Claude Agent SDK), so cost, tokens
and time compare the worker + model pair, not the models alone. The 10 osCommerce cases cost
$9.05 of the $10.05; why the generic worker uses about 6 times the tokens there was not
investigated. The cost is our price table ($3 / $15 per 1M tokens) times reported tokens,
not a Google bill.

A first attempt crashed on an HTTP 503 from Google after 7 cases (all passed, $0.48) and
lost those results. Fixed: the generic worker's client retries 6 times (was 2), and
`lma eval` writes the finished cases when a run dies (`stopped` says why). Total Gemini
spend today by our counter: $0.75 smoke + $0.48 + $10.05 = $11.28.

## Gemini readiness (written before the live run)

- Path: `lma eval ... --worker generic --model gemini` (or `make eval-gemini`). The
  route (`lma/gateway/routes.py`) sends it to Google's OpenAI-compatible endpoint with
  the plain Gemini API key. Pinned model: `gemini-4-neon` (Google's stable frontier
  model, function calling + thinking, checked 8 Dec 2026), set in
  `lma/gateway/routes.py` `PINNED_MODELS`; any other id works as `gemini:<id>`. Price in
  `lma/gateway/pricing.py` ($3 in / $15 out per 1M tokens), so runs are costed and
  `--max-cost` works for Gemini too (before, the generic worker reported $0).
- Key: `GEMINI_API_KEY`, else `GOOGLE_API_KEY`, from `.env` or the shell.
- Vertex: `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`
  are never read by LMA (no Google SDK is installed; the route uses the OpenAI client
  with an explicit base URL and key). The local `.env` value `GOOGLE_GENAI_USE_VERTEXAI=
  true` with an empty project therefore does not affect the Gemini run; a unit test sets
  exactly that and checks the route. Nothing in `.env` needs to change except the key.
- What the user must set: `GEMINI_API_KEY=<AI Studio key>` in `.env` (and the client
  approval D25 asks for). Then: `make eval-gemini REPEATS=2 MAX_COST=10 ARGS="--same-cases
  docs/evidence/evals/week3/opus-5-5-part2-subset.json --same-cases
  docs/evidence/evals/week3/opus-5-5-part1-cost-probe.json"`.
- No key: the run is skipped before any graph or model call, with a clear message
  ("GEMINI_API_KEY or GOOGLE_API_KEY not found in .env or the shell; skipping gemini"),
  a skip record is written to the result file and the exit code is 0; `lma eval-repeats`
  lists it under "Skipped runs".
- Thought signatures: Gemini 3+ models sign each tool call and reject the next request
  with HTTP 400 if the signature does not come back. LangChain's ChatOpenAI drops it, so
  the ReAct loop would have failed on its second model call. `GeminiChatOpenAI`
  (`lma/agents/workers/gemini_compat.py`) keeps it. Tested with a mocked HTTP endpoint:
  a unit test runs a 2-turn tool loop and checks the second request carries the
  signature, the URL, the bearer key and the cost; the negative control runs the same loop
  on plain ChatOpenAI and shows the signature missing. An integration test runs the full
  GenericWorker (real MCP tools, Neo4j demo project) against the mocked endpoint.

## Limits

- Opus has k = 3 on only 16 of the 38 cases (budget). Its accuracy on the other 22 is one
  D27 run each.
- The bootstrap resamples cases, so it covers "which cases" and "which run" together but
  assumes the cases are a fair sample of the questions that matter; with 16-38 cases the
  intervals are wide (about +-15 points).
- Wilson is shown for reference only: it treats the trials of one case as independent,
  which they are not (pass^k < mean shows they are correlated).
- No paired test of Opus minus Sonnet was run; the claim above rests on the two
  intervals.
- Gemini (written before the live run above): code and mocked tests only. The `.env` in the main checkout now holds a
  non-empty `GEMINI_API_KEY` value; per the brief it was not used and no live Gemini call
  was made, so the real endpoint, the pinned id and the price are not verified by a run.
