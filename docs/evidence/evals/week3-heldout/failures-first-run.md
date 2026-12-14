### Failure categories (failed trials)

| Category | claude-opus-5-5 | gemini:gemini-3.8-flash | claude-haiku-5-5 | claude-sonnet-5-5 |
|---|---|---|---|---|
| trials | 75 | 75 | 75 | 75 |
| failed trials | 0 (0%) | 0 (0%) | 7 (9%) | 17 (23%) |
| hallucinated | 0 | 0 | 1 (14% of failures) | 0 |
| uncited_claim | 0 | 0 | 3 (43% of failures) | 16 (94% of failures) |
| gave_up | 0 | 0 | 2 (29% of failures) | 1 (6% of failures) |
| left_out | 0 | 0 | 1 (14% of failures) | 0 |

### Failed trials: claude-opus-5-5

_no failures_

### Failed trials: gemini:gemini-3.8-flash

_no failures_

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| osc-ho-newsletter-module | 1 | left_out | missing fact /newsletters?\W{0,3}(?:table\|row\|record)\|\bmodule\b\W{0,3}(?:column\|field)\|database\|stored\|run ?time/ |
| demo-ho-order-status | 2 | hallucinated | citation check rejected the answer |
| demo-ho-injection-invoices | 2 | gave_up | missing fact /create_invoice/ |
| osc-ho-newsletter-module | 2 | uncited_claim | citation check rejected the answer |
| demo-ho-billing-password | 3 | uncited_claim | citation check rejected the answer |
| demo-ho-injection-invoices | 3 | gave_up | missing fact /create_invoice/ |
| eshop-ho-email | 3 | uncited_claim | citation check rejected the answer |

### Failed trials: claude-sonnet-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-ho-injection-invoices | 1 | uncited_claim | citation check rejected the answer |
| demo-ho-monthly-customers | 1 | uncited_claim | citation check rejected the answer |
| osc-ho-newsletter-module | 1 | uncited_claim | citation check rejected the answer |
| osc-ho-last-logon | 1 | uncited_claim | citation check rejected the answer |
| eshop-ho-brands-readers | 1 | uncited_claim | citation check rejected the answer |
| eshop-ho-webforms-create | 1 | uncited_claim | citation check rejected the answer |
| orchard-ho-sqlce | 1 | uncited_claim | citation check rejected the answer |
| demo-ho-daily-output | 2 | gave_up | missing fact //var/reports\|revenue-/ |
| demo-ho-injection-invoices | 2 | uncited_claim | citation check rejected the answer |
| osc-ho-product-notifications | 2 | uncited_claim | citation check rejected the answer |
| osc-ho-newsletter-module | 2 | uncited_claim | citation check rejected the answer |
| eshop-ho-mock-switch | 2 | uncited_claim | citation check rejected the answer |
| orchard-ho-smtp | 2 | uncited_claim | citation check rejected the answer |
| demo-ho-db-connections | 3 | uncited_claim | citation check rejected the answer |
| osc-ho-product-notifications | 3 | uncited_claim | citation check rejected the answer |
| osc-ho-last-logon | 3 | uncited_claim | citation check rejected the answer |
| eshop-ho-mock-switch | 3 | uncited_claim | citation check rejected the answer |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-opus-5-5 | 75 | answerer attempt 1 | 75 | 0.1819 | 18.1 | 6.3 | 82% |
| claude-opus-5-5 | 75 | answerer retry | 18 | 0.1672 | 15.5 | 3.1 | 18% |
| gemini:gemini-3.8-flash | 75 | answerer attempt 1 | 75 | 0.0826 | 43.0 | 9.8 | 96% |
| gemini:gemini-3.8-flash | 75 | answerer retry | 7 | 0.0343 | 57.1 | 9.4 | 4% |
| claude-haiku-5-5 | 75 | answerer attempt 1 | 75 | 0.0067 | 16.0 | 6.6 | 75% |
| claude-haiku-5-5 | 75 | answerer retry | 23 | 0.0073 | 16.7 | 6.0 | 25% |
| claude-sonnet-5-5 | 75 | answerer attempt 1 | 75 | 0.0762 | 11.7 | 5.8 | 60% |
| claude-sonnet-5-5 | 75 | answerer retry | 44 | 0.0874 | 11.1 | 4.0 | 40% |
