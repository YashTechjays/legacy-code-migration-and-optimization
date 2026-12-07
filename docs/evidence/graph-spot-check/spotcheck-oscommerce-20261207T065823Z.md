# Graph spot-check by a model: oscommerce

Generated 2026-12-07T06:58:23+00:00. Command: `lma spot-check real-targets/oscommerce --n 50 --seed 7 --min-per-stratum 8 --effort medium --max-cost 1.05 --concurrency 3`. Prompt spotcheck-v2, seed 7.

**Model: `claude-opus-5-5` (worker).** no second model is approved in the manifest (D25); used the project's worker model instead. It already processes this code, so no new data is shared, but it is not an independent vendor: read the agreement as a same-vendor model check, not a cross-model one.

A model verdict never marks an edge confirmed; refuted edges are flagged `needs_review` for a person. Verdicts without a citation to a shown line count as cannot_tell.

## Result

- CALLS edges in the project: 5507 (0 without evidence or callee path, not sampled); sampled 50, answered 43, not run 7.
- confirm 42, refute 1, cannot_tell 0 (of which uncited 0).
- Call binds to the overload whose lines the callee node carries (model's view): shown 42, other 0, unknown 1 (the graph keeps one node per Type::Method; overloads share it).
- Share confirmed, sample as drawn: **97.7%** (95% Wilson 87.9-99.6%).
- Share confirmed, weighted to the population by stratum: **99.3%** (95% 81.5-100.0%).
- Cost $1.13 (139784 input / 9182 output tokens); redactions 10; prompt-injection notices on 0 edge(s).

## Per stratum (repo | edge confidence | compiler verdict)

| stratum | edges | sampled | confirm | refute | cannot_tell | share confirmed | 95% CI |
|---|---:|---:|---:|---:|---:|---:|---|
| admin | dynamic/low | not-checked | 225 | 8 | 8 | 0 | 0 | 100.0% | 67.6-100.0% |
| admin | static | not-checked | 1283 | 10 | 10 | 0 | 0 | 100.0% | 72.2-100.0% |
| install | static | not-checked | 45 | 8 | 8 | 0 | 0 | 100.0% | 67.6-100.0% |
| storefront | dynamic/low | not-checked | 326 | 9 | 8 | 1 | 0 | 88.9% | 56.5-98.0% |
| storefront | static | not-checked | 3628 | 15 | 8 | 0 | 0 | 100.0% | 67.6-100.0% |

## Model vs compiler (D17 verdict on the edge)

| compiler verdict | confirm | refute | cannot_tell |
|---|---:|---:|---:|
| not-checked | 42 | 1 | 0 |

## Refuted edges, for a person (1)

| caller -> callee | call site | callee definition | compiler | model's reason |
|---|---|---|---|---|
| `Braintree_Xml_Parser::_iteratorToArray` -> `Braintree_ResourceCollection::rewind` | storefront/includes/modules/payment/braintree_cc/Braintree/Xml/Parser.php:56 | storefront/includes/modules/payment/braintree_cc/Braintree/ResourceCollection.php:87-91 | not-checked | The $iterator here is a SimpleXMLIterator: line 70 checks for SimpleXMLIterator, and the code uses xpath/attributes/hasChildren. So rewind() is the built-in SimpleXMLIterator::rewind, not Braintree_ResourceCollection::rewind. |

## Not run (7)

- storefront/includes/modules/payment/moneybookers_psp.php:60: cost cap reached ($1.05)
- storefront/includes/modules/header_tags/ht_mailchimp_360/MCAPI.class.php:130: cost cap reached ($1.05)
- storefront/includes/modules/order_total/ot_shipping.php:90: cost cap reached ($1.05)
- storefront/includes/modules/content/login/cm_paypal_login.php:77: cost cap reached ($1.05)
- storefront/includes/modules/payment/nochex.php:82: cost cap reached ($1.05)
- storefront/includes/modules/payment/stripe.php:99: cost cap reached ($1.05)
- storefront/product_reviews.php:63: cost cap reached ($1.05)
