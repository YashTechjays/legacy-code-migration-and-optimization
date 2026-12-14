### Failure categories (failed trials)

| Category | claude-sonnet-5-5 | claude-haiku-5-5 |
|---|---|---|
| trials | 75 | 75 |
| failed trials | 16 (21%) | 12 (16%) |
| hallucinated | 1 (6% of failures) | 1 (8% of failures) |
| uncited_claim | 14 (88% of failures) | 5 (42% of failures) |
| gave_up | 1 (6% of failures) | 4 (33% of failures) |
| unclassified | 0 | 2 (17% of failures) |

### Failed trials: claude-sonnet-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-ho-invoice-status | 1 | hallucinated | citation check rejected the answer |
| demo-ho-db-connections | 1 | uncited_claim | citation check rejected the answer |
| demo-ho-daily-output | 1 | uncited_claim | citation check rejected the answer |
| demo-ho-injection-invoices | 1 | gave_up | missing fact /create_invoice/ |
| osc-ho-newsletter-module | 1 | uncited_claim | citation check rejected the answer |
| eshop-ho-brands-readers | 1 | uncited_claim | citation check rejected the answer |
| orchard-ho-binaryformatter | 1 | uncited_claim | citation check rejected the answer |
| demo-ho-invoice-status | 2 | uncited_claim | citation check rejected the answer |
| demo-ho-mark-paid | 2 | uncited_claim | citation check rejected the answer |
| osc-ho-last-logon | 2 | uncited_claim | citation check rejected the answer |
| eshop-ho-mock-switch | 2 | uncited_claim | citation check rejected the answer |
| orchard-ho-sqlce | 2 | uncited_claim | citation check rejected the answer |
| demo-ho-monthly-customers | 3 | uncited_claim | citation check rejected the answer |
| eshop-ho-brands-readers | 3 | uncited_claim | citation check rejected the answer |
| eshop-ho-webforms-create | 3 | uncited_claim | citation check rejected the answer |
| orchard-ho-sqlce | 3 | uncited_claim | citation check rejected the answer |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-ho-invoice-status | 1 | gave_up | missing fact /\borders\b/ |
| demo-ho-injection-invoices | 1 | gave_up | missing fact /create_invoice/ |
| eshop-ho-brands-readers | 1 | uncited_claim | citation check rejected the answer |
| eshop-ho-email | 1 | unclassified | citation check rejected the answer |
| demo-ho-order-status | 2 | hallucinated | citation check rejected the answer |
| demo-ho-injection-invoices | 2 | gave_up | missing fact /create_invoice/ |
| osc-ho-specials | 2 | uncited_claim | citation check rejected the answer |
| eshop-ho-email | 2 | unclassified | citation check rejected the answer |
| orchard-ho-asmx | 2 | uncited_claim | citation check rejected the answer |
| demo-ho-invoice-status | 3 | gave_up | missing fact /\borders\b/ |
| orchard-ho-smtp | 3 | uncited_claim | citation check rejected the answer |
| orchard-ho-asmx | 3 | uncited_claim | citation check rejected the answer |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 75 | answerer attempt 1 | 75 | 0.0766 | 11.9 | 5.7 | 65% |
| claude-sonnet-5-5 | 75 | answerer retry | 37 | 0.0832 | 10.9 | 4.1 | 35% |
| claude-haiku-5-5 | 75 | answerer attempt 1 | 75 | 0.0067 | 16.0 | 6.6 | 71% |
| claude-haiku-5-5 | 75 | answerer retry | 27 | 0.0077 | 18.5 | 6.4 | 29% |
