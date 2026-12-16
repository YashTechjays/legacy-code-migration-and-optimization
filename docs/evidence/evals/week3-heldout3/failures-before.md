### Failure categories (failed trials)

| Category | claude-sonnet-5-5 | claude-haiku-5-5 |
|---|---|---|
| trials | 48 | 48 |
| failed trials | 5 (10%) | 6 (12%) |
| hallucinated | 1 (20% of failures) | 0 |
| left_out | 4 (80% of failures) | 6 (100% of failures) |

### Failed trials: claude-sonnet-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| orchard-h3-forms-signout | 1 | left_out | missing fact /FormsAuthentication\.SignOut\|SignOut\(\)/ |
| osc-h3-change-password | 2 | left_out | missing fact /customers_password/ |
| osc-h3-change-password | 3 | left_out | missing fact /customers_password/ |
| osc-h3-failed-logins | 3 | hallucinated | forbidden /(?m)^(?![^\n]*(?:admin\|search))[^\n]*storefront[^\n]{0,60}\brecords? (?:a \|the \|each )?failed/ |
| orchard-h3-forms-signout | 3 | left_out | missing fact /FormsAuthentication\.SignOut\|SignOut\(\)/ |

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| osc-h3-create-account | 1 | left_out | missing fact /customers_default_address_id\|default address/ |
| osc-h3-change-password | 1 | left_out | missing fact /customers_password/ |
| osc-h3-manufacturer-delete | 1 | left_out | missing fact /manufacturers_id\s*=\s*''\|set(?:s)? (?:to )?(?:empty\|blank)\|clear\|empt\|blank\|unset\|reset/ |
| orchard-h3-forms-signout | 1 | left_out | missing fact /FormsAuthentication\.SignOut\|SignOut\(\)/; missing fact /(?i)expir/ |
| osc-h3-manufacturer-delete | 2 | left_out | missing fact /manufacturers_id\s*=\s*''\|set(?:s)? (?:to )?(?:empty\|blank)\|clear\|empt\|blank\|unset\|reset/ |
| orchard-h3-forms-signout | 2 | left_out | missing fact /FormsAuthentication\.SignOut\|SignOut\(\)/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 48 | answerer attempt 1 | 48 | 0.1085 | 13.1 | 6.2 | 79% |
| claude-sonnet-5-5 | 48 | answerer retry | 15 | 0.0948 | 17.4 | 3.6 | 21% |
| claude-haiku-5-5 | 48 | answerer attempt 1 | 48 | 0.0091 | 20.5 | 7.4 | 82% |
| claude-haiku-5-5 | 48 | answerer retry | 10 | 0.0097 | 20.7 | 6.4 | 18% |
