# Proposed D28: eval repeats with intervals; Gemini API-key path

**D28 (8 Dec 2026). Evals report spread, not one run.** `lma eval --repeats N` runs every
case N times (each repeat on its own checkpoint thread); `lma eval-repeats` reports per
model the mean accuracy, per-pass min/max, a 95% percentile bootstrap over cases (the
headline interval: it keeps the trials of a case together), a pooled Wilson interval for
reference, pass^k, pass@k and the flaky cases, and the same spread for citation
precision, link recall, cost and latency. Case sets are fixed before a run
(`--same-cases`, `--sample N --seed S`, stratified by project). Scorer negative controls
(lma/evals/controls.py) run in the unit tests: a wrong answer with fake citations fails
all 62 cases; moving the citations of recorded passing answers to a fake file fails
every `must_cite` case. Gemini runs through the plain Gemini API key only
(GEMINI_API_KEY, then GOOGLE_API_KEY; Vertex settings ignored), pinned to
`gemini-4-neon` in `lma/gateway/routes.py` PINNED_MODELS; a missing key writes a skip
record and exits 0. GeminiChatOpenAI keeps tool-call thought signatures, without which
Gemini 3+ rejects the second turn of a tool loop. Measured 8 Dec ($19.93): Sonnet 51/76
trials on 38 cases (67%, 95% CI 54-79%, per pass 23-28 of 38, pass^2 55%, 9 flaky); Opus
45/48 on a 16-case stratified subset (94%, CI 83-100%, pass^3 88%, 2 flaky).

CLAUDE.md lines that should change:
- Current state, Built: add "Eval repeats (`lma eval --repeats`, `lma eval-repeats`,
  lma/evals/repeats.py): bootstrap/Wilson intervals, pass^k, flaky cases; scorer negative
  controls (lma/evals/controls.py). Evidence: docs/evidence/evals/week3-repeats/."
- Not built: "Gemini runs (code ready; no key / client approval)" -> "Gemini runs (code and
  mocked tests ready, `make eval-gemini`; not run live: needs GEMINI_API_KEY and approval)".
- Commands: add `lma eval ... --repeats N [--same-cases f.json] [--sample N --seed S]`,
  `lma eval-repeats <json>... [--out md] [--json f]`, `make eval-gemini`.
