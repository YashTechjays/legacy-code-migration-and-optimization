### Path checks (rules in lma/evals/paths.py)

| Run | Trials | Path pass | allowed | reached_source | searched_before_none | expected_tools | skill_first | no_repeat | no_redo_on_retry | no_error | within_budget | Calls per trial | Empty calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| week3-heldout/after-fix-haiku-5-5-3x25 | 75 | 43/75 (57%) | 75/75 (100%) | 63/63 (100%) | 18/18 (100%) | - | 24/39 (62%) | 75/75 (100%) | 4/27 (15%) | 75/75 (100%) | 63/75 (84%) | 7.6 | 78/567 (14%) |
| week3-heldout/after-fix-sonnet-5-5-3x25 | 75 | 37/75 (49%) | 75/75 (100%) | 63/63 (100%) | 18/18 (100%) | - | 38/47 (81%) | 75/75 (100%) | 9/37 (24%) | 75/75 (100%) | 71/75 (95%) | 6.2 | 49/462 (11%) |
| week3-heldout/after-fix2-haiku-5-5-3x25 | 75 | 37/75 (49%) | 75/75 (100%) | 63/63 (100%) | 18/18 (100%) | - | 21/37 (57%) | 75/75 (100%) | 3/28 (11%) | 75/75 (100%) | 64/75 (85%) | 7.7 | 79/579 (14%) |
| week3-heldout/after-fix2-sonnet-5-5-3x25 | 75 | 39/75 (52%) | 75/75 (100%) | 63/63 (100%) | 18/18 (100%) | - | 38/48 (79%) | 75/75 (100%) | 7/35 (20%) | 75/75 (100%) | 72/75 (96%) | 6.0 | 42/449 (9%) |
| week3-heldout/gemini-3.8-flash-3x25 | 75 | 53/75 (71%) | 75/75 (100%) | 63/63 (100%) | 18/18 (100%) | - | 49/63 (78%) | 73/75 (97%) | 0/7 (0%) | 75/75 (100%) | 69/75 (92%) | 9.6 | 55/719 (8%) |
| week3-heldout/haiku-5-5-3x25 | 75 | 47/75 (63%) | 75/75 (100%) | 63/63 (100%) | 18/18 (100%) | - | 20/34 (59%) | 75/75 (100%) | 5/23 (22%) | 75/75 (100%) | 65/75 (87%) | 7.1 | 69/531 (13%) |
| week3-heldout/opus-5-5-3x25 | 75 | 60/75 (80%) | 75/75 (100%) | 63/63 (100%) | 18/18 (100%) | - | 45/53 (85%) | 75/75 (100%) | 9/18 (50%) | 75/75 (100%) | 75/75 (100%) | 5.8 | 33/438 (8%) |
| week3-heldout/sonnet-5-5-3x25 | 75 | 34/75 (45%) | 75/75 (100%) | 63/63 (100%) | 18/18 (100%) | - | 37/47 (79%) | 75/75 (100%) | 11/44 (25%) | 75/75 (100%) | 69/75 (92%) | 6.6 | 49/492 (10%) |
| week3-heldout2/after-gemini-3.8-flash-3x16 | 17 | 8/17 (47%) | 17/17 (100%) | 13/13 (100%) | 5/5 (100%) | - | 7/14 (50%) | 16/17 (94%) | 0/2 (0%) | 17/17 (100%) | 16/17 (94%) | 9.1 | 14/154 (9%) |
| week3-heldout2/after-gpt-6-2-sol-3x16 | 48 | 36/48 (75%) | 48/48 (100%) | 36/36 (100%) | 15/15 (100%) | - | 30/38 (79%) | 48/48 (100%) | - | 48/48 (100%) | 41/48 (85%) | 8.3 | 59/398 (15%) |
| week3-heldout2/after-haiku-5-5-3x16 | 48 | 28/48 (58%) | 48/48 (100%) | 36/36 (100%) | 15/15 (100%) | - | 13/25 (52%) | 48/48 (100%) | 2/9 (22%) | 48/48 (100%) | 42/48 (88%) | 7.3 | 38/350 (11%) |
| week3-heldout2/after-opus-5-5-3x16 | 48 | 38/48 (79%) | 48/48 (100%) | 36/36 (100%) | 15/15 (100%) | - | 29/32 (91%) | 48/48 (100%) | 4/11 (36%) | 48/48 (100%) | 46/48 (96%) | 5.8 | 37/280 (13%) |
| week3-heldout2/after-sonnet-5-5-3x16 | 48 | 27/48 (56%) | 48/48 (100%) | 36/36 (100%) | 15/15 (100%) | - | 23/32 (72%) | 48/48 (100%) | 5/15 (33%) | 48/48 (100%) | 44/48 (92%) | 5.9 | 33/285 (12%) |
| week3-heldout2/before-haiku-5-5-3x16 | 48 | 23/48 (48%) | 48/48 (100%) | 36/36 (100%) | 15/15 (100%) | - | 10/21 (48%) | 48/48 (100%) | 3/15 (20%) | 48/48 (100%) | 39/48 (81%) | 8.1 | 50/391 (13%) |
| week3-heldout2/before-sonnet-5-5-3x16 | 48 | 29/48 (60%) | 48/48 (100%) | 36/36 (100%) | 15/15 (100%) | - | 29/34 (85%) | 48/48 (100%) | 5/20 (25%) | 48/48 (100%) | 45/48 (94%) | 6.4 | 39/308 (13%) |
| week3-heldout3/before-haiku-5-5-3x16 | 48 | 33/48 (69%) | 48/48 (100%) | 39/39 (100%) | 9/9 (100%) | - | 18/23 (78%) | 48/48 (100%) | 0/10 (0%) | 48/48 (100%) | 45/48 (94%) | 7.6 | 35/363 (10%) |
| week3-heldout3/before-sonnet-5-5-3x16 | 48 | 33/48 (69%) | 48/48 (100%) | 39/39 (100%) | 9/9 (100%) | - | 29/34 (85%) | 48/48 (100%) | 4/15 (27%) | 48/48 (100%) | 46/48 (96%) | 6.0 | 21/288 (7%) |
| week3-heldout4/after-haiku-5-5-3x16 | 48 | 37/48 (77%) | 48/48 (100%) | 42/42 (100%) | 6/6 (100%) | 46/48 (96%) | 5/9 (56%) | 48/48 (100%) | 3/7 (43%) | 48/48 (100%) | 46/48 (96%) | 5.5 | 33/265 (12%) |
| week3-heldout4/after-sonnet-5-5-3x16 | 48 | 37/48 (77%) | 48/48 (100%) | 42/42 (100%) | 6/6 (100%) | 47/48 (98%) | 19/23 (83%) | 48/48 (100%) | 14/21 (67%) | 48/48 (100%) | 48/48 (100%) | 5.7 | 30/272 (11%) |
| week3-heldout4/before-haiku-5-5-3x16 | 48 | 5/48 (10%) | 48/48 (100%) | 42/42 (100%) | 6/6 (100%) | 12/48 (25%) | 10/15 (67%) | 48/48 (100%) | 1/6 (17%) | 48/48 (100%) | 40/48 (83%) | 7.7 | 29/368 (8%) |
| week3-heldout4/before-sonnet-5-5-3x16 | 48 | 5/48 (10%) | 48/48 (100%) | 42/42 (100%) | 6/6 (100%) | 12/48 (25%) | 32/35 (91%) | 48/48 (100%) | 5/21 (24%) | 48/48 (100%) | 40/48 (83%) | 8.2 | 11/392 (3%) |
| week3-heldout4/heldout3-after-haiku-5-5-3x16 | 48 | 34/48 (71%) | 48/48 (100%) | 39/39 (100%) | 9/9 (100%) | - | 14/17 (82%) | 48/48 (100%) | 4/15 (27%) | 48/48 (100%) | 43/48 (90%) | 6.5 | 44/311 (14%) |
| week3-heldout4/heldout3-after-sonnet-5-5-3x16 | 48 | 35/48 (73%) | 48/48 (100%) | 39/39 (100%) | 9/9 (100%) | - | 21/25 (84%) | 48/48 (100%) | 11/21 (52%) | 48/48 (100%) | 48/48 (100%) | 5.5 | 32/264 (12%) |
| week3-heldout5/after-haiku-5-5-3x12 | 36 | 23/36 (64%) | 36/36 (100%) | 24/24 (100%) | 12/12 (100%) | 34/36 (94%) | 3/13 (23%) | 36/36 (100%) | 4/5 (80%) | 36/36 (100%) | 35/36 (97%) | 5.8 | 64/208 (31%) |
| week3-heldout5/after-sonnet-5-5-3x12 | 36 | 26/36 (72%) | 36/36 (100%) | 24/24 (100%) | 12/12 (100%) | 33/36 (92%) | 11/18 (61%) | 36/36 (100%) | 9/9 (100%) | 36/36 (100%) | 36/36 (100%) | 4.4 | 47/160 (29%) |
| week3-heldout5/before-haiku-5-5-3x12 | 36 | 20/36 (56%) | 36/36 (100%) | 24/24 (100%) | 12/12 (100%) | 34/36 (94%) | 4/15 (27%) | 36/36 (100%) | 0/3 (0%) | 36/36 (100%) | 36/36 (100%) | 5.5 | 59/198 (30%) |
| week3-heldout5/before-sonnet-5-5-3x12 | 36 | 20/36 (56%) | 36/36 (100%) | 24/24 (100%) | 12/12 (100%) | 33/36 (92%) | 14/22 (64%) | 36/36 (100%) | 7/14 (50%) | 36/36 (100%) | 36/36 (100%) | 5.8 | 59/207 (29%) |
| week3-weakened/haiku-5-5-no-retrieval-3x16 | 48 | 0/48 (0%) | 48/48 (100%) | 27/42 (64%) | 3/6 (50%) | 0/48 (0%) | 36/39 (92%) | 48/48 (100%) | 1/8 (12%) | 48/48 (100%) | 48/48 (100%) | 2.1 | 36/102 (35%) |
| week3-weakened/haiku-5-5-no-search-3x16 | 48 | 29/48 (60%) | 48/48 (100%) | 35/42 (83%) | 6/6 (100%) | 32/48 (67%) | 11/23 (48%) | 48/48 (100%) | 6/8 (75%) | 48/48 (100%) | 47/48 (98%) | 6.0 | 59/286 (21%) |
| week3-weakened/haiku-5-5-no-search-no-read-3x16 | 48 | 0/48 (0%) | 48/48 (100%) | 33/42 (79%) | 6/6 (100%) | 0/48 (0%) | 16/29 (55%) | 48/48 (100%) | 2/6 (33%) | 48/48 (100%) | 48/48 (100%) | 4.8 | 34/232 (15%) |
| week3-weakened/sonnet-5-5-no-search-no-read-3x16 | 48 | 0/48 (0%) | 48/48 (100%) | 34/42 (81%) | 6/6 (100%) | 0/48 (0%) | 32/45 (71%) | 48/48 (100%) | 0/10 (0%) | 48/48 (100%) | 48/48 (100%) | 4.1 | 16/198 (8%) |

