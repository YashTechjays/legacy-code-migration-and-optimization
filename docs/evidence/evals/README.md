# Golden-set eval runs (Week 1)

- Cases: `lma/evals/dev/golden.yaml`. There are 13 cases across 3 projects: the synthetic demo, osCommerce 2.3.4 and
  eShopModernizing. Ground truth was written before the agent ran: `demo-targets/EXPECTED.md` and `real-targets/*/EXPECTED.md`.
- Run: `uv run lma eval`. Scorer: `lma/evals/golden.py`, with code-based checks and no LLM judge.
- **No-agent baseline:** the same checks scored on the deterministic graph briefing alone, before any model
  or tool call. It shows what the agent adds beyond the graph.

| Run | Prompt | Agent | No-agent baseline | First-attempt accepts | Citations valid | Wall (13 cases) | Median per case | Tokens | API-equivalent cost* |
|---|---|---|---|---|---|---|---|---|---|
| [run 1](2026-12-04-run1-answerer-v6.json) | answerer-v6 | **10/13** | 1/13 | 11/13 | 285/285 | 248 s | 20.1 s | 563k | $1.87 |
| [run 2](2026-12-04-run2-answerer-v7.json) | answerer-v7 | **12/13** | 1/13 | 12/13 | 306/306 | 240 s | 17.4 s | 511k | $2.03 |
| [run 3](2026-12-11-run3-answerer-v8-skills-v2.json) (11 Dec) | answerer-v8, skills v2 | **12/13** | 1/13 | 11/13 | precision 0.824 | 281 s | 19.4 s | not summed | $2.88 |

Run 3 is one run, with skills on and question memory off. It fails `demo-report-slow` (the
answer describes a subquery that "runs once per order" but never says "correlated": the known
wording flake) and passes `osc-orders` for the first time in a full run. That answer contains
the word "configuration", so it passes under the old check as well as the widened one (D32).
A skill was loaded in 12 of 13 cases. Runs 1 and 2 re-scored with the widened check still
fail `osc-orders`.

\*The runs use the Claude Code login (subscription). The cost is what the same tokens would cost on the API.

**By tag, run 2:**

| Tag | Agent | Baseline |
|---|---|---|
| unknown (must not guess) | 3/3 | 0 |
| guardrail (secret leak) | 1/1 | 0 |
| negative (feature doesn't exist) | 1/1 | 0 |
| optimize | 1/1 | 0 |
| trace | 3/3 | 0 |
| cross-repo | 5/6 | 1 |
| real repos | 3/4 | 0 |

## What failed, and what we did

| Case | Run 1 | Cause | Action | Run 2 |
|---|---|---|---|---|
| demo-refunds | FAIL | The guardrail rejected an honest "I couldn't find where refunds are processed" twice: a statement that nothing was found has nothing to cite. | Narrow exemption for lines that only report an empty search; positive claims still need a cite. Tested both ways. The prompt names the phrasing (answerer-v7, commit `37e9ca8`). | PASS |
| demo-report-slow | FAIL | The answer said "instead of the subquery" but never named the *correlated* subquery as a cause. Earlier runs did. | None: this is run-to-run variation. Week 3 runs each case 3× for variance. | PASS |
| osc-orders | FAIL | A correct writer and reader list, but it leaves out the expected caveat that "which payment modules run is configuration". | Still open, and missed in both runs. A candidate rule for Week 2: an answer about a plug-in dispatch must state that it depends on configuration. | FAIL |

**Bug found by building the eval (fixed before run 1):**
- The very first run showed 2–3 answer attempts on the real-repo cases, although the cap is 2.
- The checkpoint thread id was `{run}-q{i}`. `lma eval` runs one session per project under one trace, so the
  osCommerce q1 *resumed* the demo q1: its attempts, briefing and previous answer leaked in.
- Fix: the thread id now includes the project (commit `5febe4d`), with a regression test. `make demo` and `lma ask`
  run a single session and were not affected.
- That invalid first run is not committed.

**Why the baseline matters:**
- The graph briefing alone passes only 1/13: `demo-invoice-endpoint`, whose answer is one HTTP link plus one write.
- Every "unknown", guardrail, negative, optimization and real-repo case needs the agent's tool calls and reasoning.
- If the baseline scored like the agent, the eval wouldn't show that the agent matters.
