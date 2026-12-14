### Failure categories (failed trials)

| Category | claude-haiku-5-5 |
|---|---|
| trials | 75 |
| failed trials | 9 (12%) |
| hallucinated | 3 (33% of failures) |
| gave_up | 3 (33% of failures) |
| unclassified | 3 (33% of failures) |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| eshop-ho-email | 1 | unclassified | citation check rejected the answer |
| demo-ho-invoice-status | 2 | hallucinated | missing fact /\borders\b/; citation check rejected the answer |
| demo-ho-order-status | 2 | hallucinated | citation check rejected the answer |
| demo-ho-injection-invoices | 2 | gave_up | missing fact /create_invoice/ |
| osc-ho-product-notifications | 2 | gave_up | missing fact /products_notifications/ |
| eshop-ho-email | 2 | unclassified | citation check rejected the answer |
| demo-ho-order-status | 3 | hallucinated | citation check rejected the answer |
| demo-ho-injection-invoices | 3 | gave_up | missing fact /create_invoice/ |
| eshop-ho-email | 3 | unclassified | citation check rejected the answer |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 75 | answerer attempt 1 | 75 | 0.0067 | 16.6 | 7.0 | 72% |
| claude-haiku-5-5 | 75 | answerer retry | 28 | 0.0070 | 16.5 | 5.6 | 28% |
