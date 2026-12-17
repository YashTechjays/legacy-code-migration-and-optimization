### Failure categories (failed trials)

| Category | claude-sonnet-5-5 | claude-haiku-5-5 |
|---|---|---|
| trials | 48 | 48 |
| failed trials | 1 (2%) | 5 (10%) |
| left_out | 1 (100% of failures) | 5 (100% of failures) |

### Failed trials: claude-sonnet-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| eshop-h4-webforms-edit-save | 1 | left_out | missing fact /RouteData\|route/ |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| osc-h4-language-delete | 1 | left_out | missing fact /products_options_values/; missing fact /manufacturers_info/; missing fact /orders_status/; missing fact /products_options(?!_values)/ |
| osc-h4-language-delete | 2 | left_out | missing fact /products_options_values/; missing fact /manufacturers_info/; missing fact /orders_status/; missing fact /products_options(?!_values)/ |
| eshop-h4-webforms-edit-save | 2 | left_out | missing fact /RouteData\|route/ |
| demo-h4-daily-job-schedule | 3 | left_out | missing fact /INTERVAL 1 DAY\|1 day\|one day\|yesterday\|24 hours\|last day/ |
| osc-h4-account-edit | 3 | left_out | missing fact /entry_firstname\|entry_lastname\|first ?name\|last ?name\|\bname\b/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 48 | answerer attempt 1 | 48 | 0.1647 | 16.3 | 7.4 | 72% |
| claude-sonnet-5-5 | 48 | answerer retry | 21 | 0.1450 | 13.9 | 5.0 | 28% |
| claude-haiku-5-5 | 48 | answerer attempt 1 | 48 | 0.0113 | 20.1 | 8.1 | 91% |
| claude-haiku-5-5 | 48 | answerer retry | 6 | 0.0087 | 17.9 | 5.3 | 9% |
