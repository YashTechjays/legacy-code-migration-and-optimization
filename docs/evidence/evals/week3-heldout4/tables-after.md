### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 48 (3) | 100% (48/48) | 100%-100% | 100-100% | 93-100% | 100% | 100% | 0 |
| claude-haiku-5-5 | 16 | 48 (3) | 98% (47/48) | 94%-100% | 94-100% | 89-100% | 94% | 100% | 1 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 48 | 19% | 19%-19% | 0-44% | - | 19% | 19% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 97% (120/124) | 93%-100% | 93-100% | n/a | n/a | n/a | 6.06 | 0.126 (0.089-0.168) | 1.81-2.22 | 16.6 | 18.8 (15.7-22.0) |
| claude-haiku-5-5 | 97% (115/119) | 95%-98% | 93-100% | n/a | n/a | n/a | 0.40 | 0.008 (0.006-0.011) | 0.12-0.15 | 17.6 | 19.7 (16.5-23.1) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: none
- claude-haiku-5-5: eshop-h4-webforms-paging (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)

### Like for like: the 16 cases every model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 48 (3) | 100% (48/48) | 100%-100% | 100-100% | 93-100% | 100% | 100% | 0 |
| claude-haiku-5-5 | 16 | 48 (3) | 98% (47/48) | 94%-100% | 94-100% | 89-100% | 94% | 100% | 1 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 48 | 19% | 19%-19% | 0-44% | - | 19% | 19% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 97% (120/124) | 93%-100% | 93-100% | n/a | n/a | n/a | 6.06 | 0.126 (0.089-0.168) | 1.81-2.22 | 16.6 | 18.8 (15.7-22.0) |
| claude-haiku-5-5 | 97% (115/119) | 95%-98% | 93-100% | n/a | n/a | n/a | 0.40 | 0.008 (0.006-0.011) | 0.12-0.15 | 17.6 | 19.7 (16.5-23.1) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: none
- claude-haiku-5-5: eshop-h4-webforms-paging (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
