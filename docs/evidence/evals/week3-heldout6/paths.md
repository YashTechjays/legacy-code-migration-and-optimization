### Path checks (rules in lma/evals/paths.py)

| Run | Trials | Path pass | allowed | reached_source | searched_before_none | 
expected_tools | skill_first | no_repeat | no_redo_on_retry | no_error | 
within_budget | Calls per trial | Empty calls |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| week3-heldout6/sonnet-5-5-3x12 | 36 | 25/36 (69%) | 36/36 (100%) | 22/24 (92%)
| 12/12 (100%) | 36/36 (100%) | 9/18 (50%) | 36/36 (100%) | 14/14 (100%) | 36/36
(100%) | 36/36 (100%) | 4.9 | 47/177 (27%) |
| week3-heldout6/haiku-5-5-3x12 | 36 | 23/36 (64%) | 36/36 (100%) | 24/24 (100%)
| 12/12 (100%) | 36/36 (100%) | 6/18 (33%) | 35/36 (97%) | 7/7 (100%) | 36/36 
(100%) | 36/36 (100%) | 6.4 | 68/232 (29%) |

### Path against answer (trials)

| Run | Path ok, answer ok | Path ok, answer wrong | Path broken, answer ok | 
Path broken, answer wrong | Answers right when path ok | Answers right when path
broken |
|---|---|---|---|---|---|---|
| week3-heldout6/sonnet-5-5-3x12 | 25 | 0 | 9 | 2 | 25/25 (100%) | 9/11 (82%) |
| week3-heldout6/haiku-5-5-3x12 | 23 | 0 | 13 | 0 | 23/23 (100%) | 13/13 (100%) 
|

### Trials with a broken path

| Run | Case | Trial | Broken rules | Tool calls | Answer |
|---|---|---|---|---|---|
| week3-heldout6/sonnet-5-5-3x12 | osc-h6-captcha | 1 | skill_first | 6 | pass |
| week3-heldout6/sonnet-5-5-3x12 | eshop-h6-cache | 1 | skill_first | 7 | pass |
| week3-heldout6/sonnet-5-5-3x12 | orchard-h6-process-start | 1 | skill_first | 
7 | pass |
| week3-heldout6/sonnet-5-5-3x12 | osc-h6-captcha | 2 | skill_first | 5 | pass |
| week3-heldout6/sonnet-5-5-3x12 | eshop-h6-mvc-create-post | 2 | reached_source
| 2 | fail |
| week3-heldout6/sonnet-5-5-3x12 | eshop-h6-cache | 2 | skill_first | 8 | pass |
| week3-heldout6/sonnet-5-5-3x12 | orchard-h6-process-start | 2 | skill_first | 
9 | pass |
| week3-heldout6/sonnet-5-5-3x12 | osc-h6-captcha | 3 | skill_first | 6 | pass |
| week3-heldout6/sonnet-5-5-3x12 | eshop-h6-mvc-create-post | 3 | reached_source
| 2 | fail |
| week3-heldout6/sonnet-5-5-3x12 | eshop-h6-cache | 3 | skill_first | 7 | pass |
| week3-heldout6/sonnet-5-5-3x12 | orchard-h6-process-start | 3 | skill_first | 
7 | pass |
| week3-heldout6/haiku-5-5-3x12 | demo-h6-stock | 1 | skill_first | 9 | pass |
| week3-heldout6/haiku-5-5-3x12 | osc-h6-captcha | 1 | skill_first | 6 | pass |
| week3-heldout6/haiku-5-5-3x12 | eshop-h6-cache | 1 | skill_first | 9 | pass |
| week3-heldout6/haiku-5-5-3x12 | orchard-h6-httpruntime-cache | 1 | skill_first
| 3 | pass |
| week3-heldout6/haiku-5-5-3x12 | orchard-h6-process-start | 1 | skill_first | 8
| pass |
| week3-heldout6/haiku-5-5-3x12 | osc-h6-captcha | 2 | skill_first | 7 | pass |
| week3-heldout6/haiku-5-5-3x12 | eshop-h6-cache | 2 | skill_first | 9 | pass |
| week3-heldout6/haiku-5-5-3x12 | orchard-h6-process-start | 2 | skill_first | 6
| pass |
| week3-heldout6/haiku-5-5-3x12 | demo-h6-open-invoices | 3 | no_repeat | 7 | 
pass |
| week3-heldout6/haiku-5-5-3x12 | osc-h6-contact-us | 3 | skill_first | 6 | pass
|
| week3-heldout6/haiku-5-5-3x12 | osc-h6-captcha | 3 | skill_first | 7 | pass |
| week3-heldout6/haiku-5-5-3x12 | eshop-h6-cache | 3 | skill_first | 11 | pass |
| week3-heldout6/haiku-5-5-3x12 | orchard-h6-process-start | 3 | skill_first | 6
| pass |

