### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 48 (3) | 98% (47/48) | 94%-100% | 94-100% | 89-100% | 94% | 100% | 1 |
| claude-haiku-5-5 | 16 | 48 (3) | 90% (43/48) | 88%-94% | 79-98% | 78-95% | 75% | 100% | 4 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 48 | 19% | 19%-19% | 0-44% | - | 19% | 19% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 85% (129/152) | 83%-88% | 74-94% | n/a | n/a | n/a | 10.95 | 0.228 (0.165-0.291) | 3.05-4.35 | 21.8 | 22.6 (19.0-25.9) |
| claude-haiku-5-5 | 91% (125/137) | 88%-93% | 87-96% | n/a | n/a | n/a | 0.59 | 0.012 (0.009-0.016) | 0.18-0.21 | 20.8 | 22.7 (19.4-26.3) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: eshop-h4-webforms-edit-save (2/3)
- claude-haiku-5-5: demo-h4-daily-job-schedule (2/3), eshop-h4-webforms-edit-save (2/3), osc-h4-account-edit (2/3), osc-h4-language-delete (1/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)

### Like for like: the 16 cases every model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 48 (3) | 98% (47/48) | 94%-100% | 94-100% | 89-100% | 94% | 100% | 1 |
| claude-haiku-5-5 | 16 | 48 (3) | 90% (43/48) | 88%-94% | 79-98% | 78-95% | 75% | 100% | 4 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 48 | 19% | 19%-19% | 0-44% | - | 19% | 19% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 85% (129/152) | 83%-88% | 74-94% | n/a | n/a | n/a | 10.95 | 0.228 (0.165-0.291) | 3.05-4.35 | 21.8 | 22.6 (19.0-25.9) |
| claude-haiku-5-5 | 91% (125/137) | 88%-93% | 87-96% | n/a | n/a | n/a | 0.59 | 0.012 (0.009-0.016) | 0.18-0.21 | 20.8 | 22.7 (19.4-26.3) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: eshop-h4-webforms-edit-save (2/3)
- claude-haiku-5-5: demo-h4-daily-job-schedule (2/3), eshop-h4-webforms-edit-save (2/3), osc-h4-account-edit (2/3), osc-h4-language-delete (1/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
