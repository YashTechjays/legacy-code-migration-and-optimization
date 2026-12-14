### Failure categories (failed trials)

| Category | claude-sonnet-5-5 |
|---|---|
| trials | 75 |
| failed trials | 1 (1%) |
| gave_up | 1 (100% of failures) |

### Failed trials: claude-sonnet-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-ho-injection-invoices | 3 | gave_up | missing fact /create_invoice/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 75 | answerer attempt 1 | 75 | 0.0620 | 11.7 | 5.6 | 61% |
| claude-sonnet-5-5 | 75 | answerer retry | 35 | 0.0843 | 11.3 | 3.9 | 39% |
