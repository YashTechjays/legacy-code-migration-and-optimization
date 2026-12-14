### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 48 (3) | 96% (46/48) | 94%-100% | 90-100% | 86-99% | 88% | 100% | 2 |
| claude-haiku-5-5 | 16 | 48 (3) | 98% (47/48) | 94%-100% | 94-100% | 89-100% | 94% | 100% | 1 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 48 | 38% | 38%-38% | 19-62% | - | 38% | 38% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 78% (148/190) | 74%-81% | 67-88% | n/a | n/a | n/a | 6.47 | 0.135 (0.087-0.198) | 1.77-2.49 | 12.3 | 15.4 (12.2-19.7) |
| claude-haiku-5-5 | 86% (149/173) | 85%-88% | 78-94% | n/a | n/a | n/a | 0.55 | 0.011 (0.007-0.017) | 0.17-0.20 | 15.2 | 21.7 (15.8-28.7) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: eshop-h2-mvc-edit-post (2/3), orchard-h2-msmq (2/3)
- claude-haiku-5-5: eshop-h2-webforms-routes (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