### Path against answer (trials)

| Run | Path ok, answer ok | Path ok, answer wrong | Path broken, answer ok | Path broken, answer wrong | Answers right when path ok | Answers right when path broken |
|---|---|---|---|---|---|---|
| week3-heldout/after-fix-haiku-5-5-3x25 | 38 | 5 | 20 | 12 | 38/43 (88%) | 20/32 (62%) |
| week3-heldout/after-fix-sonnet-5-5-3x25 | 32 | 5 | 25 | 13 | 32/37 (86%) | 25/38 (66%) |
| week3-heldout/after-fix2-haiku-5-5-3x25 | 31 | 6 | 29 | 9 | 31/37 (84%) | 29/38 (76%) |
| week3-heldout/after-fix2-sonnet-5-5-3x25 | 38 | 1 | 35 | 1 | 38/39 (97%) | 35/36 (97%) |
| week3-heldout/gemini-3.8-flash-3x25 | 53 | 0 | 22 | 0 | 53/53 (100%) | 22/22 (100%) |
| week3-heldout/haiku-5-5-3x25 | 42 | 5 | 22 | 6 | 42/47 (89%) | 22/28 (79%) |
| week3-heldout/opus-5-5-3x25 | 60 | 0 | 15 | 0 | 60/60 (100%) | 15/15 (100%) |
| week3-heldout/sonnet-5-5-3x25 | 29 | 5 | 27 | 14 | 29/34 (85%) | 27/41 (66%) |
| week3-heldout2/after-gemini-3.8-flash-3x16 | 8 | 0 | 9 | 0 | 8/8 (100%) | 9/9 (100%) |
| week3-heldout2/after-gpt-6-2-sol-3x16 | 36 | 0 | 9 | 3 | 36/36 (100%) | 9/12 (75%) |
| week3-heldout2/after-haiku-5-5-3x16 | 26 | 2 | 19 | 1 | 26/28 (93%) | 19/20 (95%) |
| week3-heldout2/after-opus-5-5-3x16 | 36 | 2 | 10 | 0 | 36/38 (95%) | 10/10 (100%) |
| week3-heldout2/after-sonnet-5-5-3x16 | 27 | 0 | 21 | 0 | 27/27 (100%) | 21/21 (100%) |
| week3-heldout2/before-haiku-5-5-3x16 | 23 | 0 | 24 | 1 | 23/23 (100%) | 24/25 (96%) |
| week3-heldout2/before-sonnet-5-5-3x16 | 29 | 0 | 17 | 2 | 29/29 (100%) | 17/19 (89%) |
| week3-heldout3/before-haiku-5-5-3x16 | 29 | 4 | 13 | 2 | 29/33 (88%) | 13/15 (87%) |
| week3-heldout3/before-sonnet-5-5-3x16 | 30 | 3 | 13 | 2 | 30/33 (91%) | 13/15 (87%) |
| week3-heldout4/after-haiku-5-5-3x16 | 36 | 1 | 11 | 0 | 36/37 (97%) | 11/11 (100%) |
| week3-heldout4/after-sonnet-5-5-3x16 | 37 | 0 | 11 | 0 | 37/37 (100%) | 11/11 (100%) |
| week3-heldout4/before-haiku-5-5-3x16 | 5 | 0 | 38 | 5 | 5/5 (100%) | 38/43 (88%) |
| week3-heldout4/before-sonnet-5-5-3x16 | 5 | 0 | 42 | 1 | 5/5 (100%) | 42/43 (98%) |
| week3-heldout4/heldout3-after-haiku-5-5-3x16 | 33 | 1 | 13 | 1 | 33/34 (97%) | 13/14 (93%) |
| week3-heldout4/heldout3-after-sonnet-5-5-3x16 | 35 | 0 | 12 | 1 | 35/35 (100%) | 12/13 (92%) |
| week3-heldout5/after-haiku-5-5-3x12 | 22 | 1 | 13 | 0 | 22/23 (96%) | 13/13 (100%) |
| week3-heldout5/after-sonnet-5-5-3x12 | 26 | 0 | 10 | 0 | 26/26 (100%) | 10/10 (100%) |
| week3-heldout5/before-haiku-5-5-3x12 | 19 | 1 | 16 | 0 | 19/20 (95%) | 16/16 (100%) |
| week3-heldout5/before-sonnet-5-5-3x12 | 20 | 0 | 16 | 0 | 20/20 (100%) | 16/16 (100%) |
| week3-weakened/haiku-5-5-no-retrieval-3x16 | 0 | 0 | 11 | 37 | - | 11/48 (23%) |
| week3-weakened/haiku-5-5-no-search-3x16 | 29 | 0 | 9 | 10 | 29/29 (100%) | 9/19 (47%) |
| week3-weakened/haiku-5-5-no-search-no-read-3x16 | 0 | 0 | 16 | 32 | - | 16/48 (33%) |
| week3-weakened/sonnet-5-5-no-search-no-read-3x16 | 0 | 0 | 19 | 29 | - | 19/48 (40%) |

