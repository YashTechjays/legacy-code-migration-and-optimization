# Spike: the answerer on the OpenAI Agents SDK (11 Dec 2026, D32)

In Week 1 the OpenAI Agents SDK was judged on paper only (D4). This is the spike that was
missing: the same answerer, on that SDK, with what broke written down.

Setup ([`spike.py`](spike.py), 128 lines, not part of the product): `openai-agents` 0.27.0 in a
throwaway environment (`uv run --with openai-agents`, not added to the project), our MCP
server over stdio with the same 5 graph tools, our answerer system prompt, our citation check
on the result. Model `gemini-3.8-flash` through Gemini's OpenAI-compatible endpoint, because
the only provider key in `.env` is the Gemini one. Two demo questions, no planner briefing.

## What ran

| Run | Question | Tool calls | Citations valid | Accepted by our check | Seconds |
|---|---|---:|---:|---|---:|
| [1](run1-evidence-not-unwrapped.json) | orders table | 4 | 0/5 | no | 28.0 |
| 1 | notification function | 5 | 0/7 | no | 28.2 |
| [2](run2.json) | orders table | 4 | 6/6 | yes | 30.8 |
| 2 | notification function | 5 | 7/7 | yes | 28.3 |

Each run once. Input tokens per question: 22k to 42k (no briefing, no prompt cache). Cost was
not metered; the SDK reports tokens, not money.

## What broke

1. **Our citation check rejected two correct answers (run 1).** The SDK hands an MCP tool
   result to the caller as `{"type": "text", "text": "<our JSON>"}`. The spike passed that to
   `check_citations`, which found 0 evidence spans. Fixed with a small `unwrap` function (run 2).
   Small, but it is exactly the glue our `Worker` interface hides: `on_tool` gives the check
   the parsed result on both of our backends.
2. **Tracing is on by default and uploads to OpenAI.** With no OpenAI key it has to be switched
   off (`set_tracing_disabled(True)`), and then there is no trace at all. Our JSONL trace
   (tool arguments, latency, redactions, citation verdicts) would have to be rebuilt on the
   SDK's hooks or a custom trace processor. Not done in the spike.
3. **Approve once, then run, did not work as tried.** With `require_approval="always"` the
   run paused before the first tool call; the paused state went to JSON (13.8k characters) and
   back, and resumed. That part works, and it corrects our Week 1 note that the SDK has no
   approval pause. But after `approve(..., always_approve=True)` the resumed run paused again
   on the next tool call and ended without an answer
   (`approval_probe` in [`run2.json`](run2.json)). Approval there is per tool call; ours is
   one approval of the plan between two workflow steps. We did not look further for a setting
   that changes this.
4. **No cost cap.** The package exports nothing for budget or cost. `max_turns` is the only
   limit; the price table, the per-question budget and "no retry once it is spent" would stay
   ours.

Not tried, so not claimed either way: the citation retry loop (the SDK has output guardrails
that stop a run; whether they can feed the problems back for one retry was not tested),
state saved after every step without a pause, and the deterministic steps (planner,
cartographer, contract), which would be plain Python outside the SDK in any case.

## What held

- MCP over stdio with a tool filter worked on the first try, with our server unchanged.
- A non-OpenAI model worked through the chat-completions adapter.
- The loop itself needed no code: 9 tool calls over two questions, both answers match `demo-targets/EXPECTED.md`
  (Q1 and Q3) and are fully cited once the evidence was unwrapped.

## What it changes

Nothing in the choice. It changes the reasons: "no approval pause, no saved state" was wrong
for this version of the SDK. The reasons that stand after the spike are the explicit graph
(routing reasons and a retry edge we can show a reviewer), one approval per plan, and a trace
and cost cap that do not depend on a vendor's backend. `docs/submission.md` section 2.4 is
corrected.
