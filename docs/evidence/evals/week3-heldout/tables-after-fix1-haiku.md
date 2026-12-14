### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 25 | 75 (3) | 84% (63/75) | 80%-88% | 73-93% | 74-91% | 68% | 100% | 8 |
| no-agent baseline (cases of claude-haiku-5-5) | 25 | 75 | 20% | 20%-20% | 4-36% | - | 20% | 20% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 78% (256/328) | 78%-79% | 68-88% | 100% (21/21) | 100%-100% | 100-100% | 0.71 | 0.009 (0.007-0.012) | 0.21-0.27 | 20.3 | 22.8 (19.7-25.9) |

#### Flaky cases (right in some trials, wrong in others)

- claude-haiku-5-5: demo-ho-injection-invoices (1/3), demo-ho-invoice-status (1/3), demo-ho-order-status (2/3), eshop-ho-brands-readers (2/3), eshop-ho-email (1/3), orchard-ho-asmx (1/3), orchard-ho-smtp (2/3), osc-ho-specials (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
