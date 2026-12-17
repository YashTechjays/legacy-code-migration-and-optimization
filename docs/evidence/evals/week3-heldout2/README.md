# Week 3 evals, part 2: a fresh held-out set, a rule change measured on it, replay and gate (15 Dec 2026)

Part 1 is [../week3-heldout/README.md](../week3-heldout/README.md). This part closes what
part 1 left open. Every number comes from a file in this folder; the commands are at the end.

## Reproduce it without a model, a graph or a checkout

    make eval-replay     # scores every committed held-out answer again with today's checks
    make eval-gate       # fails when a committed result is below its floor

Both read only the JSON files in `docs/evidence/evals/`. The gate also runs inside
`make verify` (`test_committed_results_stay_above_the_gate`). `make eval-smoke` is the live
version: five demo questions on Haiku, about two minutes, needs `make up`.

## Why a second held-out set

The first set stopped being clean: fix 2 of part 1 was chosen after its failures were seen.
`lma/evals/heldout/heldout2.yaml` holds 16 new cases over the same four projects. It was committed
(`0174a1a`) before the citation check changed again (`20b92b8`), and its ground truth was
written from the source first. A unit test checks that no id or question repeats across the
three sets and that every expected path exists.

## What changed in the code (decision D34)

| Change | Why |
|---|---|
| After the retry, an uncited line that limits or doubts the answer is kept, marked `Not verified (no citation):`. A plain uncited claim is still removed. | Fix 2 deleted caveats too ("possible, not proven"), which left a more confident answer than the agent wrote. |
| A line that ends in a colon inside bold marks is a heading, not a claim. | Fix 2 removed such headings and left their bullets without a title. |
| An answer with no claim that says nothing was found is accepted without a citation, if the worker made at least one search call. | "Nothing found" has nothing to cite. Haiku's three such answers in part 1 were rejected for it. |

## Result: before and after on the fresh set, three passes each

"As run" is the pass flag saved by the run. "Checks now" is the same answers scored by
`lma eval-replay` after one faulty check of mine was corrected (next section).

| Model | Rule | Trials passed, as run | Checks now | Right in all 3 passes | Retries | Cost per trial |
|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | before | 46/48 | 46/48 | 14/16 | 20 | $0.135 |
| claude-sonnet-5-5 | after | 46/48 | 48/48 | 16/16 | 15 | $0.105 |
| claude-haiku-5-5 | before | 47/48 | 47/48 | 15/16 | 15 | $0.011 |
| claude-haiku-5-5 | after | 45/48 | 45/48 | 14/16 | 9 | $0.009 |
| claude-opus-5-5 | after | 46/48 | 46/48 | 15/16 | 11 | $0.231 |
| no-agent baseline | | 18/48 | | 6/16 | | 0 |

Tables with intervals: [tables-before-2-models.md](tables-before-2-models.md),
[tables-after-3-models.md](tables-after-3-models.md). Costs are API-equivalent through the
Claude Code login, not money charged.

How to read it:

- **No model moved by more than the noise.** Part 1 measured about five trials of
  run-to-run spread on 75; here a difference of two on 48 says nothing. The claim this run
  supports is "the rule change did no measurable harm", not "it improved the score".
- **What the rule did, counted from the traces.** Answers with no citation at all: Sonnet 1
  before (rejected) and 5 after (all 5 correct "nothing found" answers); Opus 2 after, both
  correct; Haiku 2 after, 1 correct. Retries fell from 20 to 15 for Sonnet and from 15 to 9
  for Haiku. One caveat was kept with the label (Haiku, `osc-h2-login-content-modules`);
  four plain uncited lines were removed in the three "after" runs together.
- **What the rule cost.** One Haiku trial (`osc-h2-manufacturer-clicks`, pass 2) answered
  "nothing found" after three searches, and the question has an answer
  (`redirect.php:43`). Before the change that answer would have been sent back for a retry;
  now it was accepted on the first attempt. One in 144 trials. The safer design is to give a
  "nothing found" answer one more search before accepting it; that is the next change, and
  it needs new held-out cases first.
- **The other failures are real misses.** Opus twice and (before the change) Sonnet once
  answered the Edit-form question without the redirect to Index; Haiku left routes out of
  a list of six.
- **This set is easier than the first.** The no-agent baseline passes 38% here against 20%
  on the first set: several questions can be answered from the briefing alone. The models
  are near the top of the scale, so the set cannot show an improvement, only a drop.

## A check of mine was wrong, and the replay showed it

