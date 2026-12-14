### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 25 | 75 (3) | 100% (75/75) | 100%-100% | 100-100% | 95-100% | 100% | 100% | 0 |
| gemini:gemini-3.8-flash | 25 | 75 (3) | 100% (75/75) | 100%-100% | 100-100% | 95-100% | 100% | 100% | 0 |
| claude-haiku-5-5 | 25 | 75 (3) | 91% (68/75) | 88%-96% | 81-97% | 82-95% | 80% | 100% | 5 |
| claude-sonnet-5-5 | 25 | 75 (3) | 77% (58/75) | 72%-84% | 67-87% | 67-85% | 52% | 100% | 12 |
| no-agent baseline (cases of claude-opus-5-5) | 25 | 75 | 20% | 20%-20% | 4-36% | - | 20% | 20% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 76% (331/437) | 74%-78% | 65-85% | 100% (21/21) | 100%-100% | 100-100% | 16.65 | 0.222 (0.176-0.270) | 4.94-6.75 | 20.9 | 22.0 (19.0-25.2) |
| gemini:gemini-3.8-flash | 91% (197/217) | 87%-96% | 83-98% | 100% (21/21) | 100%-100% | 100-100% | 6.44 | 0.086 (0.057-0.119) | 1.96-2.50 | 44.7 | 48.4 (41.7-55.6) |
| claude-haiku-5-5 | 79% (242/305) | 77%-82% | 69-90% | 100% (21/21) | 100%-100% | 100-100% | 0.67 | 0.009 (0.007-0.011) | 0.21-0.25 | 20.4 | 21.2 (18.3-24.2) |
| claude-sonnet-5-5 | 78% (296/381) | 76%-79% | 66-88% | 100% (21/21) | 100%-100% | 100-100% | 9.56 | 0.127 (0.095-0.164) | 2.92-3.62 | 19.2 | 18.4 (15.9-20.8) |

#### Flaky cases (right in some trials, wrong in others)

- claude-opus-5-5: none
- gemini:gemini-3.8-flash: none
- claude-haiku-5-5: demo-ho-billing-password (2/3), demo-ho-injection-invoices (1/3), demo-ho-order-status (2/3), eshop-ho-email (2/3), osc-ho-newsletter-module (1/3)
- claude-sonnet-5-5: demo-ho-daily-output (2/3), demo-ho-db-connections (2/3), demo-ho-injection-invoices (1/3), demo-ho-monthly-customers (2/3), eshop-ho-brands-readers (2/3), eshop-ho-mock-switch (1/3), eshop-ho-webforms-create (2/3), orchard-ho-smtp (2/3), orchard-ho-sqlce (2/3), osc-ho-last-logon (1/3), osc-ho-newsletter-module (1/3), osc-ho-product-notifications (1/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
