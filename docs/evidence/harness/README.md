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

Each was run once.

Added 11 Dec (D31), each run once:
- `loop-blocked-live.jsonl`: the question asked the agent to make the same `find_db_usage`
  call three times. The first two ran; the third was not run (`tool_call` with error
  `loop: identical call blocked`), and the answer says so. Accepted, 11/11 citations, $0.067.
- `tool-timeout-live.jsonl`: the same workflow with `LMA_TOOL_TIMEOUT_S=0.001`. All 9 graph
  tool calls came back as errors ("did not finish in 0.001 s"); `load_skill`, which does not
  touch the graph, still worked. Attempt 1 said it could not check anything and was rejected
  (claims without citations); attempt 2 answered from the planner's briefing only and passed
  12/12. So a dead tool does not crash the run, and it also does not stop an answer that the
  briefing alone supports. $0.137.

Tool input validation is covered by `tests/unit/test_harness_caps.py` (21 tests) and can be
shown without a model:

```bash
uv run lma tool -p demo get_neighbourhood '{"node_id": "Function:shop-web:place_order", "depth": 9}'
jq -c 'select(.event=="worker_stopped" or .event=="route")' docs/evidence/harness/ask-cost-cap-0.03.jsonl
jq -c 'select(.event=="tool_call") | [.tool, .error]' docs/evidence/harness/loop-blocked-live.jsonl
LMA_TOOL_TIMEOUT_S=0.001 uv run lma tool -p demo find_db_usage '{"table": "orders"}'
```
