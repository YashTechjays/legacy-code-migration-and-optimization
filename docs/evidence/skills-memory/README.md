# Evidence: skills and question memory (11 Dec 2026, D30)

All runs: ClaudeSDKWorker on the local Claude Code login, claude-opus-5-5, each run once
unless a count is given. Costs are API-equivalent.

## Skills

`eval-golden-skills-v8.json`: the 13-case golden set with skills on, memory off
(`uv run lma eval`, prompt answerer-v8, skill versions 1).

| | answerer-v7, no skills (run of 10 Dec) | answerer-v8, skills |
|---|---|---|
| cases passed | 11/13 | 11/13 |
| cases where the agent loaded a skill | n/a | 12/13 |
| citation precision | 0.809 | 0.842 |
| cost | $2.24 | $3.34 |

- The agent picked a fitting skill in 12 of 13 cases (the one without is the secret-value
  question, which no skill covers). Which skill per case: `jq` line below.
- The score did not move in this run, and the run cost about half as much again: answers
  that follow a skill make more tool calls.
- The two failures were `demo-refunds` (the `nothing-found` skill v1 invited a list of nearby
  code, and one lead-in sentence had no citation) and `osc-orders` (the answer made the
  caveat but without the word the check looks for).
- After changing those two skills (v2), the two cases were re-run twice: `demo-refunds`
  passed 2/2 at $0.024-0.025 (it was $0.055-0.137 before), `osc-orders` passed 1/2. Before
  that `osc-orders` had failed in both committed Week 1 runs (`../evals/`) and in both full
  runs of 10-11 Dec. The full set was not re-run after the v2 change.

```bash
jq -r '.cases[] | "\(.id) \(.agent_pass)"' docs/evidence/skills-memory/eval-golden-skills-v8.json
uv run lma skills                      # the library
uv run lma skills plugin-dispatch      # one skill's instructions
uv run lma tool -p demo load_skill '{"name": "report-optimization"}'
```

## Question memory

Two questions on the demo project, one after the other (`uv run lma ask -p demo "..."`):

- `ask-1-skill-loaded-memory-saved.jsonl`: "Why is the monthly revenue report slow and how
  would you optimize it?" The agent loads `report-optimization`, calls `analyze_report`,
  32/32 citations valid; `memory_saved`: 12 cited lines, 3 files hashed.
- `ask-2-memory-recalled.jsonl`: "How would you optimize the slow monthly revenue report?"
  `memory_recall`: 12 lines from the first answer (similarity 1.0), none stale. Accepted,
  32/32 citations.
- Memory did not make the second question cheaper here ($0.150, then $0.142; 2 tool calls
  both times): the agent still ran the tools, as its rules require. What memory gives is
  the earlier checked answer in front of the model, not a shortcut past the tools.
- Dropping stale lines (a cited file changed), redaction, the injection filter and project
  isolation have no live trace; they are covered by `tests/unit/test_skills_and_memory.py`.

```bash
jq -c 'select(.event|test("memory"))' docs/evidence/skills-memory/ask-2-memory-recalled.jsonl
uv run lma memory -p demo              # list; --forget ID, --clear
```

## Added 11 Dec (D31): recall by meaning, stale lines live

Recall by meaning. Measured first with the local model (BAAI/bge-small-en-v1.5) against "What
touches the orders table across all repos?": real paraphrases scored 0.75 to 0.82, unrelated
questions 0.53 to 0.74, and the same question about another table 0.89 (invoices) and 0.91
(customers). So an embedding cannot tell "orders" from "invoices", and a threshold alone would
hand back the wrong table's answer. The rule built: recall needs the two questions to be about
the same tables (from the planner's graph lookup), and then either word overlap of 0.6 or a
cosine of 0.74.

Three live questions on the demo project, in this order, once:

| Question | Recalled | Result |
|---|---|---|
| What touches the orders table across all repos? | nothing (empty memory) | accepted 18/18, $0.055 |
| Which code reads or writes orders? | 12 lines, "by meaning", similarity 0.75 | accepted 22/22 on attempt 2, $0.135 |
| Which code reads or writes invoices? | nothing | accepted 16/16 |

The reworded question was recalled; the same question about another table was not. It did not
make the answer cheaper: the second question cost more than the first (its first attempt
failed the citation check on one uncited line). 0.74 is also the top of the "unrelated" range
measured, so the tables rule does most of the work. Without the embedding model on disk,
recall falls back to word overlap.

Stale lines, live ([`stale-lines-dropped-live.jsonl`](stale-lines-dropped-live.jsonl)): an
answer was saved on a scratch copy of the demo project (12 lines, 8 files hashed), one comment
line was appended to `shop-web/checkout.php`, and the question was asked again. The
`memory_recall` event shows 9 lines offered and 3 dropped as stale: the 3 that cited the
changed file.
