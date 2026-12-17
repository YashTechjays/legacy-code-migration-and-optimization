### Failure categories (failed trials)

| Category | claude-haiku-5-5 |
|---|---|
| trials | 62 |
| failed trials | 4 (6%) |
| gave_up | 1 (25% of failures) |
| wrong_tool | 1 (25% of failures) |
| left_out | 2 (50% of failures) |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-payments-endpoint | 1 | gave_up | missing fact /no (?:\w+ ){0,4}(?:endpoint\|route\|call\|caller\|handler)\|not found\|does(?:n.t\| not) exist\|only (?:exposes\|has\|defines)/ |
| osc-sessions | 1 | left_out | missing fact /STORE_SESSIONS\|configur/ |
| osc-customer-delete | 1 | left_out | missing fact /address_book/; missing fact /customers_basket/ |
| eshop-shared-tables | 1 | wrong_tool | missing fact /ToTable/; no citation of eshop-mvc/src/eShopLegacyMVC/Models/CatalogDBContext.cs; no citation of eshop-webforms/src/eShopLegacyWebForms/Models/CatalogDBContext.cs |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 62 | answerer attempt 1 | 62 | 0.0072 | 20.6 | 6.3 | 78% |
| claude-haiku-5-5 | 62 | answerer retry | 12 | 0.0106 | 30.5 | 6.8 | 22% |
