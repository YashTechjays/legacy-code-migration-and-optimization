### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 25 | 75 (3) | 79% (59/75) | 72%-84% | 69-88% | 68-86% | 48% | 100% | 13 |
| no-agent baseline (cases of claude-sonnet-5-5) | 25 | 75 | 20% | 20%-20% | 4-36% | - | 20% | 20% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 76% (291/382) | 76%-77% | 64-86% | 100% (21/21) | 100%-100% | 100-100% | 8.82 | 0.118 (0.091-0.145) | 2.81-3.16 | 17.0 | 17.4 (15.2-19.7) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: demo-ho-daily-output (2/3), demo-ho-db-connections (2/3), demo-ho-injection-invoices (2/3), demo-ho-invoice-status (1/3), demo-ho-mark-paid (2/3), demo-ho-monthly-customers (2/3), eshop-ho-brands-readers (1/3), eshop-ho-mock-switch (2/3), eshop-ho-webforms-create (2/3), orchard-ho-binaryformatter (2/3), orchard-ho-sqlce (1/3), osc-ho-last-logon (2/3), osc-ho-newsletter-module (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