### Trials with a broken path

| Run | Case | Trial | Broken rules | Tool calls | Answer |
|---|---|---|---|---|---|
| week3-heldout/after-fix-haiku-5-5-3x25 | demo-ho-mark-paid | 1 | skill_first | 6 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-specials | 1 | no_redo_on_retry | 5 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-product-notifications | 1 | skill_first | 4 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-newsletter-module | 1 | skill_first | 8 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-coupons | 1 | no_redo_on_retry, within_budget | 21 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | eshop-ho-mock-switch | 1 | skill_first, no_redo_on_retry, within_budget | 16 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | eshop-ho-brands-readers | 1 | no_redo_on_retry | 9 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | eshop-ho-webforms-create | 1 | no_redo_on_retry, within_budget | 17 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | eshop-ho-email | 1 | skill_first, no_redo_on_retry, within_budget | 21 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | orchard-ho-binaryformatter | 1 | no_redo_on_retry | 5 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | orchard-ho-asmx | 1 | skill_first | 9 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | demo-ho-order-status | 2 | no_redo_on_retry | 7 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | demo-ho-billing-password | 2 | skill_first, no_redo_on_retry | 10 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | demo-ho-monthly-customers | 2 | no_redo_on_retry, within_budget | 14 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-specials | 2 | skill_first, no_redo_on_retry | 9 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-banner-stats | 2 | no_redo_on_retry, within_budget | 20 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-product-notifications | 2 | no_redo_on_retry | 5 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-newsletter-module | 2 | skill_first | 4 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | eshop-ho-email | 2 | skill_first, no_redo_on_retry, within_budget | 20 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | orchard-ho-asmx | 2 | no_redo_on_retry, within_budget | 14 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | demo-ho-invoice-status | 3 | no_redo_on_retry | 9 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | demo-ho-db-connections | 3 | no_redo_on_retry, within_budget | 18 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | demo-ho-mark-paid | 3 | skill_first | 5 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-administrators | 3 | no_redo_on_retry | 9 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-product-notifications | 3 | skill_first | 5 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-newsletter-module | 3 | skill_first | 6 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | osc-ho-coupons | 3 | within_budget | 13 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | eshop-ho-session | 3 | no_redo_on_retry | 5 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | eshop-ho-webforms-create | 3 | no_redo_on_retry, within_budget | 13 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | orchard-ho-smtp | 3 | skill_first, no_redo_on_retry, within_budget | 17 | fail |
| week3-heldout/after-fix-haiku-5-5-3x25 | orchard-ho-sqlce | 3 | no_redo_on_retry | 5 | pass |
| week3-heldout/after-fix-haiku-5-5-3x25 | orchard-ho-asmx | 3 | skill_first, no_redo_on_retry | 12 | fail |
| week3-heldout/after-fix-sonnet-5-5-3x25 | demo-ho-invoice-status | 1 | no_redo_on_retry | 7 | fail |
| week3-heldout/after-fix-sonnet-5-5-3x25 | demo-ho-db-connections | 1 | within_budget | 16 | fail |
| week3-heldout/after-fix-sonnet-5-5-3x25 | demo-ho-mark-paid | 1 | no_redo_on_retry | 9 | pass |
| week3-heldout/after-fix-sonnet-5-5-3x25 | osc-ho-specials | 1 | no_redo_on_retry | 5 | pass |
| week3-heldout/after-fix-sonnet-5-5-3x25 | osc-ho-product-notifications | 1 | skill_first | 6 | pass |
| week3-heldout/after-fix-sonnet-5-5-3x25 | osc-ho-newsletter-module | 1 | no_redo_on_retry, within_budget | 13 | fail |
| week3-heldout/after-fix-sonnet-5-5-3x25 | osc-ho-last-logon | 1 | no_redo_on_retry | 6 | pass |
| week3-heldout/after-fix-sonnet-5-5-3x25 | eshop-ho-brands-readers | 1 | no_redo_on_retry | 5 | fail |

709 more in the JSON.
