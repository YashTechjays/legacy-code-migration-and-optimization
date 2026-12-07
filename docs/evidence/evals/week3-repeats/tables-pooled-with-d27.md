### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 38 | 86 (1-4) | 92% (79/86) | 89%-89% | 83-99% | 84-96% | 87% | 92% | 2 |
| claude-sonnet-5-5 | 38 | 114 (3) | 66% (75/114) | 61%-74% | 54-77% | 57-74% | 45% | 82% | 14 |
| no-agent baseline (cases of claude-opus-5-5) | 38 | 86 | 14% | 16%-16% | 3-29% | - | 16% | 16% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 76% (424/556) | 69%-78% | 66-85% | 100% (28/28) | 100%-100% | 100-100% | 22.31 | 0.260 (0.196-0.326) | 2.58-11.74 | 24.8 | 27.4 (23.7-31.1) |
| claude-sonnet-5-5 | 79% (567/715) | 77%-82% | 70-86% | 100% (57/57) | 100%-100% | 100-100% | 14.80 | 0.130 (0.101-0.162) | 3.98-5.52 | 18.4 | 20.3 (17.6-22.9) |

#### Flaky cases (right in some trials, wrong in others)

- claude-opus-5-5: eshop-stock (3/4), osc-shipping-quote (1/4)
- claude-sonnet-5-5: demo-http-links (2/3), demo-orders (2/3), demo-refunds (2/3), eshop-catalog (2/3), eshop-ids (2/3), eshop-optimize (1/3), eshop-pic (1/3), eshop-secret (2/3), orchard-remoting (1/3), orchard-wcf (2/3), osc-configuration (2/3), osc-injection (1/3), osc-loyalty (2/3), osc-orders (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)

### Like for like: the 38 cases every model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 38 | 86 (1-4) | 92% (79/86) | 89%-89% | 83-99% | 84-96% | 87% | 92% | 2 |
| claude-sonnet-5-5 | 38 | 114 (3) | 66% (75/114) | 61%-74% | 54-77% | 57-74% | 45% | 82% | 14 |
| no-agent baseline (cases of claude-opus-5-5) | 38 | 86 | 14% | 16%-16% | 3-29% | - | 16% | 16% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 76% (424/556) | 69%-78% | 66-85% | 100% (28/28) | 100%-100% | 100-100% | 22.31 | 0.260 (0.196-0.326) | 2.58-11.74 | 24.8 | 27.4 (23.7-31.1) |
| claude-sonnet-5-5 | 79% (567/715) | 77%-82% | 70-86% | 100% (57/57) | 100%-100% | 100-100% | 14.80 | 0.130 (0.101-0.162) | 3.98-5.52 | 18.4 | 20.3 (17.6-22.9) |

#### Flaky cases (right in some trials, wrong in others)

- claude-opus-5-5: eshop-stock (3/4), osc-shipping-quote (1/4)
- claude-sonnet-5-5: demo-http-links (2/3), demo-orders (2/3), demo-refunds (2/3), eshop-catalog (2/3), eshop-ids (2/3), eshop-optimize (1/3), eshop-pic (1/3), eshop-secret (2/3), orchard-remoting (1/3), orchard-wcf (2/3), osc-configuration (2/3), osc-injection (1/3), osc-loyalty (2/3), osc-orders (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
