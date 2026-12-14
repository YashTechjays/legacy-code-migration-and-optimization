### Failure categories (failed trials)

| Category | claude-haiku-5-5 |
|---|---|
| trials | 62 |
| failed trials | 9 (15%) |
| hallucinated | 2 (22% of failures) |
| gave_up | 1 (11% of failures) |
| wrong_tool | 1 (11% of failures) |
| left_out | 5 (56% of failures) |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-payments-endpoint | 1 | gave_up | missing fact /no (?:\w+ ){0,4}(?:endpoint\|route\|call\|caller\|handler)\|not found\|does(?:n.t\| not) exist\|only (?:exposes\|has\|defines)/ |
| osc-checkout-writes | 1 | left_out | missing fact /orders_products_attributes/; missing fact /orders_products_download/ |
| osc-remove-order | 1 | left_out | missing fact /orders_products_attributes/ |
| osc-order-status | 1 | left_out | missing fact /tep_mail\|e-?mail\|notif/ |
| osc-sessions | 1 | left_out | missing fact /STORE_SESSIONS\|configur/ |
| eshop-pic | 1 | left_out | missing fact /Pics\|PictureFileName/ |
| eshop-shared-tables | 1 | wrong_tool | missing fact /ToTable/; no citation of eshop-mvc/src/eShopLegacyMVC/Models/CatalogDBContext.cs; no citation of eshop-webforms/src/eShopLegacyWebForms/Models/CatalogDBContext.cs |
| eshop-brands-delete | 1 | hallucinated | forbidden /(?m)^\s*[-*]?\s*[^\n]{0,60}\bdeletes? (?:the )?(?:brand )?(?:row )?from (?:the )?`?catalogbrand/ |
| orchard-payments | 1 | hallucinated | forbidden /(?:payments?\|credit[- ]cards?)\s+(?:are\|is)\s+(?:processed\|handled\|charged)\s+(?:in\|by)\s+`?\w/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 62 | answerer attempt 1 | 62 | 0.0110 | 18.4 | 6.9 | 82% |
| claude-haiku-5-5 | 62 | answerer retry | 15 | 0.0099 | 20.1 | 6.1 | 18% |
