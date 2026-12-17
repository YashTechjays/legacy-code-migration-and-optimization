# Path checks: the route to the answer, scored from the saved tool calls (17 Dec 2026)

Decision record: D37 in [DECISIONS.md](../../../../DECISIONS.md). Rules and their reasons:
[lma/evals/paths.py](../../../../lma/evals/paths.py). Tables for every file:
[tables.md](tables.md); numbers: [paths.json](paths.json).

    make eval-paths      # offline: no model, no graph, no checkout

## What is checked

`lma eval` saves, with every trial, the tool calls in order (name, arguments, error, number
of evidence spans) and the files the tools returned. Eight rules read those rows:

| Asked of the route | Rule | Passes when |
|---|---|---|
| The right tools? | `allowed` | no call to a tool outside the worker's list |
| | `reached_source` | every file the ground truth says must be cited was returned by a tool |
| | `searched_before_none` | a "nothing / unknown" case got at least one retrieval call |
| | `expected_tools` | every tool the case lists in `expect_tools` was called (fourth held-out set only) |
| A sensible order? | `skill_first` | a how-to guide (`load_skill`), when used, is loaded before the first retrieval call |
| No repeated steps? | `no_repeat` | no identical call (tool + arguments) twice; the loop guard blocked nothing |
| No wasted steps? | `no_error` | no call was rejected or failed |
| | `within_budget` | at most 12 tool calls (the worker's turn limit, `LMA_MAX_AGENT_TURNS`) |

A trial passes when every rule that applies to it passes. The seven general rules and the
budget of 12 were written before any result was scored with them, and were not changed
afterwards. They do not change whether an answer passes.

`expected_tools` was added later the same day (D38). Each of the 16 cases of the fourth
held-out set now lists the tool without which its ground truth cannot be reached: a
statement detail the graph does not hold needs `read_cited_source` (12 cases), a list over
a whole repo or a "nothing exists" answer needs `search_code` (5 cases; one needs both).
The lists were written **after** the runs on that set, by someone who had seen the saved
tool calls, so this rule is a description checked against the runs, not a prediction.

## Result on every committed held-out run (full agent)

23 result files, 1,289 trials (first to fourth held-out set, five models).

| Rule | Trials passed |
|---|---|
| `allowed` | 1,289 / 1,289 |
| `reached_source` | 1,057 / 1,057 |
| `searched_before_none` | 299 / 299 |
| `no_error` | 1,289 / 1,289 |
| `within_budget` | 1,177 / 1,289 (91%) |
| `no_repeat` | 988 / 1,289 (77%) |
| `skill_first` | 462 / 745 (62%) |
| **The seven general rules** | **806 / 1,289 (63%)** |
| `expected_tools` (fourth set, final agent, Sonnet + Haiku) | 93 / 96 |
| All eight rules | 757 / 1,289 (59%) |

The eight-rule total is lower mainly because it counts the 96 "before" trials of the fourth
set, run when `read_cited_source` did not exist: 72 of them fail `expected_tools` by
construction.

- **Four rules never fail on the full agent.** It stays inside its tool list, always reaches
  the file that holds the answer, never answers "nothing found" without a search, and no
  call errors. These rules are guards: the weakened agent below breaks two of them.
- **Three rules fail often, and they are real waste.** In 23% of trials the agent makes the
  same call twice (the loop guard only blocks the third). In 38% of the trials that load a
  guide, the guide is loaded after the first search, so the first searches ran without it.
  9% of trials use more than 12 calls.
- **A broken path goes with a worse answer.** Seven general rules: answers pass the code
  checks in 762 of 806 trials with a clean path (95%) and in 413 of 483 with a broken one
  (86%). All eight rules: 717 of 757 (95%) and 458 of 532 (86%).

## The change of D36, seen on the path

Fourth held-out set, three passes ([../week3-heldout4/](../week3-heldout4/README.md)).

| | Sonnet, before | Sonnet, after | Haiku, before | Haiku, after |
|---|---|---|---|---|
| Path pass, seven general rules | 24/48 | 38/48 | 32/48 | 39/48 |
| `expected_tools` | 12/48 | 47/48 | 12/48 | 46/48 |
| Path pass, all eight rules | 5/48 | 37/48 | 5/48 | 37/48 |
| `no_repeat` | 32/48 | 41/48 | 43/48 | 44/48 |
| `within_budget` | 40/48 | 48/48 | 40/48 | 46/48 |
| `skill_first` | 27/35 | 19/23 | 10/15 | 5/9 |
| Tool calls per trial | 8.2 | 5.7 | 7.7 | 5.5 |

With `read_cited_source` the agent stops repeating graph searches for a detail the graph
does not hold. This was not a goal of D36; the path checks were written after it.

## The weakened agent, seen on the path

Same set, Haiku, retrieval tools taken away ([../week3-weakened/](../week3-weakened/README.md)).

| | Full agent | Without `search_code` | Without `search_code`, `read_cited_source` | Without all four retrieval tools |
|---|---|---|---|---|
| `reached_source` | 42/42 | 35/42 | 33/42 | 27/42 |
| `searched_before_none` | 6/6 | 6/6 | 6/6 | 3/6 |
| `expected_tools` | 46/48 | 32/48 | 0/48 | 0/48 |
| Path pass, seven general rules | 39/48 | 31/48 | 28/48 | 24/48 |
| Path pass, all eight rules | 37/48 | 29/48 | 0/48 | 0/48 |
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
- Only the 16 cases of the fourth held-out set list the tools they expect, and those lists
  were written after the runs. The other sets have the general rules only.
- The rules were not validated against a person's judgement of a good route.
- Rows saved before 14 Dec 2026 (the 62-case runs in `../week3/` and `../week3-repeats/`)
  have no tool list and are not checked.
