### Failure categories (failed trials)

| Category | gpt-6.2-sol |
|---|---|
| trials | 122 |
| failed trials | 7 (6%) |
| left_out | 7 (100% of failures) |

### Failed trials: gpt-6.2-sol

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| eshop-h2-mvc-edit-post | 1 | left_out | no citation of eshop-mvc/src/eShopLegacyMVC/Controllers/CatalogController.cs |
| eshop-h2-mvc-edit-post | 2 | left_out | no citation of eshop-mvc/src/eShopLegacyMVC/Controllers/CatalogController.cs |
| eshop-h2-mvc-edit-post | 3 | left_out | no citation of eshop-mvc/src/eShopLegacyMVC/Controllers/CatalogController.cs |
| demo-ho-daily-output | 1 | left_out | missing fact /\b(?:no\|not\|never\|none)\b[^\n]{0,50}(?:writ\|insert\|updat\|table)\|only reads\|read[- ]only\|reads? only/ |
| demo-ho-invoice-status | 2 | left_out | missing fact /\borders\b/ |
| demo-ho-daily-output | 2 | left_out | missing fact /\b(?:no\|not\|never\|none)\b[^\n]{0,50}(?:writ\|insert\|updat\|table)\|only reads\|read[- ]only\|reads? only/ |
| demo-ho-daily-output | 3 | left_out | missing fact /\b(?:no\|not\|never\|none)\b[^\n]{0,50}(?:writ\|insert\|updat\|table)\|only reads\|read[- ]only\|reads? only/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| gpt-6.2-sol | 122 | answerer attempt 1 | 122 | 0.0816 | 23.2 | 5.0 | 100% |

### Pooled files

These files have the same model name and are counted together. Pass them one at a time to compare them.

- gpt-6.2-sol: after-gpt-6-2-sol-3x16.json + gpt-6.2-sol-3x25-capped.json + gpt-6.2-sol-rest-1x18.json
