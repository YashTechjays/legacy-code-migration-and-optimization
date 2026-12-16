### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 48 (3) | 90% (43/48) | 81%-94% | 77-100% | 78-95% | 81% | 100% | 3 |
| claude-haiku-5-5 | 16 | 48 (3) | 88% (42/48) | 75%-100% | 75-98% | 75-94% | 75% | 100% | 4 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 48 | 6% | 6%-6% | 0-19% | - | 6% | 6% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 89% (154/173) | 85%-91% | 77-98% | n/a | n/a | n/a | 6.63 | 0.138 (0.100-0.177) | 1.63-2.64 | 15.6 | 18.7 (14.3-24.8) |
| claude-haiku-5-5 | 88% (150/170) | 87%-89% | 73-99% | n/a | n/a | n/a | 0.53 | 0.011 (0.008-0.014) | 0.17-0.19 | 19.6 | 25.0 (18.8-33.9) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: orchard-h3-forms-signout (1/3), osc-h3-change-password (1/3), osc-h3-failed-logins (2/3)
- claude-haiku-5-5: orchard-h3-forms-signout (1/3), osc-h3-change-password (2/3), osc-h3-create-account (2/3), osc-h3-manufacturer-delete (1/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
