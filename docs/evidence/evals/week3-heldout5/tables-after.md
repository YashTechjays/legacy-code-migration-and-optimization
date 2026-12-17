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
| claude-sonnet-5-5 | 98% (62/63) | 95%-100% | 94-100% | n/a | n/a | n/a | 2.17 | 0.060 (0.037-0.085) | 0.64-0.81 | 13.3 | 13.9 (11.4-16.3) |
| claude-haiku-5-5 | 100% (68/68) | 100%-100% | 100-100% | n/a | n/a | n/a | 0.23 | 0.006 (0.004-0.009) | 0.07-0.08 | 15.4 | 16.5 (13.8-19.2) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: none
- claude-haiku-5-5: demo-h5-discount-code (2/3)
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
| claude-sonnet-5-5 | 98% (62/63) | 95%-100% | 94-100% | n/a | n/a | n/a | 2.17 | 0.060 (0.037-0.085) | 0.64-0.81 | 13.3 | 13.9 (11.4-16.3) |
| claude-haiku-5-5 | 100% (68/68) | 100%-100% | 100-100% | n/a | n/a | n/a | 0.23 | 0.006 (0.004-0.009) | 0.07-0.08 | 15.4 | 16.5 (13.8-19.2) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: none
- claude-haiku-5-5: demo-h5-discount-code (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
