### Failure categories (failed trials)

| Category | claude-haiku-5-5 | claude-sonnet-5-5 | claude-opus-5-5 |
|---|---|---|---|
| trials | 48 | 48 | 48 |
| failed trials | 3 (6%) | 0 (0%) | 2 (4%) |
| gave_up | 1 (33% of failures) | 0 | 0 |
| left_out | 2 (67% of failures) | 0 | 2 (100% of failures) |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| osc-h2-manufacturer-clicks | 2 | gave_up | missing fact /redirect\.php/; missing fact /manufacturers_info\|url_clicked/; no citation of storefront/redirect.php |
| eshop-h2-webforms-routes | 2 | left_out | missing fact /Catalog/Delete/ |
| eshop-h2-webforms-routes | 3 | left_out | missing fact /Catalog/Edit/; missing fact /Catalog/Delete/ |

### Failed trials: claude-sonnet-5-5

_no failures_

### Failed trials: claude-opus-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| eshop-h2-mvc-edit-post | 1 | left_out | missing fact /\bIndex\b\|redirect/ |
| eshop-h2-mvc-edit-post | 2 | left_out | missing fact /\bIndex\b\|redirect/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 48 | answerer attempt 1 | 48 | 0.0073 | 15.4 | 7.1 | 81% |
| claude-haiku-5-5 | 48 | answerer retry | 9 | 0.0092 | 18.3 | 7.1 | 19% |
| claude-sonnet-5-5 | 48 | answerer attempt 1 | 48 | 0.0761 | 10.9 | 6.0 | 72% |
| claude-sonnet-5-5 | 48 | answerer retry | 15 | 0.0941 | 10.2 | 4.1 | 28% |
| claude-opus-5-5 | 48 | answerer attempt 1 | 48 | 0.1895 | 15.4 | 6.1 | 82% |
| claude-opus-5-5 | 48 | answerer retry | 11 | 0.1805 | 13.4 | 4.1 | 18% |
