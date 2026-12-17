### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 16 | 48 (3) | 79% (38/48) | 75%-81% | 60-96% | 66-88% | 75% | 81% | 1 |
| no-agent baseline (cases of claude-haiku-5-5) | 16 | 48 | 19% | 19%-19% | 0-44% | - | 19% | 19% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 98% (88/90) | 97%-100% | 94-100% | n/a | n/a | n/a | 0.33 | 0.007 (0.005-0.009) | 0.09-0.13 | 19.1 | 22.2 (18.6-26.0) |

#### Flaky cases (right in some trials, wrong in others)

- claude-haiku-5-5: eshop-h4-winforms-upload-image (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
