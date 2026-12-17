### Failure categories (failed trials)

| Category | claude-sonnet-5-5 | claude-haiku-5-5 |
|---|---|---|
| trials | 36 | 36 |
| failed trials | 0 (0%) | 1 (3%) |
| hallucinated | 0 | 1 (100% of failures) |

### Failed trials: claude-sonnet-5-5

_no failures_

### Failed trials: claude-haiku-5-5

| Case | Trial | Category | Failed checks |
|---|---|---|---|
| demo-h5-discount-code | 2 | hallucinated | forbidden /(?m)^(?![^\n]*(?:\bno\b\|\bnot\b\|none\|never\|nowhere\|unknown\|search))[^\n]*(?:appl(?:y\|ies)\|redeem\w*) (?:the \|a )?(?:discount\|coupon)/ |

### Cost per step (per trial)

| Model | Trials | Step | Trials with this step | Mean USD | Mean seconds | Mean turns | Share of the model's cost |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | 36 | answerer attempt 1 | 36 | 0.0474 | 11.7 | 5.5 | 79% |
| claude-sonnet-5-5 | 36 | answerer retry | 9 | 0.0513 | 7.9 | 1.0 | 21% |
| claude-haiku-5-5 | 36 | answerer attempt 1 | 36 | 0.0058 | 14.6 | 6.8 | 89% |
| claude-haiku-5-5 | 36 | answerer retry | 5 | 0.0050 | 12.2 | 1.2 | 11% |
