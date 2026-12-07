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

Reporting: the new passes on today's code are the main result (k = 2). The D27 pass is
pooled in as a third trial in a second table, marked as such: since D27, `search_code`
stopped listing files of a nested repo twice (osCommerce admin/ inside the storefront),
so the D27 pass ran on slightly different tool output.
