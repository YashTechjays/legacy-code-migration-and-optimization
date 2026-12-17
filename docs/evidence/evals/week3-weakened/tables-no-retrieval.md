### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 16 | 48 (3) | 23% (11/48) | 19%-25% | 6-46% | 13-37% | 19% | 25% | 1 |
| no-agent baseline (cases of claude-haiku-5-5) | 16 | 48 | 19% | 19%-19% | 0-44% | - | 19% | 19% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 95% (109/115) | 91%-97% | 90-99% | n/a | n/a | n/a | 0.23 | 0.005 (0.004-0.006) | 0.06-0.08 | 19.6 | 23.1 (20.3-26.4) |

#### Flaky cases (right in some trials, wrong in others)

- claude-haiku-5-5: osc-h4-banner-delete (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
