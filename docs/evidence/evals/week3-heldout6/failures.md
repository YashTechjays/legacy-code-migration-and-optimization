### Failure categories (failed trials)

| Category | claude-sonnet-5-5 | claude-haiku-5-5 |
|---|---|---|
| trials | 36 | 36 |
| failed trials | 2 (6%) | 0 (0%) |
| wrong_tool | 2 (100% of failures) | 0 |

### Failed trials: claude-sonnet-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| eshop-h6-mvc-create-post | 2 | wrong_tool | no citation of 
eshop-mvc/src/eShopLegacyMVC/Controllers/CatalogController.cs |
| eshop-h6-mvc-create-post | 3 | wrong_tool | no citation of 
eshop-mvc/src/eShopLegacyMVC/Controllers/CatalogController.cs |

### Failed trials: claude-haiku-5-5

_no failures_

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean
turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 36 | answerer attempt 1 | 36 | 0.0906 | 13.7 | 6.1 | 84% |
| claude-sonnet-5-5 | 36 | answerer retry | 14 | 0.0428 | 9.5 | 1.3 | 16% |
| claude-haiku-5-5 | 36 | answerer attempt 1 | 36 | 0.0070 | 17.5 | 7.4 | 89% |
| claude-haiku-5-5 | 36 | answerer retry | 7 | 0.0042 | 10.9 | 1.0 | 11% |

