# Evidence: the Guards tab of the demo page (12 Dec 2026)

`make ui`, then the **Guards** tab on http://127.0.0.1:8420. Each button triggers one harness
guard for real on the demo project and streams the run's trace. The verdict is computed in
code from those trace events (`lma/api/guards.py`, `verdict`), and the rows that prove it are
highlighted. Nothing is simulated or replayed.

One pass over all seven, through the page's endpoint, on 12 Dec. Each `.ndjson` file here is
the unedited stream of that run. Screenshot: [`guards-tab-loop.png`](guards-tab-loop.png).

| Guard | How it is triggered | Fired | What the trace showed | Seconds | Cost |
|---|---|---|---|---:|---:|
| [Tool input validation](bad-input.ndjson) | `get_neighbourhood` with depth 9, no model | yes | Rejected before the tool ran; the error names `depth` and the limit 3 | 0.0 | $0 |
| [Secret redaction](redaction.ndjson) | `search_code` for a planted secret, no model | yes | 1 value redacted; neither planted secret is in the result | 0.0 | $0 |
| [Cost cap](cost-cap.ndjson) | A normal question with a $0.03 cap | yes | Worker stopped after 3 model turns at $0.035; no retry started | 11.9 | $0.036 |
| [Loop detection](loop.ndjson) | The agent is asked to make one call three times | yes | 2 calls ran, the third was blocked as a repeat | 13.6 | $0.050 |
| [Tool timeout](timeout.ndjson) | A question with a 0.001 s tool timeout | yes | 8 tool calls stopped; the run ended with a verdict (answer not accepted) | 26.0 | $0.102 |
| [Citation check and retry](citation-retry.ndjson) | First answer rejected on purpose | yes | Attempt 1 rejected, attempt 2 passed 26/26 | 33.5 | $0.231 |
| [Approval pause](approval.ndjson) | Approval required; the page approves | yes | Paused with the plan before any model call, then resumed | 18.2 | $0.093 |

All seven: about 105 s and $0.51 (API-equivalent; the runs use the Claude Code login).

What varies between runs, seen while building this:
- **Cost cap.** The cap is checked between model turns, so the run goes over by up to one
  turn ($0.035 to $0.041 against $0.03 in three runs). If the worker had already written its
  answer when it was stopped, that answer still goes through the citation check and can be
  accepted; in an earlier run it was empty and rejected. Either way no retry starts.
- **Loop detection** depends on the model doing what the question asks. In one run it made
  the calls over two answer attempts (the count restarts per attempt). If the model never
  makes a third identical call, the page says "did not fire" and does not pretend.
- **Tool timeout.** With every graph tool dead the answer is sometimes accepted from the
  planner's briefing alone and sometimes not. The run took 26 s once and 86 s once.

Not in the tab: the stale-memory guard (it needs a source file to change, and the page never
writes to a repo), the prompt-injection notice, and a real person approving (the page
approves by itself so that one click is enough; `uv run lma ask -p demo "..." --approve` asks
you).
