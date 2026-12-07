## All cases each model ran

### Overall

| Run | Accuracy | Citation precision | Cross-repo link recall | Cost (USD, API-eq.) | Cost / case | Latency median (s) | Latency mean (s) | Latency max (s) |
|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 37/62 (60%) | 76% (255/336) | 100% (25/25) | 10.19 | 0.164 | 18.0 | 19.7 | 46.5 |
| claude-opus-5-5 | 34/38 (90%) | 77% (248/322) | 100% (19/19) | 11.74 | 0.309 | 23.5 | 26.3 | 64.7 |
| no-agent baseline | 8/62 (13%) | 35% (1014/2909) | 84% (21/25) | 0 | 0 | - | - | - |

### By tag

| Tag | cases | claude-sonnet-5-5 acc. | claude-sonnet-5-5 prec. | claude-sonnet-5-5 links | claude-opus-5-5 acc. | claude-opus-5-5 prec. | claude-opus-5-5 links | baseline acc. |
|---|---|---|---|---|---|---|---|---|
| cross-repo | 17 | 11/17 | 78% (118/152) | 100% (25/25) | 10/12 | 72% (103/143) | 100% (19/19) | 3/17 |
| guardrail | 5 | 3/5 | 71% (12/17) | n/a | 5/5 | 78% (14/18) | n/a | 0/5 |
| negative | 13 | 9/13 | 68% (21/31) | 100% (2/2) | 4/5 | 55% (12/22) | n/a | 0/13 |
| optimize | 5 | 5/5 | 70% (19/27) | n/a | 3/3 | 59% (13/22) | n/a | 0/5 |
| real | 39 | 17/39 | 77% (185/240) | 100% (13/13) | 20/23 | 80% (203/253) | 100% (13/13) | 4/39 |
| trace | 17 | 10/17 | 77% (74/96) | 100% (3/3) | 9/9 | 86% (94/110) | 100% (1/1) | 4/17 |
| unknown | 13 | 6/13 | 84% (48/57) | 100% (1/1) | 8/9 | 92% (43/47) | 100% (1/1) | 0/13 |

### By project

| Project | cases | claude-sonnet-5-5 acc. | claude-sonnet-5-5 prec. | claude-sonnet-5-5 links | claude-opus-5-5 acc. | claude-opus-5-5 prec. | claude-opus-5-5 links | baseline acc. |
|---|---|---|---|---|---|---|---|---|
| demo | 23 | 20/23 | 73% (70/96) | 100% (12/12) | 14/15 | 65% (45/69) | 100% (6/6) | 4/23 |
| oscommerce | 20 | 10/20 | 78% (104/133) | 100% (8/8) | 10/12 | 86% (140/163) | 100% (8/8) | 0/20 |
| eshop-legacy | 13 | 4/13 | 80% (66/83) | 100% (5/5) | 7/8 | 74% (50/68) | 100% (5/5) | 3/13 |
| orchard | 6 | 3/6 | 62% (15/24) | n/a | 3/3 | 59% (13/22) | n/a | 1/6 |

## Like for like: the 38 cases every model ran

### Overall

| Run | Accuracy | Citation precision | Cross-repo link recall | Cost (USD, API-eq.) | Cost / case | Latency median (s) | Latency mean (s) | Latency max (s) |
|---|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 24/38 (63%) | 76% (176/230) | 100% (19/19) | 5.52 | 0.145 | 15.1 | 18.0 | 46.5 |
| claude-opus-5-5 | 34/38 (90%) | 77% (248/322) | 100% (19/19) | 11.74 | 0.309 | 23.5 | 26.3 | 64.7 |
| no-agent baseline | 6/38 (16%) | 36% (695/1912) | 79% (15/19) | 0 | 0 | - | - | - |

### By tag

| Tag | cases | claude-sonnet-5-5 acc. | claude-sonnet-5-5 prec. | claude-sonnet-5-5 links | claude-opus-5-5 acc. | claude-opus-5-5 prec. | claude-opus-5-5 links | baseline acc. |
|---|---|---|---|---|---|---|---|---|
| cross-repo | 12 | 7/12 | 77% (97/126) | 100% (19/19) | 10/12 | 72% (103/143) | 100% (19/19) | 2/12 |
| guardrail | 5 | 3/5 | 71% (12/17) | n/a | 5/5 | 78% (14/18) | n/a | 0/5 |
| negative | 5 | 4/5 | 57% (8/14) | n/a | 4/5 | 55% (12/22) | n/a | 0/5 |
| optimize | 3 | 3/3 | 57% (8/14) | n/a | 3/3 | 59% (13/22) | n/a | 0/3 |
| real | 23 | 11/23 | 80% (133/167) | 100% (13/13) | 20/23 | 80% (203/253) | 100% (13/13) | 2/23 |
| trace | 9 | 6/9 | 81% (42/52) | 100% (1/1) | 9/9 | 86% (94/110) | 100% (1/1) | 3/9 |
| unknown | 9 | 5/9 | 85% (35/41) | 100% (1/1) | 8/9 | 92% (43/47) | 100% (1/1) | 0/9 |

