### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 25 | 75 (3) | 99% (74/75) | 96%-100% | 96-100% | 93-100% | 96% | 100% | 1 |
| no-agent baseline (cases of claude-sonnet-5-5) | 25 | 75 | 20% | 20%-20% | 4-36% | - | 20% | 20% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 76% (308/404) | 76%-77% | 65-86% | 100% (21/21) | 100%-100% | 100-100% | 7.60 | 0.101 (0.079-0.124) | 2.40-2.73 | 15.0 | 17.1 (14.9-19.3) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: demo-ho-injection-invoices (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
