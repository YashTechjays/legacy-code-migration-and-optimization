# Week 3 evals, part 3: a prompt change the held-out set rejected (17 Dec 2026)

Decision record: D35 in [DECISIONS.md](../../../../DECISIONS.md). Follow-up that fixed the cause:
[../week3-heldout4/README.md](../week3-heldout4/README.md). Parts 1 and 2:
[../week3-heldout/README.md](../week3-heldout/README.md),
[../week3-heldout2/README.md](../week3-heldout2/README.md).

## In one paragraph

The top failure category was `left_out`: the answer skips a part of the question. A
completeness rule in the answerer prompt looked like the fix, and on the dev set it looked
good (53 to 56 of 62, `left_out` 5 to 2). On a fresh held-out set, written and committed
before the prompt changed, it changed nothing (Sonnet 43 to 43 of 48, Haiku 42 to 43) and
cost 33% to 64% more per answer. The change was reverted. Reading the failed trials then
showed the real cause: the graph does not hold what these questions ask for, so no wording
of the prompt could have fixed it.

## The set

[lma/evals/heldout/heldout3.yaml](../../../../lma/evals/heldout/heldout3.yaml): 16 fresh cases over the four
projects, committed in 12ce022 before any run and before the prompt was touched. Most
questions have several parts (several writes, steps or places) and the checks ask for every
part, because the judge showed in part 2 that three checks accepted a right but incomplete
answer. A unit test checks that each reference answer passes its own regex checks. The
no-agent baseline passes 3 of 48, so this is the hardest of the three held-out sets
(first set 20%, second 38%, this one 6%).

## Before and after, three passes each

Tables: [tables-before.md](tables-before.md), [tables-rejected-v9.md](tables-rejected-v9.md).
Failures: [failures-before.md](failures-before.md),
[failures-rejected-v9.md](failures-rejected-v9.md).

| | Sonnet, prompt v8 | Sonnet, prompt v9 | Haiku, prompt v8 | Haiku, prompt v9 |
|---|---|---|---|---|
| Trials passed | 43/48 | 43/48 | 42/48 | 43/48 |
| Cases right in all 3 passes | 13/16 | 13/16 | 12/16 | 13/16 |
| Failures in category `left_out` | 4 | 3 | 6 | 5 |
| Failures in category `hallucinated` | 1 | 2 | 0 | 0 |
| Trials that needed the retry | 15 | 25 | 10 | 20 |
| Cost per trial (API-equivalent) | $0.138 | $0.184 | $0.011 | $0.018 |
| Mean seconds per trial | 18.7 | 20.9 | 25.0 | 33.4 |

The same change on the dev set (one Haiku pass, 62 cases): 53 to 56 passed, `left_out` 5 to
2, retries 15 to 30, two answers rejected for an invalid citation (none before), cost $0.83
to $1.10 ([rejected-v9-dev-set-haiku-5-5-1x62.json](rejected-v9-dev-set-haiku-5-5-1x62.json);
the "before" pass is in part 2).

- **No gain on held-out data.** One trial out of 96 is far inside the noise (the 95%
  interval of each row is about 75-100%).
- **A real cost.** Retries went from 25 to 45 of 96 trials: a longer answer has more lines
  that can fail the citation check.
- **The dev set alone would have shipped it.** Three more passes and three fewer `left_out`
  on dev is what a tuned prompt looks like on the set it was tuned for.

## What v9 was

Prompt `answerer-v9` added one rule (and reworded "be brief"): split the question into its
parts, give every part a cited bullet or "unknown", list all writes, tables and steps the
evidence shows including the conditional ones, and read the question again before finishing.
It is not in the code: `lma/agents/prompts.py` is back at `answerer-v8`. The saved rows carry
`prompt_version` so the two sets of runs cannot be mixed up.

## The root cause, found after the revert

The failed trials are concentrated on four cases, before and after:
`osc-h3-create-account`, `osc-h3-change-password`, `osc-h3-manufacturer-delete`,
`orchard-h3-forms-signout`. In every one the missing fact is something the tools cannot
return:

- **The graph keeps one write edge per function and table.** `create_account.php` writes
  `customers` twice (insert at line 182, update of `customers_default_address_id` at 211).
  `find_db_usage` returns only line 182 for that page. The second write does not exist for
  the agent.
- **The graph has no column names and no statement text.** `customers_password` and
  `manufacturers_id = ''` are in the source line, not in the graph. The agent says so itself:
  "The statement text ... isn't in the graph, so I can't say which columns they set."
- **The answerer has no tool that reads a source line.** `read_source` exists in the MCP
  server but is not among the six tools the workflow workers get.

So the answers were not careless; they were correct about what the graph shows and said
"unknown" for the rest, which is what rule 3 of the prompt asks for.

**The failure category was wrong too.** `left_out` means "the tools returned the file, the
answer did not state the fact". That rule works on files, and here the tools returned the
right file without the fact in it. These trials belong in a category of their own
(evidence not retrievable). `lma/evals/failures.py` cannot tell the two apart yet, because a
saved row keeps the paths the tools returned and not their text.

## What comes next (not done)

1. Graph: one READS / WRITES edge per statement, with the columns sqlglot already parses.
2. Or the cheaper step: give the answerer `read_source`, limited to lines the graph cites.
3. Failure categories: keep tool result text in the saved row, split `left_out`.

Each is a tool or graph change, so each needs a fourth set of fresh held-out cases first.

## The judge on this set

Same frozen judge (claude-opus-5-5, prompt judge-v2) on the 96 answers of the two "before"
runs ([judge-v2-opus-5-5.json](judge-v2-opus-5-5.json)).

| Model | Code checks passed | Judge: correct | Judge: partial | Judge: incorrect |
|---|---|---|---|---|
| claude-sonnet-5-5 | 43/48 | 22 | 26 | 0 |
| claude-haiku-5-5 | 42/48 | 20 | 27 | 1 |

Agreement with the code checks: 53% (51/96), kappa 0.14. 44 answers pass the checks and are
partial for the judge; 1 goes the other way.

- **The code checks overstate this set by a factor of two:** 89% by the checks, 44% correct
  by the judge. The human review in part 2 found the same direction (the checks are the
  lenient rater, the judge the strict one).
- **The judge's reasons are the root cause again.** Typical verdicts: "hedges on the column
  names", "the customers update in the edit path is not stated", "leaves out the
  manufacturers and manufacturers_info deletes". The answer names the tables and lines the
  graph has and says "unknown" for what it does not have. 11 of the 16 cases have at least
  one partial verdict; six cases are partial in all six trials.
- **So the honest reading of this set** is not "88-90% correct". It is: the agent finds the
  right place nearly every time and cannot yet give statement-level detail.

A blind sheet of 12 of these answers, with no label suggested by a model and no verdict
shown, is ready for a person: [blind-labels-12.csv](blind-labels-12.csv).

    uv run lma eval-labels docs/evidence/evals/week3-heldout3/blind-labels-12.csv \
      --judge docs/evidence/evals/week3-heldout3/judge-v2-opus-5-5.json

## Regression floors

The two "before" runs are the current state of the code (prompt v8) and have floors in
`lma/evals/gate.yaml`. `make eval-replay` now includes this folder.

## Spend

All through the Claude Code login, API-equivalent, not charged: Sonnet 6.63 + 8.83, Haiku
0.53 + 0.87, dev pass 1.10, judge 1.87. No real money.

## Commands

    make eval-heldout3 MODEL=claude-sonnet-5-5     # 16 cases, 3 passes
    make eval-replay                               # offline rescoring, all three sets
    make eval-gate
