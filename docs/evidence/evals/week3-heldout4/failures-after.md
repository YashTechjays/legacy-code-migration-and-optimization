### Failure categories (failed trials)

| Category | claude-sonnet-5-5 | claude-haiku-5-5 |
|---|---|---|
| trials | 48 | 48 |
| failed trials | 0 (0%) | 1 (2%) |
| left_out | 0 | 1 (100% of failures) |

### Failed trials: claude-sonnet-5-5

_no failures_

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| eshop-h4-webforms-paging | 3 | left_out | missing fact /GetCatalogItemsPaginated/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 48 | answerer attempt 1 | 48 | 0.0878 | 13.0 | 5.3 | 70% |
| claude-sonnet-5-5 | 48 | answerer retry | 21 | 0.0878 | 12.7 | 4.2 | 30% |
| claude-haiku-5-5 | 48 | answerer attempt 1 | 48 | 0.0074 | 16.8 | 6.0 | 89% |
| claude-haiku-5-5 | 48 | answerer retry | 7 | 0.0064 | 17.9 | 4.6 | 11% |
