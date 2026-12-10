# Evidence: harness caps (10 Dec 2026, D29)

Two unedited traces of the same question on the demo project (`lma ask -p demo "What touches
the orders table across all repos?"`, ClaudeSDKWorker on the local Claude Code login).

- `ask-cost-cap-0.03.jsonl`: run with `--max-cost 0.03`. The worker is stopped after one tool
  call (`worker_stopped`, reason `budget_exceeded`, $0.036 spent against $0.03: the cap is
  checked between model turns, so a run can go over by one turn). The empty answer fails the
  citation check, and the retry is not started (`route` reason "cost cap $0.03 spent: stop").
  4.0 s.
- `ask-default-cap.jsonl`: the same question with the default cap ($2 per question). Accepted
  on the first attempt, 15/15 citations valid, 1 tool call, 9.5 s.

Each was run once. Loop detection, tool input validation and the tool timeout have no live
trace (the model did not loop or send bad input in these runs); they are covered by
`tests/unit/test_harness_caps.py` (21 tests) and can be shown without a model:

```bash
uv run lma tool -p demo get_neighbourhood '{"node_id": "Function:shop-web:place_order", "depth": 9}'
jq -c 'select(.event=="worker_stopped" or .event=="route")' docs/evidence/harness/ask-cost-cap-0.03.jsonl
```
