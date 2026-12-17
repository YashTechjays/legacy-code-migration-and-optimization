# Path checks: the route to the answer, scored from the saved tool calls (17 Dec 2026)

Decision record: D37 in [DECISIONS.md](../../../../DECISIONS.md). Rules and their reasons:
[lma/evals/paths.py](../../../../lma/evals/paths.py). Tables for every file:
[tables.md](tables.md); numbers: [paths.json](paths.json).

    make eval-paths      # offline: no model, no graph, no checkout

## What is checked

`lma eval` saves, with every trial, the tool calls in order (name, arguments, error, number
of evidence spans), the files the tools returned and the number of calls of each answerer
attempt. Nine rules read those rows:

| Asked of the route | Rule | Passes when |
|---|---|---|
| The right tools? | `allowed` | no call to a tool outside the worker's list |
| | `reached_source` | every file the ground truth says must be cited was returned by a tool |
| | `searched_before_none` | a "nothing / unknown" case got at least one retrieval call |
| | `expected_tools` | every tool the case lists in `expect_tools` was called (fourth and fifth held-out set) |
| A sensible order? | `skill_first` | a how-to guide (`load_skill`), when used, is loaded before the first retrieval call of that attempt |
| No repeated steps? | `no_repeat` | no identical call (tool + arguments) twice in one attempt; the loop guard blocked nothing |
| | `no_redo_on_retry` | the retry after a rejected citation check makes no call the first attempt already made (trials with a retry) |
| No wasted steps? | `no_error` | no call was rejected or failed |
| | `within_budget` | at most 12 tool calls (the worker's turn limit, `LMA_MAX_AGENT_TURNS`) |

A trial passes when every rule that applies to it passes. The rules do not change whether
an answer passes.

**What was changed after the first scoring, and why.** The first seven rules and the budget
of 12 were written before any result was scored (17 Dec). Two things were added since:

- `expected_tools` (D38). On the fourth held-out set the lists were written **after** its
  runs, so there the rule describes and does not predict. On the fifth set they were
  written and committed before any run.
- **The split by attempt (18 Dec, D39).** The first version read both answerer attempts as
  one list, so a retry that searched again counted as "the agent makes the same call
  twice". Read one attempt at a time, an identical call inside an attempt happens in 3 of
  1,289 trials here. `no_repeat` and `skill_first` now read one attempt at a time and
  `no_redo_on_retry` holds the retry case. A trial that failed the old `no_repeat` fails one
  of the two rules now: the total of the general rules moved from 806 to 807.

## Result on the committed held-out runs of the full agent, first to fourth set

23 result files, 1,289 trials, five models. These are the runs **before** the retry change
of D39.

| Rule | Trials passed |
|---|---|
| `allowed` | 1,289 / 1,289 |
| `reached_source` | 1,057 / 1,057 |
| `searched_before_none` | 299 / 299 |
| `no_error` | 1,289 / 1,289 |
| `no_repeat` (inside one attempt) | 1,286 / 1,289 |
| `within_budget` | 1,177 / 1,289 (91%) |
| `skill_first` | 561 / 745 (75%) |
| `no_redo_on_retry` | 109 / 407 (27%) |
| **The eight general rules** | **807 / 1,289 (63%)** |
| `expected_tools` (fourth set, final agent, Sonnet + Haiku) | 93 / 96 |
| All nine rules | 758 / 1,289 (59%) |

The nine-rule total is lower mainly because it counts the 96 "before" trials of the fourth
set, run when `read_cited_source` did not exist: 72 of them fail `expected_tools` by
construction.

- **Five rules hold on the full agent.** It stays inside its tool list, always reaches the
  file that holds the answer, never answers "nothing found" without a search, no call
  errors, and inside one attempt it does not repeat itself.
- **The waste is the retry.** 407 of the 1,289 trials (32%) had their first answer rejected
  by the citation check, and in 298 of those the retry made calls the first attempt had
  already made. This is what D39 changed; see the fifth set below.
- **Guides are loaded late** in 25% of the trials that load one, and 9% of trials use more
  than 12 calls.
- **A broken path goes with a worse answer.** General rules: answers pass the code checks
  in 763 of 807 trials with a clean path (95%) and in 412 of 482 with a broken one (85%).
  All nine rules: 718 of 758 (95%) and 457 of 531 (86%).

## The retry change of D39, seen on the path

Fifth held-out set, 12 cases, three passes, expected tools written before the runs
([../week3-heldout5/](../week3-heldout5/README.md)).

| | Sonnet, before | Sonnet, after | Haiku, before | Haiku, after |
|---|---|---|---|---|
| `no_redo_on_retry` | 7/14 | 9/9 | 0/3 | 4/5 |
| Tool calls made by the retries | 45 | 0 | 6 | 1 |
| `expected_tools` | 33/36 | 33/36 | 34/36 | 34/36 |
| `skill_first` | 14/22 | 11/18 | 4/15 | 3/13 |
| Path pass, general rules | 22/36 | 29/36 | 22/36 | 25/36 |
| Path pass, all rules | 20/36 | 26/36 | 20/36 | 23/36 |
| Tool calls per trial | 5.8 | 4.4 | 5.5 | 5.8 |

The retries stop searching. What still breaks a path after the change is mostly a guide
loaded after the first search (17 of the 31 trials that load one).

## The change of D36, seen on the path

Fourth held-out set, three passes ([../week3-heldout4/](../week3-heldout4/README.md)).

| | Sonnet, before | Sonnet, after | Haiku, before | Haiku, after |
|---|---|---|---|---|
| Path pass, general rules | 24/48 | 38/48 | 32/48 | 39/48 |
| `expected_tools` | 12/48 | 47/48 | 12/48 | 46/48 |
| Path pass, all rules | 5/48 | 37/48 | 5/48 | 37/48 |
| `no_redo_on_retry` | 5/21 | 14/21 | 1/6 | 3/7 |
| `within_budget` | 40/48 | 48/48 | 40/48 | 46/48 |
| `skill_first` | 32/35 | 19/23 | 10/15 | 5/9 |
| Tool calls per trial | 8.2 | 5.7 | 7.7 | 5.5 |

With `read_cited_source` a retry less often repeats the graph searches of the first
attempt, and the agent stays inside its budget. This was not a goal of D36; the path checks were written after it.

## The weakened agent, seen on the path

Same set, Haiku, retrieval tools taken away ([../week3-weakened/](../week3-weakened/README.md)).

| | Full agent | Without `search_code` | Without `search_code`, `read_cited_source` | Without all four retrieval tools |
|---|---|---|---|---|
| `reached_source` | 42/42 | 35/42 | 33/42 | 27/42 |
| `searched_before_none` | 6/6 | 6/6 | 6/6 | 3/6 |
| `expected_tools` | 46/48 | 32/48 | 0/48 | 0/48 |
| Path pass, general rules | 39/48 | 31/48 | 28/48 | 24/48 |
| Path pass, all rules | 37/48 | 29/48 | 0/48 | 0/48 |
| Tool calls per trial | 5.5 | 6.0 | 4.8 | 2.1 |

The "right tools" rules that never fail on the full agent fail here: the file that holds
the answer was never returned in 7, 9 and 15 of 42 trials. `expected_tools` is 0 by
construction once both tools the cases name are removed; it is the one-tool run where it
measures something: it fails on the trials whose cases need `search_code`.

## Limits

- A row holds the number of evidence spans per call, not their paths. "A file is read only
  after a search returned it" cannot be checked from the saved rows.
- `reached_source` counts the evidence of the deterministic briefing nodes as well as the
  worker's own calls, so it cannot tell which of the two found the file.
- Only the fourth and fifth held-out sets list the tools they expect, and the fourth set's
  lists were written after its runs. The other sets have the general rules only.
- Two rules were re-cut after the first scoring (the split by attempt, above). The old and
  the new totals are both given; the old tables are in the git history of this folder.
- The rules were not validated against a person's judgement of a good route.
- Rows saved before 14 Dec 2026 (the 62-case runs in `../week3/` and `../week3-repeats/`)
  have no tool list and are not checked.
