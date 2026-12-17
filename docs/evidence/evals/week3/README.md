# Week 3 eval runs (7 Dec 2026)

Cases: `lma/evals/dev/week3.yaml` (62 = the 13 Week 1 cases + 49 new). Write-up, method and
failure analysis: [docs/evals-week3.md](../../../evals-week3.md). Tables:
[tables.md](tables.md), produced by

    uv run lma eval-report docs/evidence/evals/week3/*.json --out docs/evidence/evals/week3/tables.md

| File | Model | Cases | Why separate |
|---|---|---|---|
| [sonnet-5-5-part1.json](sonnet-5-5-part1.json) | claude-sonnet-5-5 | 58 | stopped by `--max-cost 9` after 58 |
| [sonnet-5-5-part2-orchard.json](sonnet-5-5-part2-orchard.json) | claude-sonnet-5-5 | 4 | the 4 orchard cases left over |
| [opus-5-5-part1-cost-probe.json](opus-5-5-part1-cost-probe.json) | claude-opus-5-5 | 3 | cost probe run before the full runs |
| [opus-5-5-part2-subset.json](opus-5-5-part2-subset.json) | claude-opus-5-5 | 35 | the budget subset (rule in the write-up) |

Both models ran through the local Claude Code login (subscription). No other vendor key
exists on this machine, so no non-Anthropic model was run. Costs are the API-equivalent
USD the Agent SDK reports for the tokens used, not money charged. Total for all four
files: $21.93 (sum of `cost_usd` over every case).

Every JSON keeps each answer, its failed checks, its citation precision with the
off-list paths, and its link recall with the missed links, so any number here can be
re-checked by hand. The run traces (`runs/*.jsonl`) are not committed.
