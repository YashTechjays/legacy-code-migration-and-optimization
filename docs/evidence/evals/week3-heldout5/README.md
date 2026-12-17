# Week 3 evals, part 7: the retry that searched again (18 Dec 2026)

Decision record: D39 in [DECISIONS.md](../../../../DECISIONS.md). Cases:
[lma/evals/heldout/heldout5.yaml](../../../../lma/evals/heldout/heldout5.yaml) (12 fresh
cases, committed in `51350d9` before the change). Map of all evals:
[EVALS.md](../../../../EVALS.md).

## In one paragraph

The path checks said the agent repeats a tool call in 23% of trials. Split by attempt, that
was wrong: inside one attempt it repeats a call in 3 of 1,634 saved trials. The repeats are
the **retry**. When the citation check rejects an answer, the answerer runs once more, and
it ran the search again although its first evidence still counted. One change was made: the
retry text of the prompt (`answerer-v11`) now says "repair the rejected lines, do not start
again". On a fresh held-out set the answers are the same (Sonnet 36/36, Haiku 35/36, judge
36/36 for both, before and after), and a Sonnet retry goes from 3.2 tool calls to 0 and
costs 29% less. Kept.

## Where the repeats come from

`lma eval` saves one `steps` entry per answerer attempt. Reading the saved tool calls one
attempt at a time (all 1,634 trials that carry tool calls: held-out sets one to four and the
weakened runs):

| | Trials |
|---|---|
| With a second attempt (the citation check rejected the first) | 489 (30%) |
| An identical call twice inside one attempt | 3 |
| An identical call across the two attempts | the rest of the old `no_repeat` failures |

On the final agent of the fourth set the retry was 30% of what Sonnet cost (21 of 48 trials
retried) and 11% for Haiku (7 of 48). Sonnet writes more lines without a citation, so it is
rejected more often.

The path rules were corrected to say this (rules in
[lma/evals/paths.py](../../../../lma/evals/paths.py)): `no_repeat` and `skill_first` now read
one attempt at a time, and a new rule `no_redo_on_retry` holds the retry case. A trial that
failed the old `no_repeat` fails one of the two rules now; the total of the general rules on
the 23 earlier result files moves from 806 to 807 of 1,289.

## The change

Only `ANSWERER_RETRY` in [lma/agents/prompts.py](../../../../lma/agents/prompts.py); the
system prompt, the tools, the citation check and the answer checks are untouched.

- Before: "Rewrite it. Every factual line must end with a citation copied from the briefing
  or a tool result (call a tool again if you need the evidence)."
- After: "Repair it; do not start again. The evidence of your first attempt still counts ...
  Keep every line that already ends with a valid citation ... For each line the check
  names: [cite, drop or mark unknown] ... Call a tool only when a named line needs evidence
  that is in neither."

This is true of the harness: the citation check accepts evidence of both attempts
(`evidence` accumulates in the workflow state).

## Result on the fifth held-out set (12 cases, three passes, clean before and after)

| | Sonnet, before (v10) | Sonnet, after (v11) | Haiku, before | Haiku, after |
|---|---|---|---|---|
| Code checks: trials passed | 36/36 | 36/36 | 35/36 | 35/36 |
| 95% interval (bootstrap over cases) | 100-100% | 100-100% | 92-100% | 92-100% |
| Judge: answers correct | 36/36 | 36/36 | 36/36 | 36/36 |
| Citation precision | 100% (65/65) | 98% (62/63) | 98% (64/65) | 100% (68/68) |
| Trials with a retry | 14 | 9 | 3 | 5 |
| **Tool calls made by the retries** | **45** | **0** | 6 | 1 |
| **Tool calls per retry** | **3.2** | **0** | 2.0 | 0.2 |
| Path rule `no_redo_on_retry` | 7/14 | 9/9 | 0/3 | 4/5 |
| Cost per retry (API-equivalent) | $0.072 | $0.051 | $0.004 | $0.005 |
| Seconds per retry | 11.2 | 7.9 | 12.3 | 12.2 |
| Cost per trial | $0.095 | $0.060 | $0.006 | $0.006 |
| Tool calls per trial | 5.8 | 4.4 | 5.5 | 5.8 |
| Expected tools called (`expect_tools`, written before the runs) | 33/36 | 33/36 | 34/36 | 34/36 |
| Path pass, all rules | 20/36 | 26/36 | 20/36 | 23/36 |
| No-agent baseline | 9/36 | 9/36 | 9/36 | 9/36 |

Files: [before-sonnet](before-sonnet-5-5-3x12.json), [after-sonnet](after-sonnet-5-5-3x12.json),
[before-haiku](before-haiku-5-5-3x12.json), [after-haiku](after-haiku-5-5-3x12.json);
spread [tables-before.md](tables-before.md), [tables-after.md](tables-after.md); failures
[failures-before.md](failures-before.md), [failures-after.md](failures-after.md); judge
[before](judge-v2-opus-5-5-before.json), [after](judge-v2-opus-5-5-after.json); path checks
[../week3-paths/tables.md](../week3-paths/tables.md).

