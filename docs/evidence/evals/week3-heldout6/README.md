# Sixth held-out set: the final agent, run once (18 Dec 2026)

**What this is.** 12 fresh cases over the four projects
([lma/evals/heldout/heldout6.yaml](../../../../lma/evals/heldout/heldout6.yaml)), written
from the source and committed (`c4e958e`) before any agent run on them. The final agent
(prompt `answerer-v11`, seven tools) was run on them **once**: one run of three passes on
Sonnet and one on Haiku, started together. Nothing was changed because of what the run
showed, and the set will not be run again to report a number.

Every earlier held-out set was run twice (without and with the change it was written
for). This one measures no change. It is the answer to "what does the finished agent score
on questions it has never seen, with one attempt at the measurement".

    make eval-heldout6 MODEL=claude-sonnet-5-5 OUT=docs/evidence/evals/week3-heldout6/sonnet-5-5-3x12.json
    make eval-heldout6 MODEL=claude-haiku-5-5  OUT=docs/evidence/evals/week3-heldout6/haiku-5-5-3x12.json
    uv run lma eval-repeats  <the two files>      # tables.md
    uv run lma eval-judge    <the two files>      # judge-v2-opus-5-5.json
    uv run lma eval-failures <the two files>      # failures.md
    uv run lma eval-paths    <the two files>      # paths.md

The first two commands are how the result was made. Do not run them again to replace it;
the four below are offline or judge-only and give the same tables from the committed files.

## Result

| Measure | Sonnet | Haiku | No agent |
|---|---|---|---|
| Code checks, 36 trials | **34/36 (94%)** | **36/36 (100%)** | 9/36 (25%) |
| per pass | 12, 11, 11 of 12 | 12, 12, 12 | 3, 3, 3 |
| standard deviation over the 3 passes | 4.8 points | 0 | 0 |
| 95% interval (bootstrap over cases) | 83-100% | 100-100% | 0-50% |
| Judge: correct | 33/36 | 34/36 | |
| Judge: partial / incorrect | 2 / 1 | 2 / 0 | |
| Citation precision | 97% (90/93) | 96% (96/100) | |
| Cost per trial (API-equivalent) | $0.107 (per pass $0.094-0.133) | $0.008 ($0.006-0.010) | 0 |
| Mean seconds per trial | 17.7 (per pass 16.1-18.7) | 19.9 (18.9-21.8) | |
| Tool calls per trial | 4.9 | 6.4 | 0 |
| Trials retried after the citation check | 14 | 7 | |
| Path: expected tools called | 36/36 | 36/36 | |
| Path: retry did not search again | 14/14 | 7/7 | |
| Path: all rules | 25/36 | 23/36 | |

Files: [sonnet-5-5-3x12.json](sonnet-5-5-3x12.json), [haiku-5-5-3x12.json](haiku-5-5-3x12.json),
[tables.md](tables.md), [judge-v2-opus-5-5.json](judge-v2-opus-5-5.json),
[failures.md](failures.md), [paths.md](paths.md).

Judge against code checks: they agree on 69 of 72 answers (kappa 0.55). The judge never
passed an answer the code checks failed; it marked down 3 the code checks passed.

## What failed, as it came out

- **`eshop-h6-mvc-create-post`, Sonnet, 2 of 3 trials (code checks fail; judge: partial and
  incorrect).** The eShop MVC repo holds two copies of the catalog controller: the legacy
  one (`src/eShopLegacyMVC/`) and a ported one (`eShopPorted/`). Both handle POST
  /Catalog/Create and do the same thing. Sonnet read and cited only the ported copy and
  said so ("I did not read that one"). The behaviour it describes is right; the file is
  not the one a question about the legacy app is about. This is a real weakness: when the
  graph returns two handlers for one route, the agent may read one and stop. Haiku cited
  the legacy file in all three trials.
- **`demo-h6-open-invoices`, judge partial in 3 of 6 trials (code checks pass all 6).** The
  answers give the correlated subquery, the `open` filter and the month match. Two leave
  out or do not confirm the join condition, and one Haiku answer says it cannot give the
  counting logic. The regex check is too lenient to see that; the judge is the stricter
  grader here, as on the other sets.
- **Path checks:** all rules pass in 25 and 23 of 36 trials. The broken rule is almost
  always `skill_first` (a guide loaded after the first search: 9 of 18 and 12 of 18 trials
  that load one). That gap was known before this run (D39) and is still open. No retry
  searched again (21 of 21), which is the behaviour the last change was made for.

## What this run does and does not show

- It is the only result of the final agent from a single run on unseen cases. The earlier
  sets agree with it: 94-100% on the code checks, 92-94% judged correct.
- 12 cases: one case is 8 points. The Sonnet-Haiku difference (34 against 36) is one case
  and is not evidence that Haiku is better.
- The cases were written by the same author as the agent's tools, after five earlier sets;
  they lean towards the kinds of question those sets ask.
- No prompt, skill, tool or check was changed after this run. The two findings above are
  listed as known gaps in [EVALS.md](../../../../EVALS.md).
