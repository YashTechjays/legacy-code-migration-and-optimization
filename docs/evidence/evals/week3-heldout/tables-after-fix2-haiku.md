### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 25 | 75 (3) | 88% (66/75) | 80%-96% | 77-97% | 79-94% | 80% | 96% | 4 |
| no-agent baseline (cases of claude-haiku-5-5) | 25 | 75 | 20% | 20%-20% | 4-36% | - | 20% | 20% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 75% (248/330) | 72%-79% | 63-87% | 100% (21/21) | 100%-100% | 100-100% | 0.69 | 0.009 (0.007-0.012) | 0.20-0.26 | 20.1 | 22.9 (19.7-26.4) |

#### Flaky cases (right in some trials, wrong in others)

- claude-haiku-5-5: demo-ho-injection-invoices (1/3), demo-ho-invoice-status (2/3), demo-ho-order-status (1/3), osc-ho-product-notifications (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
