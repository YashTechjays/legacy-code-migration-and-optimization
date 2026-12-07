### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 38 | 76 (2) | 67% (51/76) | 61%-74% | 54-79% | 56-77% | 55% | 79% | 9 |
| claude-opus-5-5 | 16 | 48 (3) | 94% (45/48) | 88%-100% | 83-100% | 83-98% | 88% | 100% | 2 |
| no-agent baseline (cases of claude-sonnet-5-5) | 38 | 76 | 16% | 16%-16% | 5-29% | - | 16% | 16% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 81% (391/485) | 79%-82% | 71-88% | 100% (38/38) | 100%-100% | 100-100% | 9.28 | 0.122 (0.096-0.150) | 3.98-5.30 | 19.7 | 21.4 (18.5-24.3) |
| claude-opus-5-5 | 75% (176/234) | 69%-78% | 61-89% | 100% (9/9) | 100%-100% | 100-100% | 10.57 | 0.220 (0.152-0.299) | 2.58-4.48 | 26.2 | 28.2 (23.6-33.0) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: demo-orders (1/2), demo-refunds (1/2), eshop-ids (1/2), eshop-pic (1/2), eshop-secret (1/2), orchard-remoting (1/2), orchard-wcf (1/2), osc-configuration (1/2), osc-injection (1/2)
- claude-opus-5-5: eshop-stock (2/3), osc-shipping-quote (1/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)

### Like for like: the 16 cases every model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 16 | 32 (2) | 66% (21/32) | 56%-75% | 44-84% | 48-80% | 56% | 75% | 3 |
| claude-opus-5-5 | 16 | 48 (3) | 94% (45/48) | 88%-100% | 83-100% | 83-98% | 88% | 100% | 2 |
| no-agent baseline (cases of claude-sonnet-5-5) | 16 | 32 | 12% | 12%-12% | 0-31% | - | 12% | 12% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 83% (106/127) | 82%-85% | 73-93% | 100% (6/6) | 100%-100% | 100-100% | 3.64 | 0.114 (0.080-0.149) | 1.61-2.02 | 21.4 | 21.4 (16.9-26.0) |
| claude-opus-5-5 | 75% (176/234) | 69%-78% | 61-89% | 100% (9/9) | 100%-100% | 100-100% | 10.57 | 0.220 (0.152-0.299) | 2.58-4.48 | 26.2 | 28.2 (23.6-33.0) |

#### Flaky cases (right in some trials, wrong in others)

- claude-sonnet-5-5: eshop-pic (1/2), orchard-remoting (1/2), osc-injection (1/2)
- claude-opus-5-5: eshop-stock (2/3), osc-shipping-quote (1/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
