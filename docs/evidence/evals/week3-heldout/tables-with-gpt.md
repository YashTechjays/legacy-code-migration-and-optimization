### All trials each model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 25 | 75 (3) | 100% (75/75) | 100%-100% | 100-100% | 95-100% | 100% | 100% | 0 |
| gemini:gemini-3.8-flash | 25 | 75 (3) | 100% (75/75) | 100%-100% | 100-100% | 95-100% | 100% | 100% | 0 |
| claude-sonnet-5-5 | 25 | 75 (3) | 99% (74/75) | 96%-100% | 96-100% | 93-100% | 96% | 100% | 1 |
| gpt-6.2-sol | 25 | 74 (2-3) | 95% (70/74) | 92%-96% | 85-100% | 87-98% | 92% | 96% | 1 |
| no-agent baseline (cases of claude-opus-5-5) | 25 | 75 | 20% | 20%-20% | 4-36% | - | 20% | 20% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 76% (331/437) | 74%-78% | 65-85% | 100% (21/21) | 100%-100% | 100-100% | 16.65 | 0.222 (0.176-0.270) | 4.94-6.75 | 20.9 | 22.0 (19.0-25.2) |
| gemini:gemini-3.8-flash | 91% (197/217) | 87%-96% | 83-98% | 100% (21/21) | 100%-100% | 100-100% | 6.44 | 0.086 (0.057-0.119) | 1.96-2.50 | 44.7 | 48.4 (41.7-55.6) |
| claude-sonnet-5-5 | 76% (308/404) | 76%-77% | 65-86% | 100% (21/21) | 100%-100% | 100-100% | 7.60 | 0.101 (0.079-0.124) | 2.40-2.73 | 15.0 | 17.1 (14.9-19.3) |
| gpt-6.2-sol | 88% (211/240) | 87%-89% | 77-100% | 100% (21/21) | 100%-100% | 100-100% | 6.17 | 0.083 (0.054-0.116) | 1.82-2.22 | 21.4 | 22.8 (19.2-26.6) |

#### Flaky cases (right in some trials, wrong in others)

- claude-opus-5-5: none
- gemini:gemini-3.8-flash: none
- claude-sonnet-5-5: demo-ho-injection-invoices (2/3)
- gpt-6.2-sol: demo-ho-invoice-status (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)

### Like for like: the 25 cases every model ran

#### Accuracy

| Model | Cases | Trials (k) | Accuracy mean | Per-pass min-max | 95% CI (bootstrap over cases) | 95% CI (Wilson, pooled) | pass^k | pass@k | Flaky |
|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 25 | 75 (3) | 100% (75/75) | 100%-100% | 100-100% | 95-100% | 100% | 100% | 0 |
| gemini:gemini-3.8-flash | 25 | 75 (3) | 100% (75/75) | 100%-100% | 100-100% | 95-100% | 100% | 100% | 0 |
| claude-sonnet-5-5 | 25 | 75 (3) | 99% (74/75) | 96%-100% | 96-100% | 93-100% | 96% | 100% | 1 |
| gpt-6.2-sol | 25 | 74 (2-3) | 95% (70/74) | 92%-96% | 85-100% | 87-98% | 92% | 96% | 1 |
| no-agent baseline (cases of claude-opus-5-5) | 25 | 75 | 20% | 20%-20% | 4-36% | - | 20% | 20% | 0 |

#### Citation precision, link recall, cost, latency

| Model | Citation precision (pooled) | per pass | 95% CI | Link recall (pooled) | per pass | 95% CI | Cost total (USD) | Cost / trial (95% CI) | Pass total min-max | Latency median (s) | Latency mean (95% CI) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 76% (331/437) | 74%-78% | 65-85% | 100% (21/21) | 100%-100% | 100-100% | 16.65 | 0.222 (0.176-0.270) | 4.94-6.75 | 20.9 | 22.0 (19.0-25.2) |
| gemini:gemini-3.8-flash | 91% (197/217) | 87%-96% | 83-98% | 100% (21/21) | 100%-100% | 100-100% | 6.44 | 0.086 (0.057-0.119) | 1.96-2.50 | 44.7 | 48.4 (41.7-55.6) |
| claude-sonnet-5-5 | 76% (308/404) | 76%-77% | 65-86% | 100% (21/21) | 100%-100% | 100-100% | 7.60 | 0.101 (0.079-0.124) | 2.40-2.73 | 15.0 | 17.1 (14.9-19.3) |
| gpt-6.2-sol | 88% (211/240) | 87%-89% | 77-100% | 100% (21/21) | 100%-100% | 100-100% | 6.17 | 0.083 (0.054-0.116) | 1.82-2.22 | 21.4 | 22.8 (19.2-26.6) |

#### Flaky cases (right in some trials, wrong in others)

- claude-opus-5-5: none
- gemini:gemini-3.8-flash: none
- claude-sonnet-5-5: demo-ho-injection-invoices (2/3)
- gpt-6.2-sol: demo-ho-invoice-status (2/3)
- no-agent baseline: none (deterministic, so any entry here is a bug)
