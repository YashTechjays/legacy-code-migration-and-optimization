### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI 
(bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 12 | 36 (3) | 94% (34/36) | 92%-100% | 83-100% | 82-98% | 
92% | 100% | 1 |
| claude-haiku-5-5 | 12 | 36 (3) | 100% (36/36) | 100%-100% | 100-100% | 90-100%
| 100% | 100% | 0 |
| no-agent baseline (cases of claude-sonnet-5-5) | 12 | 36 | 25% | 25%-25% | 
0-50% | - | 25% | 25% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled)
| per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total 
min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 97% (90/93) | 97%-97% | 90-100% | n/a | n/a | n/a | 3.86 |
0.107 (0.074-0.149) | 1.13-1.59 | 17.9 | 17.7 (15.2-20.4) |
| claude-haiku-5-5 | 96% (96/100) | 91%-100% | 91-100% | n/a | n/a | n/a | 0.28 
| 0.008 (0.005-0.011) | 0.08-0.12 | 18.9 | 19.9 (15.7-24.1) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: eshop-h6-mvc-create-post (1/3)
- claude-haiku-5-5: none
- no-agent baseline: none (deterministic, so any entry here is a bug)

### Like for like: the 12 cases every model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI 
(bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 12 | 36 (3) | 94% (34/36) | 92%-100% | 83-100% | 82-98% | 
92% | 100% | 1 |
| claude-haiku-5-5 | 12 | 36 (3) | 100% (36/36) | 100%-100% | 100-100% | 90-100%
| 100% | 100% | 0 |
| no-agent baseline (cases of claude-sonnet-5-5) | 12 | 36 | 25% | 25%-25% | 
0-50% | - | 25% | 25% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled)
| per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total 
min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 97% (90/93) | 97%-97% | 90-100% | n/a | n/a | n/a | 3.86 |
0.107 (0.074-0.149) | 1.13-1.59 | 17.9 | 17.7 (15.2-20.4) |
| claude-haiku-5-5 | 96% (96/100) | 91%-100% | 91-100% | n/a | n/a | n/a | 0.28 
| 0.008 (0.005-0.011) | 0.08-0.12 | 18.9 | 19.9 (15.7-24.1) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: eshop-h6-mvc-create-post (1/3)
- claude-haiku-5-5: none
- no-agent baseline: none (deterministic, so any entry here is a bug)

