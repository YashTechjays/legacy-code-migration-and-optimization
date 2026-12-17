### Failure categories (failed trials)

| Category | claude-sonnet-5-5 | claude-haiku-5-5 |
|---|---|---|
| trials | 36 | 36 |
| failed trials | 0 (0%) | 1 (3%) |
| left_out | 0 | 1 (100% of failures) |

### Failed trials: claude-sonnet-5-5

_no failures_

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| osc-h5-review-delete | 1 | left_out | missing fact /reviews_description/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 36 | answerer attempt 1 | 36 | 0.0665 | 11.6 | 5.6 | 70% |
| claude-sonnet-5-5 | 36 | answerer retry | 14 | 0.0723 | 11.2 | 4.2 | 30% |
| claude-haiku-5-5 | 36 | answerer attempt 1 | 36 | 0.0062 | 13.6 | 6.3 | 95% |
| claude-haiku-5-5 | 36 | answerer retry | 3 | 0.0035 | 12.3 | 3.0 | 5% |
