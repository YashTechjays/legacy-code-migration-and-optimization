### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 12 | 36 (3) | 100% (36/36) | 100%-100% | 100-100% | 90-100% | 100% | 100% | 0 |
| claude-haiku-5-5 | 12 | 36 (3) | 97% (35/36) | 92%-100% | 92-100% | 86-100% | 92% | 100% | 1 |
| no-agent baseline (cases of claude-sonnet-5-5) | 12 | 36 | 25% | 25%-25% | 0-50% | - | 25% | 25% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 100% (65/65) | 100%-100% | 100-100% | n/a | n/a | n/a | 3.41 | 0.095 (0.061-0.134) | 0.85-1.41 | 14.4 | 16.1 (13.1-19.5) |
| claude-haiku-5-5 | 98% (64/65) | 95%-100% | 95-100% | n/a | n/a | n/a | 0.23 | 0.006 (0.004-0.008) | 0.06-0.10 | 14.8 | 14.8 (12.7-16.9) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: none
- claude-haiku-5-5: osc-h5-review-delete (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)

### Like for like: the 12 cases every model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 12 | 36 (3) | 100% (36/36) | 100%-100% | 100-100% | 90-100% | 100% | 100% | 0 |
| claude-haiku-5-5 | 12 | 36 (3) | 97% (35/36) | 92%-100% | 92-100% | 86-100% | 92% | 100% | 1 |
| no-agent baseline (cases of claude-sonnet-5-5) | 12 | 36 | 25% | 25%-25% | 0-50% | - | 25% | 25% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 100% (65/65) | 100%-100% | 100-100% | n/a | n/a | n/a | 3.41 | 0.095 (0.061-0.134) | 0.85-1.41 | 14.4 | 16.1 (13.1-19.5) |
| claude-haiku-5-5 | 98% (64/65) | 95%-100% | 95-100% | n/a | n/a | n/a | 0.23 | 0.006 (0.004-0.008) | 0.06-0.10 | 14.8 | 14.8 (12.7-16.9) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: none
- claude-haiku-5-5: osc-h5-review-delete (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