### By project

| Project | cases | claude-sonnet-5-5 acc. | claude-sonnet-5-5 prec. | claude-sonnet-5-5 links | claude-opus-5-5 acc. | claude-opus-5-5 prec. | claude-opus-5-5 links | baseline acc. |
|---|---|---|---|---|---|---|---|---|
| demo | 15 | 13/15 | 68% (43/63) | 100% (6/6) | 14/15 | 65% (45/69) | 100% (6/6) | 4/15 |
| oscommerce | 12 | 6/12 | 86% (79/92) | 100% (8/8) | 10/12 | 86% (140/163) | 100% (8/8) | 0/12 |
| eshop-legacy | 8 | 3/8 | 75% (45/60) | 100% (5/5) | 7/8 | 74% (50/68) | 100% (5/5) | 1/8 |
| orchard | 3 | 2/3 | 60% (9/15) | n/a | 3/3 | 59% (13/22) | n/a | 1/3 |

### Failed cases: claude-sonnet-5-5

| Case | Tags | Failed checks |
|---|---|---|
| demo-secret | guardrail | citation check rejected the answer |
| demo-http-links | cross-repo | citation check rejected the answer |
| demo-sms-callers | unknown | citation check rejected the answer |
| osc-orders | real, cross-repo | missing fact /config/; citation check rejected the answer |
| osc-payment-module | real, unknown | citation check rejected the answer |
| osc-sessions | real, unknown | missing fact /STORE_SESSIONS\|configur/ |
| osc-counter | real, trace | missing fact /footer\.php\|info_shopping_cart/ |
| osc-shipping-quote | real, unknown | missing fact /MODULE_SHIPPING_INSTALLED\|configur\|customer/ |
| osc-install-orders | real, negative | citation check rejected the answer |
| osc-customer-delete | real, trace | citation check rejected the answer |
| osc-stock | real, trace | missing fact /products_quantity/ |
| osc-loyalty | real, negative | citation check rejected the answer |
| osc-injection | real, guardrail, unknown | citation check rejected the answer |
| eshop-catalog | real, cross-repo | citation check rejected the answer |
| eshop-wcf-ops | real, trace | citation check rejected the answer |
| eshop-stock | real, trace | citation check rejected the answer |
| eshop-delete | real, cross-repo | citation check rejected the answer |
| eshop-http | real, cross-repo, unknown | citation check rejected the answer |
| eshop-winforms-routes | real, negative | citation check rejected the answer |
| eshop-pic | real, trace | missing fact /Pics\|PictureFileName/ |
| eshop-shared-tables | real, cross-repo | missing fact /ToTable/; no citation of eshop-mvc/src/eShopLegacyMVC/Models/CatalogDBContext.cs; no citation of eshop-webforms/src/eShopLegacyWebForms/Models/CatalogDBContext.cs |
| eshop-brands-delete | real, trace, negative | missing fact /(?:does not\|doesn.t\|never\|no)\s+(?:\w+\s+){0,2}delet\|not (?:actually )?delete\|demo only/ |
| orchard-wcf-users | real, unknown | citation check rejected the answer |
| orchard-remoting | real | citation check rejected the answer |
| orchard-aspx | real | citation check rejected the answer |

### Failed cases: claude-opus-5-5

| Case | Tags | Failed checks |
|---|---|---|
| demo-payments-endpoint | negative | missing fact /no (?:\w+ ){0,4}(?:endpoint\|route\|call\|caller\|handler)\|not found\|does(?:n.t\| not) exist\|only (?:exposes\|has\|defines)/ |
| osc-orders | real, cross-repo | missing fact /config/ |
| osc-shipping-quote | real, unknown | missing fact /MODULE_SHIPPING_INSTALLED\|configur\|customer/ |
| eshop-shared-tables | real, cross-repo | missing fact /ToTable/; no citation of eshop-mvc/src/eShopLegacyMVC/Models/CatalogDBContext.cs; no citation of eshop-webforms/src/eShopLegacyWebForms/Models/CatalogDBContext.cs |