`orchard-h2-msmq` forbade the text `MessageQueue.Send`. Two correct Sonnet answers ("no MSMQ
usage was found (searched: ..., MessageQueue.Send Receive ...)") matched it in their list of
search terms and failed. The check now skips a line that reports what was searched. This is
a change to a held-out check after a run, so both counts are shown everywhere above, and
[replay.md](replay.md) lists the two trials that changed.

## Checks tightened on the first set

The judge of part 1 found answers that passed while saying something false. Three cases of
`heldout.yaml` got a `must_not_include` for the false statement. The saved answers scored
again ([../week3-heldout/replay-tightened-checks.md](../week3-heldout/replay-tightened-checks.md)):

| Run (first set, 75 trials) | Passed when run | Passed with the tightened checks |
|---|---|---|
| Opus, first run | 75 | 75 |
| Gemini 3.8 Flash, first run | 75 | 75 |
| Haiku, first run | 68 | 64 |
| Sonnet, first run | 58 | 56 |
| Sonnet after fix 1 | 59 | 57 |
| Haiku after fix 1 | 63 | 58 |
| Sonnet after fix 2 | 74 | 73 |
| Haiku after fix 2 | 66 | 60 |

The model ranking does not change. Most of the newly failed answers say the installer does
not write the `administrators` table. The cause is in the graph, not only in the model:
`install_4.php` reaches its table names through an include the PHP adapter cannot resolve,
so the graph holds no write edge for it. That is a product gap this eval found; it is not
fixed here.

## Failure categories on the 62-case dev set

Week 2 asked for categories with counts on the main set. One pass of Haiku on all 62 cases
with the current code ([failures-dev-set-haiku.md](failures-dev-set-haiku.md)): 53 of 62
passed (no-agent baseline 8 of 62).

| Category | Count |
|---|---|
| left_out (the tools returned the file, the answer did not state the fact) | 5 |
| hallucinated | 2 |
| gave_up | 1 |
| wrong_tool | 1 |
| uncited_claim, looped, bad_arguments | 0 |

`uncited_claim`, 19 of 24 failures in the first run of part 1, is at 0 here and at 0 of the
5 failed trials on the fresh set. The largest category is now `left_out`: the evidence was
retrieved and the answer skipped part of it (a table in a list of seven, a route in a list
of six). That is the next thing to work on, and it is a prompt or skill change, so it
belongs on the dev set.

The category rules changed in two ways on 15 Dec: an answer rejected for having no citation
at all counts as `uncited_claim` (it was `unclassified`), and `gave_up` is read from how the
answer opens (nearly every answer ends with an "Unknown / unresolved" list, which made the
old rule fire on complete answers). `lma eval-failures` now scores with the current checks.

## The judge on the fresh set

Same judge as part 1 (claude-opus-5-5, prompt judge-v2, frozen), on the 144 answers of the
three "after" runs ([judge-v2-opus-5-5.json](judge-v2-opus-5-5.json)).

| Set | Answers | Agreement with code checks | Cohen's kappa | Code pass, judge fail | Code fail, judge pass |
|---|---|---|---|---|---|
| first set, Sonnet + Haiku (part 1) | 150 | 62% | 0.01 | 41 | 16 |
| fresh set, Opus + Sonnet + Haiku | 144 | 83% (119/144) | 0.24 | 25 | 0 |

| Model | Code checks passed | Judge: correct | Judge: partial | Judge: incorrect |
|---|---|---|---|---|
| claude-opus-5-5 | 46/48 | 40 | 8 | 0 |
| claude-sonnet-5-5 | 48/48 | 37 | 11 | 0 |
| claude-haiku-5-5 | 45/48 | 37 | 11 | 0 |

- **"Code fail, judge pass" went from 16 to 0.** Those 16 were correct answers that the
  citation check rejected for one uncited line. With the drop rule (D33) and the rules of
  D34 that kind of rejection did not occur in these 144 answers, and every answer the code
  checks failed, the judge failed too.
- **No answer was judged incorrect**, against 5 in part 1.
- **The 25 "partial" verdicts sit on three questions**: the Edit-form post (9 of 9 answers),
  the Web Forms routes (9 of 9) and the WCF FindCatalogItem (6 of 9). The regex checks ask
  for the key terms; the judge wants every step (the validity check, all six routes, both
  lookups). So the remaining disagreement is one-sided and has a known cause: the checks of
  those three cases accept an answer that is right but incomplete.
- Agreement is still not validation. Kappa 0.24 is low, the judge shares a vendor with the
  answerers, and the only human check is the non-blind review below.

## Label sheet: human review (16 Dec, not blind)

Sheet: [../week3-heldout/human-labels-30.csv](../week3-heldout/human-labels-30.csv), on first-set answers.

**Human review, 16 Dec 2026 (not blind).** The 30 answers were first labelled by a model
(column `suggested_by_claude`, with a reason per row). The project owner then reviewed the
30 suggestions and confirmed all of them without a change; those are the `human` column.
The reviewer saw the suggestion while deciding, so this is weaker than blind labelling and
it leans towards the model's view.

| Compared with the reviewed labels | Agreement | Cohen's kappa | Where they split |
|---|---|---|---|
| Judge (claude-opus-5-5, judge-v2) | 73% (22/30) | 0.47 | 8 answers the reviewer passed and the judge failed; none the other way |
| Code checks | 77% (23/30) | 0.13 | 6 answers the checks passed and the reviewer failed; 1 the other way |

- The judge never passed an answer the reviewer failed: it is the stricter rater. All 7
  answers the reviewer failed, the judge failed too.
- The code checks passed 6 of those 7. So the regex checks are the lenient rater, and they
  are what overstates a score.
- The sheet over-samples disagreements (15 of 30). Weighted back to all 150 judged answers
  (57 where judge and checks differ, 93 where they agree), the estimated human-judge
  agreement is 80%.

## Model swap to another vendor: GPT (16 Dec 2026)

`gpt-6.2-sol` through the generic worker (LangGraph ReAct), same tools, same prompts, same
checks, nothing tuned for it. Tables: [tables-after-4-models.md](tables-after-4-models.md).

| Model | Worker | Trials passed | 95% interval | Right in all 3 passes | Citation precision | Cost per trial | Median seconds |
|---|---|---|---|---|---|---|---|
| claude-sonnet-5-5 | Claude Agent SDK | 48/48 (46 as run) | 100-100% | 16/16 | 78% | $0.105 | 11.4 |
| claude-opus-5-5 | Claude Agent SDK | 46/48 | 88-100% | 15/16 | 82% | $0.231 | 14.6 |
| claude-haiku-5-5 | Claude Agent SDK | 45/48 | 83-100% | 14/16 | 86% | $0.009 | 16.4 |
| gpt-6.2-sol | generic | 45/48 | 81-100% | 15/16 | 97% | $0.079 | 19.2 |
| no-agent baseline | none | 18/48 | 19-62% | 6/16 | - | 0 | - |

- **The agent survives the swap.** GPT lands inside the interval of every Claude model on
  this set, and on the first set it passes 70 of 74 (details in
  [../week3-heldout/README.md](../week3-heldout/README.md)).
- **Its three failures are one case, three times:** `eshop-h2-mvc-edit-post`. The answer
  never cites `CatalogController.cs`. This is the same case on which Opus failed twice, so
  it is the hardest case of the set and not a GPT quirk.
- **No retry in 122 trials on the two sets.** GPT's first answer always passed the citation
  check, and it cites fewer files per answer (108 cited files in 48 answers against 170-181
  for the Claude models), which is why its citation precision is the highest.
- **All 7 failures on the two sets are `left_out`**, the same top category as on the dev
  set ([failures-gpt.md](failures-gpt.md)).
- **Judge on GPT's 48 answers** ([judge-v2-opus-5-5-gpt.json](judge-v2-opus-5-5-gpt.json)):
  42 correct, 5 partial, 1 incorrect; agreement with the code checks 85% (41/48), kappa
  0.15. Here the judge and the answerer are from different vendors. In 2 of the 3
  `eshop-h2-mvc-edit-post` trials the judge passed an answer the citation check failed.
- **Limits:** GPT ran through a different worker than Claude, so model and loop are not
  separated. The first set was no longer clean when GPT ran on it.
- Regression floor added to `lma/evals/gate.yaml`.

## What this still does not show

- Gemini has no full run on this set. On 16 Dec gemini-3.8-flash passed 17 of 17 trials
  (16 cases once, one twice; $1.37 of real money) and then the API returned a billing error
  (HTTP 402); a retry failed the same way on its first call. One pass is not comparable with
  the three-pass rows, so it is in no table and has no gate floor
  ([after-gemini-3.8-flash-3x16.json](after-gemini-3.8-flash-3x16.json), 17 trials before the billing error). GPT has no "before" run either, so its row is a level, not a comparison.
- Opus has no "before" run on this set, so its row is a level, not a comparison.
- The judge and the suggested labels come from the same vendor as the answering models. The
  human check is one person confirming a model's suggestions, not blind labels, and it covers
  first-set answers only.
- 16 cases, three passes. An interval of 88-100% is the honest size of what is known.
- Claude runs through the Agent SDK worker and Gemini through the generic worker. A Claude
  model cannot run through the generic worker here, and GPT only through it (no API key, login only), so model and
  loop are not separated.

## Spend (this part)

| Run | Trials | USD (API-equivalent, not charged) |
|---|---|---|
| Sonnet, Haiku before the change | 96 | 6.47 + 0.55 |
| Sonnet, Haiku, Opus after the change | 144 | 5.06 + 0.43 + 11.08 |
| Haiku on the 62-case dev set | 62 | 0.83 |
| Judge on the fresh set | 144 verdicts | 2.71 |

Total $27.13 API-equivalent through the Claude Code login, plus $0.78 for the judge on GPT's
answers.

Real money, OpenAI, 16 Dec: $10.06 ($0.11 smoke run, $3.79 fresh set, $4.50 + $1.66 first
set; both first-set runs stopped at their cost cap). Google, 16 Dec: $1.37 (the partial
Gemini run).

## Commands

    make eval-heldout2 MODEL=claude-sonnet-5-5            # 16 cases, 3 passes
    uv run lma eval-replay <result.json>... [--strict]    # offline rescoring
    uv run lma eval-gate                                  # floors in lma/evals/gate.yaml
    uv run lma eval-failures <result.json>...             # categories with today's checks
    uv run lma eval-judge <result.json>... --out judge.json   # resumable after any crash
