### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 16 | 48 (3) | 96% (46/48) | 94%-100% | 88-100% | 86-99% | 94% | 100% | 1 |
| claude-sonnet-5-5 | 16 | 48 (3) | 100% (48/48) | 100%-100% | 100-100% | 93-100% | 100% | 100% | 0 |
| claude-haiku-5-5 | 16 | 48 (3) | 94% (45/48) | 88%-100% | 83-100% | 83-98% | 88% | 100% | 2 |
| gpt-6.2-sol | 16 | 48 (3) | 94% (45/48) | 94%-94% | 81-100% | 83-98% | 94% | 94% | 0 |
| no-agent baseline (cases of claude-opus-5-5) | 16 | 48 | 38% | 38%-38% | 19-62% | - | 38% | 38% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 82% (149/181) | 81%-84% | 72-91% | n/a | n/a | n/a | 11.08 | 0.231 (0.152-0.331) | 2.94-4.66 | 14.6 | 18.6 (14.8-23.1) |
| claude-sonnet-5-5 | 78% (138/178) | 71%-84% | 66-90% | n/a | n/a | n/a | 5.06 | 0.105 (0.070-0.146) | 1.48-1.96 | 11.4 | 14.2 (11.3-17.4) |
| claude-haiku-5-5 | 86% (146/170) | 85%-87% | 78-94% | n/a | n/a | n/a | 0.43 | 0.009 (0.006-0.013) | 0.13-0.15 | 16.4 | 18.9 (15.3-23.4) |
| gpt-6.2-sol | 97% (105/108) | 97%-97% | 93-100% | n/a | n/a | n/a | 3.79 | 0.079 (0.043-0.127) | 0.96-1.60 | 19.2 | 24.4 (17.5-32.9) |

#### Flaky cases (right in some trials, wrong in others)

- claude-opus-5-5: eshop-h2-mvc-edit-post (1/3)
- claude-sonnet-5-5: none
- claude-haiku-5-5: eshop-h2-webforms-routes (1/3), osc-h2-manufacturer-clicks (2/3)
- gpt-6.2-sol: none
- no-agent baseline: none (deterministic, so any entry here is a bug)

### Like for like: the 16 cases every model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 16 | 48 (3) | 96% (46/48) | 94%-100% | 88-100% | 86-99% | 94% | 100% | 1 |
| claude-sonnet-5-5 | 16 | 48 (3) | 100% (48/48) | 100%-100% | 100-100% | 93-100% | 100% | 100% | 0 |
| claude-haiku-5-5 | 16 | 48 (3) | 94% (45/48) | 88%-100% | 83-100% | 83-98% | 88% | 100% | 2 |
| gpt-6.2-sol | 16 | 48 (3) | 94% (45/48) | 94%-94% | 81-100% | 83-98% | 94% | 94% | 0 |
| no-agent baseline (cases of claude-opus-5-5) | 16 | 48 | 38% | 38%-38% | 19-62% | - | 38% | 38% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 82% (149/181) | 81%-84% | 72-91% | n/a | n/a | n/a | 11.08 | 0.231 (0.152-0.331) | 2.94-4.66 | 14.6 | 18.6 (14.8-23.1) |
| claude-sonnet-5-5 | 78% (138/178) | 71%-84% | 66-90% | n/a | n/a | n/a | 5.06 | 0.105 (0.070-0.146) | 1.48-1.96 | 11.4 | 14.2 (11.3-17.4) |
| claude-haiku-5-5 | 86% (146/170) | 85%-87% | 78-94% | n/a | n/a | n/a | 0.43 | 0.009 (0.006-0.013) | 0.13-0.15 | 16.4 | 18.9 (15.3-23.4) |
| gpt-6.2-sol | 97% (105/108) | 97%-97% | 93-100% | n/a | n/a | n/a | 3.79 | 0.079 (0.043-0.127) | 0.96-1.60 | 19.2 | 24.4 (17.5-32.9) |

#### Flaky cases (right in some trials, wrong in others)

- claude-opus-5-5: eshop-h2-mvc-edit-post (1/3)
- claude-sonnet-5-5: none
- claude-haiku-5-5: eshop-h2-webforms-routes (1/3), osc-h2-manufacturer-clicks (2/3)
- gpt-6.2-sol: none
- no-agent baseline: none (deterministic, so any entry here is a bug)
