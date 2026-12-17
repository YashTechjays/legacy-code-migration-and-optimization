### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 48 (3) | 40% (19/48) | 38%-44% | 19-65% | 27-54% | 38% | 44% | 1 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 48 | 19% | 19%-19% | 0-44% | - | 19% | 19% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 95% (126/133) | 93%-96% | 88-100% | n/a | n/a | n/a | 3.66 | 0.076 (0.058-0.095) | 0.81-1.79 | 13.2 | 15.0 (13.2-16.7) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: demo-h4-checkout-total (1/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
