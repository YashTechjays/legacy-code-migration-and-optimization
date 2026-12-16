### Failure categories (failed trials)

| Category | claude-sonnet-5-5 | claude-haiku-5-5 |
|---|---|---|
| trials | 48 | 48 |
| failed trials | 5 (10%) | 5 (10%) |
| hallucinated | 2 (40% of failures) | 0 |
| left_out | 3 (60% of failures) | 5 (100% of failures) |

### Failed trials: claude-sonnet-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| osc-h3-change-password | 1 | left_out | missing fact /customers_password/ |
| osc-h3-create-account | 2 | left_out | missing fact /customers_default_address_id\|default address/ |
| osc-h3-failed-logins | 2 | hallucinated | forbidden /(?m)^(?![^\n]*(?:admin\|search))[^\n]*storefront[^\n]{0,60}\brecords? (?:a \|the \|each )?failed/ |
| osc-h3-create-account | 3 | left_out | missing fact /customers_default_address_id\|default address/ |
| osc-h3-failed-logins | 3 | hallucinated | forbidden /(?m)^(?![^\n]*(?:admin\|search))[^\n]*storefront[^\n]{0,60}\brecords? (?:a \|the \|each )?failed/ |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| osc-h3-create-account | 1 | left_out | missing fact /customers_default_address_id\|default address/ |
| osc-h3-manufacturer-delete | 1 | left_out | missing fact /manufacturers_id\s*=\s*''\|set(?:s)? (?:to )?(?:empty\|blank)\|clear\|empt\|blank\|unset\|reset/ |
| orchard-h3-forms-signout | 1 | left_out | missing fact /FormsAuthentication\.SignOut\|SignOut\(\)/; missing fact /(?i)expir/ |
| osc-h3-create-account | 2 | left_out | missing fact /customers_default_address_id\|default address/ |
| osc-h3-create-account | 3 | left_out | missing fact /customers_default_address_id\|default address/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 48 | answerer attempt 1 | 48 | 0.1279 | 14.6 | 6.9 | 70% |
| claude-sonnet-5-5 | 48 | answerer retry | 25 | 0.1076 | 11.9 | 4.2 | 30% |
| claude-haiku-5-5 | 48 | answerer attempt 1 | 48 | 0.0118 | 21.9 | 8.4 | 65% |
| claude-haiku-5-5 | 48 | answerer retry | 20 | 0.0153 | 27.3 | 8.4 | 35% |
