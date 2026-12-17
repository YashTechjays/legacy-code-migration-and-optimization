# The weakened-agent test: do the evals notice a broken agent? (17 Dec 2026)

Decision record: D37 and D38 (run C) in [DECISIONS.md](../../../../DECISIONS.md).

## In one paragraph

An eval that gives a broken agent the same score as a working one measures nothing. So the
agent was broken on purpose: the smallest model, with its retrieval tools taken away, on
the same 16 held-out cases and three passes as the full agent. The code checks fall from
47 of 48 trials to 16 and to 11; the judge falls from 46 of 48 answers correct to 9 and to
5; the path checks see that the file holding the answer was never reached. The evals
notice, and the score falls in steps with how much is taken away: one tool removed gives
38 of 48 (run C, added later the same day). One part of the test did not show a drop: a smaller model alone, with every tool,
scores the same as a larger one on this set.

## What was weakened

- **Set:** [lma/evals/heldout/heldout4.yaml](../../../../lma/evals/heldout/heldout4.yaml), 16
  cases, three passes. The full-agent rows are the committed runs of the same day and the
  same code ([../week3-heldout4/](../week3-heldout4/README.md), prompt `answerer-v10`).
- **Model:** `claude-haiku-5-5`, the smallest model the agent runs on.
- **Tools taken away** with the new `lma eval --without-tool` (the MCP server does not
  expose them, so the model cannot see or call them):
  - run C: `search_code` only (one tool);
  - run A: `search_code` and `read_cited_source` (search and source reading);
  - run B: those two and `find_db_usage`, `get_neighbourhood` (every retrieval tool; only
    `find_cross_repo_links`, `analyze_report` and `load_skill` are left).
- **Not changed:** prompts, the deterministic briefing the graph nodes write before the
  model runs, the citation check, the answer checks, the judge and its rubric.

## Result

| Measure | Sonnet, full agent | Haiku, full agent | Haiku, run A | Haiku, run B | No agent |
|---|---|---|---|---|---|
| Code checks: trials passed | 48/48 | 47/48 (98%) | 16/48 (33%) | 11/48 (23%) | 9/48 (19%) |
| 95% interval (bootstrap over cases) | 100-100% | 94-100% | 12-58% | 6-46% | 0-44% |
| Per-pass minimum to maximum | | 94-100% | 31-38% | 19-25% | 19-19% |
| Cases right in all 3 passes | 16/16 | 15/16 | 5/16 | 3/16 | 3/16 |
| Judge: answers correct | 48/48 | 46/48 | 9/48 | 5/48 | not judged |
| Judge: partial / incorrect | 0 / 0 | 1 / 1 | 30 / 9 | 36 / 7 | |
| Path: file with the answer reached | 42/42 | 42/42 | 33/42 | 27/42 | |
| Tool calls per trial | 5.7 | 5.5 | 4.8 | 2.1 | 0 |
| Cost per trial (API-equivalent) | $0.126 | $0.008 | $0.007 | $0.005 | 0 |

Files: [haiku-5-5-no-search-no-read-3x16.json](haiku-5-5-no-search-no-read-3x16.json),
[haiku-5-5-no-retrieval-3x16.json](haiku-5-5-no-retrieval-3x16.json); spread
[tables-no-search-no-read.md](tables-no-search-no-read.md),
[tables-no-retrieval.md](tables-no-retrieval.md); failure categories
[failures-no-search-no-read.md](failures-no-search-no-read.md),
[failures-no-retrieval.md](failures-no-retrieval.md); judge verdicts
[judge-v2-opus-5-5.json](judge-v2-opus-5-5.json); path checks
[../week3-paths/tables.md](../week3-paths/tables.md).

How to read it:

- **The drop is far outside the noise.** The intervals of the full agent (94-100%) and of
  either weakened run (12-58%, 6-46%) do not overlap, and every single pass of a weakened
  run is below every pass of the full agent.
- **Each measure sees it on its own.** Code checks, judge and path checks all fall, so the
  result does not rest on one grader.
- **The weakened agent mostly gives up honestly.** 11 and 15 of its failures are `gave_up`
  ("the graph does not establish the run time, so it is unknown"), 20 and 14 are `left_out`.
  The judge rates 66 of the 96 answers partial and 16 incorrect: it does not invent much,
  it just cannot find the detail.
- **With no retrieval tool the agent is no better than no agent:** 11 of 48 against 9 of 48
  for the deterministic briefing alone. What the agent adds is what the tools let it find.
- **The code checks are again the lenient grader.** They pass 27 of the 96 weakened answers;
  the judge accepts 14 of those 27 and none of the other 69 (agreement 86%, kappa 0.61).

## One tool removed (run C)

