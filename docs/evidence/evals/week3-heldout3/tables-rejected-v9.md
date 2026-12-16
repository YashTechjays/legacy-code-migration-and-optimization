### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 48 (3) | 90% (43/48) | 88%-94% | 77-100% | 78-95% | 81% | 100% | 3 |
| claude-haiku-5-5 | 16 | 48 (3) | 90% (43/48) | 81%-94% | 75-100% | 78-95% | 81% | 94% | 2 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 48 | 6% | 6%-6% | 0-19% | - | 6% | 6% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 84% (165/197) | 78%-87% | 68-96% | n/a | n/a | n/a | 8.83 | 0.184 (0.127-0.244) | 2.49-3.48 | 20.2 | 20.9 (17.4-24.3) |
| claude-haiku-5-5 | 88% (160/182) | 86%-90% | 72-99% | n/a | n/a | n/a | 0.87 | 0.018 (0.011-0.028) | 0.25-0.36 | 25.1 | 33.4 (25.0-42.7) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: osc-h3-change-password (2/3), osc-h3-create-account (1/3), osc-h3-failed-logins (1/3)
- claude-haiku-5-5: orchard-h3-forms-signout (2/3), osc-h3-manufacturer-delete (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
