# Evidence: a real `make demo` run

`runs/` is gitignored, so this folder keeps one unedited trace from a full rehearsal
(2026-12-04, ClaudeSDKWorker on the local Claude Code login, no API key).

- `make-demo-run.jsonl`: 4 questions, 4/4 accepted on the first attempt, 0 retries,
  60.6 s wall (`run_end` line). Each question shows the LangGraph path
  (planner -> cartographer -> contract -> answerer), every MCP tool call (tool, args,
  result size, latency), the citation check (all citations valid) and the final answer.

Reproduce: `make up && make demo` (the new trace lands in `runs/`). Without a model:
`uv run lma demo --no-llm` (graph + tool calls only). Ground truth: demo-targets/EXPECTED.md.

Quick look:
```bash
jq -c 'select(.event=="citation_check") | {attempt, passed, total, valid}' docs/evidence/make-demo-run.jsonl
jq -c 'select(.event=="tool_call") | {tool, ms: .latency_ms}' docs/evidence/make-demo-run.jsonl
```

## End to end (2026-12-06)

`end-to-end/`: run reports for Mode A, Mode B, catch-up (both modes), delivery (PR
bundles, strangler check, data dry runs) and optimization. Local paths were stripped.
Summary and limits: [`../end-to-end.md`](../end-to-end.md).
- [d25/](d25/README.md): second-model review gate, .NET SDK analyzer guard, PHPStan feeding Mode B (with a negative control), prompt-injection live runs (6 Dec 2026).

## Gaps closed (2026-12-07, D27)
- [modeb-session-stubs/](modeb-session-stubs/): checkout recording with session, outbound calls and mail; agent run; evidence.
- [b2/](b2/): .NET 8 fixture endpoints ported to FastAPI, negative controls (rounding).
- [f1/](f1/): React + TS ports with Playwright parity, negative controls.
- [f2/](f2/): MVC view conversion, render checks, Web Forms drafts.
- [summaries/](summaries/): summaries, features, cache re-runs.
- [graph-spot-check/](graph-spot-check/): spot-check reports (Orchard, osCommerce) and YARP configs.
- [optimization/](optimization/): ladder (c)-(f) runs and checks.
- [evals/week3/](evals/week3/): 62-case results per model.

## Gaps closed (2026-12-08, D28)
- [b1-view-overloads/](b1-view-overloads/): ActionLink overload fix, checked in ASP.NET Core 10.
- [b2/agent-run-v2.md](b2/agent-run-v2.md): B2 live run with rule pack v2.
- [graph-overloads/](graph-overloads/): per-overload Function nodes, Orchard before/after, negative controls.
- [modeb-https-login/](modeb-https-login/): HTTPS stubs, login sequences, demo account-web runs.
- [freshness-policy/](freshness-policy/): signed policy, sign-off sheet, signed vs tampered ladder runs.
- [features-v2/](features-v2/): feature mapper v2 vs the osCommerce truth; local embeddings and recall.
- [evals/week3-repeats/](evals/week3-repeats/): repeated runs, intervals, flaky cases, Gemini readiness.
- [f2-blazor/](f2-blazor/): Blazor static SSR ports, structure checks, negative controls.
- [php-rector-tracing/](php-rector-tracing/): Rector reports, Xdebug traces, runtime-confirmed edges.
- [windows-host/](windows-host/): GCP Windows host, dry runs and the runbook.
