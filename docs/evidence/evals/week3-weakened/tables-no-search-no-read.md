### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 16 | 48 (3) | 33% (16/48) | 31%-38% | 12-58% | 22-47% | 31% | 38% | 1 |
| no-agent baseline (cases of claude-haiku-5-5) | 16 | 48 | 19% | 19%-19% | 0-44% | - | 19% | 19% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 88% (80/91) | 84%-93% | 81-96% | n/a | n/a | n/a | 0.33 | 0.007 (0.005-0.008) | 0.10-0.13 | 22.0 | 23.2 (21.2-25.2) |

#### Flaky cases (right in some trials, wrong in others)

- claude-haiku-5-5: osc-h4-language-delete (1/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