How to read it:

- **The change does what it was for.** The retries stop searching: 45 calls to 0 on Sonnet,
  6 to 1 on Haiku. A Sonnet retry costs 29% less and takes 3 seconds less.
- **The answers did not change.** Same trials passed, the judge rates every answer correct
  before and after, citation precision is within one citation.
- **Do not read the cost per trial as the effect.** Sonnet's falls from $0.095 to $0.060,
  but 14 trials were retried before and 9 after, and how often the first answer is rejected
  is not something this change touches. The honest effect is per retry. The regression run
  below, where the first attempts cost the same, shows 8% per trial.
- **Haiku is rarely retried** (3 and 5 of 36), so for it the change is nearly invisible.
- **The two code-check failures are the checks, not the answers.** `osc-h5-review-delete`
  (before) says "the reviews description table" where the check wants `reviews_description`;
  `demo-h5-discount-code` (after) says "neither of which applies a discount" and trips the
  forbidden-text pattern, which does not know the word "neither". The judge rates both
  correct. The checks stay as they are: this is a held-out set and its checks are not
  changed to fix a case.
- **What is still wasted:** a how-to guide loaded after the first search (`skill_first`
  fails in 17 of 31 trials that load one, after the change). Not addressed here.

## Did anything that passed now fail?

**Fourth held-out set, Sonnet, three passes** (the model that retries most; a used set, so
this is a regression check and labelled as one):
[heldout4-after-sonnet-5-5-3x16.json](heldout4-after-sonnet-5-5-3x16.json) against
[v10](../week3-heldout4/after-sonnet-5-5-3x16.json).

| Fourth set, Sonnet | v10 | v11 |
|---|---|---|
| Code checks | 48/48 | 48/48 |
| Trials with a retry | 21 | 23 |
| Tool calls made by the retries | 67 | 6 |
| Cost per retry | $0.088 | $0.057 |
| Cost of the first attempt, per trial | $0.088 | $0.088 |
| Cost per trial | $0.126 | $0.116 |
| Lines dropped for want of a citation after the retry | 8 | 0 |

The judge rates 46 of 48 answers correct and 2 partial
([verdicts](heldout4-judge-v2-opus-5-5-after.json)), against 48 of 48 on v10. Both partial
answers are trials of one case (`osc-h4-customer-self-delete`) that were answered in a
single attempt, so the changed retry text was never shown to the model; they are
run-to-run variation of the first attempt, not an effect of this change.

**Dev set, Haiku, one pass:** [dev-set-after-haiku-5-5-1x62.json](dev-set-after-haiku-5-5-1x62.json), all three
passes scored with the checks as they are now.

| Dev set, Haiku, one pass | 15 Dec (v8) | 17 Dec (v10) | 18 Dec (v11) |
|---|---|---|---|
| Cases passed | 53/62 | 59/62 | 58/62 |
| Trials with a retry | | 12 | 18 |
| Tool calls made by the retries | | 69 | 5 |
| Cost of the pass | $0.83 | $0.57 | $0.52 |

- **One case that passed on v10 fails on v11: `eshop-winforms-routes`** (it did not cite
  the controller file). It was answered in a single attempt, so it never saw the changed
  text, and rerun three times it passed three times
  ([file](dev-set-two-cases-haiku-5-5-3x2.json)). It is a flaky case, reported as one.
- `osc-remove-order` first also looked like a regression (57/62). Its answer lists all five
  deleted tables in plain words ("the orders-products table") where the dev check wanted
  the literal names; the judge rated 6 of 6 rerun answers correct
  ([verdicts](dev-set-two-cases-judge-v2-opus-5-5.json)). The patterns of that one dev case
  now accept both forms, the same fix as for `osc-customer-delete` in D38, and all three
  dev passes were rescored with `lma eval-replay`.
- Failing in all three passes: `demo-payments-endpoint`, `osc-sessions`,
  `eshop-shared-tables`.

## Limits

- 12 cases, and both models were already at the ceiling on them, so this set could show
  harm to the answers but not an improvement. None was expected: the change is about cost.
- 9 to 23 retries per run. The drop in retry calls is large against that (45 to 0, 67 to
  6); the cost per retry is a mean over few trials.
- How often the first answer is rejected is unchanged (39% and 25% of Sonnet trials here,
  44% and 48% on the fourth set). The cheaper fix would be fewer rejections; that is a
  change to the answerer's first attempt and was not tried.
- Judge and answerer are both Claude models, and the judge sees the reference.
- Costs are API-equivalent through the Claude Code login.

## Reproduce

    make eval-heldout5 MODEL=claude-sonnet-5-5 OUT=runs/h5-sonnet.json   # about 10 min
    make eval-heldout5 MODEL=claude-haiku-5-5  OUT=runs/h5-haiku.json
    uv run lma eval-repeats  runs/h5-sonnet.json runs/h5-haiku.json
    uv run lma eval-judge    runs/h5-sonnet.json runs/h5-haiku.json
    make eval-paths                                    # offline, on the committed files
