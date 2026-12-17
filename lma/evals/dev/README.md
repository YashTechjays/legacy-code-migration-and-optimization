# Dev sets: tune here

| File | Cases | Use |
|---|---|---|
| `golden.yaml` | 13 | Week 1 golden set; the default of `uv run lma eval` |
| `week3.yaml` | 62 (the 13 above + 49) | The dev set. Prompts, skills, tools and checks are tuned on it |

Rules:

- Look at failures here as often as needed; change the agent; run again.
- After every change, run this set again to see that nothing that passed now fails
  (`make eval-week3 MODEL=claude-haiku-5-5`).
- A case never moves from `../heldout/` into this folder and back. A unit test
  (`tests/unit/test_eval_heldout.py`) checks that no id and no question is shared.

Results: `docs/evidence/evals/week3/`, `docs/evidence/evals/week3-repeats/`, and the
dev-set regression runs inside `docs/evidence/evals/week3-heldout2/` and `week3-heldout3/`.
