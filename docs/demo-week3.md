# Week 3 demo: the product, one hard case, the numbers (10 minutes)

Numbers and their files: [EVALS.md](../EVALS.md). The Week 1 demo script, with setup and
fallbacks, is [demo-script.md](demo-script.md).

## Before

    make up && uv run lma doctor          # Neo4j, Postgres, Claude Code login: 3x OK
    make eval-smoke                       # warm-up, about 2 minutes
    make eval-replay && make eval-gate && make eval-paths     # offline, a few seconds each

Open: `EVALS.md`, `docs/evidence/evals/week3-weakened/README.md`, `make ui` on
http://127.0.0.1:8420.

## 1. The product (2 min)

"LMA reads a legacy system into a graph and answers questions about it. Every claim has a
file and line, and an answer whose citation no tool returned is rejected."

    uv run lma ask -p demo "Trace checkout: what happens end to end?"

Point at: the plan, the tool calls, the citations, the citation verdict.

## 2. One hard case (3 min)

`osc-h3-create-account`, third held-out set: "Which tables does the storefront write when a
customer creates an account, and in which order?" The truth is four writes in
`create_account.php` (lines 182, 207, 211, 213). The graph keeps one write edge per
function and table, so the second write to `customers` is not in it.

    uv run lma ask -p oscommerce "Which tables does the storefront write when a customer creates an account, and in which order?"

- With the prompt-only fix (v9) this case failed: the model cannot report a statement it
  cannot see. That fix was measured on a fresh held-out set and rejected (D35).
- With `read_cited_source` (D36) it passes in all six trials. Show the `read_cited_source`
  call in the trace and the cited lines.
- Now the same question with the tool taken away:

      uv run lma eval --cases lma/evals/heldout/heldout3.yaml --only osc-h3-create-account \
        --model claude-haiku-5-5 --checkpointer memory --without-tool read_cited_source --without-tool search_code

  The run prints PASS or FAIL with the failed checks. Say what it printed.

## 3. The numbers (4 min), from EVALS.md

- **Five measures**, each with the reason a user cares (section 1).
- **159 cases**, dev and held-out in two folders; the run log says how often each held-out
  set was run (section 2).
- **Baseline against final, three passes** (section 5): judge 30 to 48 of 48 correct on
  Sonnet, 32 to 46 on Haiku; cost per answer down by a third to a half.
- **The weakened agent** (section 6): 47 of 48 with all tools, 38 without search, 16 without
  search and source reading, 11 without any retrieval tool, 9 with no agent. Sonnet falls
  the same way (48 to 19): the tools decide the score, not the model.
- **The judge against a person** (section 3): 22 of 30 human labels, kappa 0.47;
  the judge never passed an answer the person failed.
- **Path checks** (section 4): the agent does not repeat itself inside an attempt (3 of
  1,289 trials); the waste was the citation retry searching again.
- **The fix found by the path checks** (section 7, type 3): one change to the retry text,
  same answers (Sonnet 36/36, judge 36/36), retries make 0 tool calls instead of 45.

## 4. What is not good yet (1 min)

Read section 8 of EVALS.md aloud: 30 human labels by one person, lenient regex checks, small
sets, model size not separated by this set.