Haiku without `search_code` only, same set, three passes
([haiku-5-5-no-search-3x16.json](haiku-5-5-no-search-3x16.json),
[tables-no-search.md](tables-no-search.md), [failures-no-search.md](failures-no-search.md),
[judge-v2-opus-5-5-no-search.json](judge-v2-opus-5-5-no-search.json)).

| Measure | Full agent | C: no search | A: no search, no source reading | B: no retrieval tool | No agent |
|---|---|---|---|---|---|
| Code checks: trials passed | 47/48 (98%) | 38/48 (79%) | 16/48 (33%) | 11/48 (23%) | 9/48 (19%) |
| 95% interval (bootstrap over cases) | 94-100% | 60-96% | 12-58% | 6-46% | 0-44% |
| Per-pass minimum to maximum | 94-100% | 75-81% | 31-38% | 19-25% | 19-19% |
| Cases right in all 3 passes | 15/16 | 12/16 | 5/16 | 3/16 | 3/16 |
| Judge: answers correct | 46/48 | 36/48 | 9/48 | 5/48 | not judged |
| Path: file with the answer reached | 42/42 | 35/42 | 33/42 | 27/42 | |
| Path: expected tools called | 46/48 | 32/48 | 0/48 | 0/48 | |

- **The score falls in steps.** Each tool taken away costs trials, on the code checks and
  on the judge. An eval that only told "works" from "does not work at all" would not show
  the middle step.
- **Run C is a smaller drop, and less certain.** Every pass of run C (75-81%) is below
  every pass of the full agent (94-100%), but the bootstrap intervals over 16 cases touch
  (60-96% against 94-100%).
- **Why search matters less than source reading here:** the deterministic briefing already
  names the files for most cases, so the agent can still read them. 8 of the 10 failures
  are `gave_up`, on the questions that need a search over a whole repo (the Orchard cases).
- Judge against code checks on run C: 96% agreement (46/48), kappa 0.88.

## Model against tools: a two-by-two (added 18 Dec, D39)

The same weakening on the larger model
([sonnet-5-5-no-search-no-read-3x16.json](sonnet-5-5-no-search-no-read-3x16.json),
[tables](tables-sonnet-no-search-no-read.md),
[failures](failures-sonnet-no-search-no-read.md)), so the effect of the model and the
effect of the tools can be read apart:

| Code checks, 48 trials | All tools | Without search and source reading | Lost with the tools |
|---|---|---|---|
| Sonnet | 48 (100%) | 19 (40%, interval 19-65%) | 29 |
| Haiku | 47 (98%) | 16 (33%, interval 12-58%) | 31 |
| Lost with the smaller model | 1 | 3 | |

| Judge: answers correct, of 48 | All tools | Without search and source reading |
|---|---|---|
| Sonnet | 48 | 8 ([verdicts](judge-v2-opus-5-5-sonnet-no-search-no-read.json)) |
| Haiku | 46 | 9 |

- **The tools decide the score, the model does not.** Taking two tools away costs 29 to 31
  trials; changing Sonnet for Haiku costs 1 to 3, inside the run-to-run spread, with the
  tools and without them.
- So on this set "a smaller model" is not a weakened agent, and the evals say so the same
  way at both tool levels. The drop the weakened-agent test looks for comes from the tools.

## What this test did not show

- **Model size alone does not move the score on this set** (the two-by-two above). The set
  is answerable by the smallest model once the tools return the source. On the first held-out set the models did differ (Opus 75/75, Haiku
  68/75, Sonnet 58/75), but not in order of size. So these evals separate a working
  harness from a broken one; they do not rank models by size.
- **One set, 16 cases.** It was chosen because the full agent's numbers on it are from the
  same day and code. The set is about statement details, where source reading matters most;
  the drop on other question types was not measured.
- **Only tool removal was tried, always on the smallest model.** Other ways to break the agent (a worse prompt, no
  briefing, no citation retry) were not run.
- The judge is a Claude model grading Claude answers, with the reference in hand.

## Reproduce

    make eval-weakened OUT=runs/weak-a.json                                   # run A, about 16 min
    make eval-weakened WITHOUT=search_code OUT=runs/weak-c.json               # run C
    make eval-weakened WITHOUT="search_code read_cited_source find_db_usage get_neighbourhood" OUT=runs/weak-b.json
    uv run lma eval-repeats  runs/weak-a.json        # spread and intervals
    uv run lma eval-failures runs/weak-a.json        # failure categories
    uv run lma eval-judge    runs/weak-a.json        # LLM judge
    make eval-paths                                  # path checks, offline, on the committed files

The live runs need `make up`, the four projects ingested and the Claude Code login. Costs
are API-equivalent through that login ($0.56 for runs A and B, $1.73 for their judge; $0.33 for run C, $0.87 for its judge).
