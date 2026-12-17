# Week 3 evals, part 4: a source-reading tool for the answerer, kept (17 Dec 2026)

Decision record: D36 in [DECISIONS.md](../../../../DECISIONS.md). Part 3, which found the cause:
[../week3-heldout3/README.md](../week3-heldout3/README.md).

## In one paragraph

Part 3 traced the `left_out` failures to what the answerer can see: the graph records that a
function writes a table, not the statement text, and the answerer had no tool to read a
source line. Part 4 gives it one bounded tool, `read_cited_source`, and one prompt rule that
says when to use it. On a fresh held-out set written and committed first, the LLM judge
rates 94 of 96 answers correct with the tool against 62 of 96 without it, the code checks
pass 95 against 90, and the cost per answer goes down by a third to a half. Rerun on the
third set, where the prompt-only fix had failed, the judge goes from 42 to 95 of 96 correct.
The change is kept.

## The change

- **Tool:** `read_cited_source(repo, path, start, end)` in `lma/mcp_server`. At most 60
  numbered lines per call. Only files in which the graph holds a function, class or
  endpoint, so a schema, key or data file that merely sits in the repository is refused.
  Path-jailed, secret-redacted and scanned for injected instructions like `read_source`.
  It is the seventh workflow tool (`DEMO_TOOLS`); the full `read_source` (200 lines, any
  file) stays outside the workflow.
- **Prompt:** `answerer-v10` adds rule 9: read the cited lines when the question asks for
  something that is only in the statement text, and cite the lines read. (v9 was the
  rejected completeness rule of part 3.)
- **Proposed limit that was not built:** "only the exact lines the graph cites". The second
  write to a table is not in the graph, so that limit could not have found it.

## The set

[lma/evals/heldout/heldout4.yaml](../../../../lma/evals/heldout/heldout4.yaml): 16 fresh cases over the four
projects, committed in 3d1b8db before the tool existed in the main checkout. Most ask for a
detail of a statement (a column, a configuration key, a second write, a constant); four do
not (two lists of files, two negatives). The no-agent baseline passes 9 of 48.

The tool was written while the "before" runs were going, in a separate git worktree, so the
"before" runs used the code of 3d1b8db. Their saved rows show 0 calls of the new tool.

## Before and after, three passes each, fourth set

Tables: [tables-before.md](tables-before.md), [tables-after.md](tables-after.md). Failures:
[failures-before.md](failures-before.md), [failures-after.md](failures-after.md). Judge
verdicts: [judge-v2-opus-5-5-before.json](judge-v2-opus-5-5-before.json),
[judge-v2-opus-5-5-after.json](judge-v2-opus-5-5-after.json).

| | Sonnet, before | Sonnet, after | Haiku, before | Haiku, after |
|---|---|---|---|---|
| Judge: correct | 30/48 | 48/48 | 32/48 | 46/48 |
| Judge: partial / incorrect | 15 / 3 | 0 / 0 | 11 / 5 | 1 / 1 |
| Code checks: trials passed | 47/48 | 48/48 | 43/48 | 47/48 |
| Cases right in all 3 passes | 15/16 | 16/16 | 12/16 | 15/16 |
| Citations on the allowed files | 129/152 (85%) | 120/124 (97%) | 125/137 (91%) | 115/119 (97%) |
| Trials that needed the retry | 21 | 21 | 6 | 7 |
| Tool calls per trial | 8.2 | 5.7 | 7.7 | 5.5 |
| Trials that used the new tool | 0 | 43 | 0 | 38 |
| Tokens per trial | 163,315 | 95,257 | 147,441 | 103,682 |
| Cost per trial (API-equivalent) | $0.228 | $0.126 | $0.012 | $0.008 |
| Mean seconds per trial | 22.6 | 18.8 | 22.7 | 19.7 |

- **The judge is the measure here, and it was chosen before the "after" run.** The regex
  checks left little room on this set (90 of 96 before), which the judge had already shown
  for the third set. Judge and prompt are unchanged from part 2 (claude-opus-5-5,
  `judge-v2`).
- **Cheaper, not dearer.** Without the tool the answerer made more graph calls trying to
  find a detail the graph does not hold. One read replaces them.
- **Retries did not move** (27 to 28 of 96), unlike the v9 prompt (25 to 45).
- **Remaining failures after:** Haiku `eshop-h4-webforms-paging` pass 3 fails the check (the
  answer does not name `GetCatalogItemsPaginated`); the judge marks one more Haiku answer partial.

## Regression check on the third set

The third set is used (it measured v9), so this is a regression check and not a clean
measurement. Same three passes, prompt v10 with the tool:
[heldout3-after-sonnet-5-5-3x16.json](heldout3-after-sonnet-5-5-3x16.json),
[heldout3-after-haiku-5-5-3x16.json](heldout3-after-haiku-5-5-3x16.json),
[heldout3-judge-v2-opus-5-5-after.json](heldout3-judge-v2-opus-5-5-after.json).

| Third set | Sonnet, v8 | Sonnet, v10 + tool | Haiku, v8 | Haiku, v10 + tool |
|---|---|---|---|---|
| Judge: correct | 22/48 | 48/48 | 20/48 | 47/48 |
| Code checks: trials passed | 43/48 | 47/48 | 42/48 | 46/48 |
| Cases right in all 3 passes | 13/16 | 15/16 | 12/16 | 15/16 |
| Trials that needed the retry | 15 | 21 | 10 | 15 |
| Cost per trial (API-equivalent) | $0.138 | $0.113 | $0.011 | $0.009 |

The four cases part 3 named as unfixable by a prompt (`osc-h3-create-account`,
`osc-h3-change-password`, `osc-h3-manufacturer-delete`, `orchard-h3-forms-signout`) pass in
all six trials each. What still fails: Sonnet `osc-h3-failed-logins` once (forbidden text),
Haiku `eshop-h3-wcf-create-stock` twice (missing fact).

## Regression check on the dev set (added 17 Dec, D37)

One Haiku pass on the 62 dev cases with v10 and the tool
([dev-set-after-haiku-5-5-1x62.json](dev-set-after-haiku-5-5-1x62.json),
[failures-dev-set-after-haiku.md](failures-dev-set-after-haiku.md)), against the pass of
15 Dec ([../week3-heldout2/dev-set-haiku-5-5-1x62.json](../week3-heldout2/dev-set-haiku-5-5-1x62.json)),
both scored with the checks as they are now.

| Dev set, Haiku, one pass | 15 Dec (v8) | 17 Dec (v10 + tool) |
|---|---|---|
| Cases passed | 53/62 | 59/62 |
| No-agent baseline | 8/62 | 8/62 |
| Cost of the pass (API-equivalent) | $0.83 | $0.57 |

- Newly passing: `eshop-brands-delete`, `eshop-pic`, `orchard-payments`,
  `osc-checkout-writes`, `osc-order-status`, `osc-remove-order`.
- **Newly failing: none.** `osc-customer-delete` first looked like a regression (58/62;
  1 of 3 on a rerun,
  [dev-set-osc-customer-delete-haiku-5-5-3x1.json](dev-set-osc-customer-delete-haiku-5-5-3x1.json)).
  Reading the four answers showed the check was wrong, not the answers: each lists all six
  deletes with the right lines, but says "address book rows", "basket rows" and
  "who's-online row" where the check demanded the literal table names. The judge rated 3 of
  3 correct
  ([verdicts](dev-set-osc-customer-delete-judge-v2-opus-5-5.json)). The patterns of this
  one dev case now accept the plain words (D38); with that, all four trials pass and the
  15 Dec result is unchanged (it is scored with the same checks). The fix is a change to a
  dev-set check, which is what the dev set is for; no held-out case was touched.
- Failing in both passes: `demo-payments-endpoint`, `osc-sessions`, `eshop-shared-tables`.
- One pass each, so a difference of six cases is at the edge of the run-to-run spread
  measured in part 1.

## Limits

- Judge and answerer are both Claude models, and the judge sees the reference answer. The
  human review in part 2 found the judge agreed with a person on 22 of 30 answers; no person
  has labelled answers of this set.
- 16 cases and three passes: the 95% interval of a row is still about 75-100% on the code
  checks. The judge difference (62 to 94 of 96) is far outside that.
- Reading 60 lines makes every line in that range a valid citation target. The citation
  check still rejects a citation of lines no tool returned; a unit test covers both.
- GPT and Gemini were not run on this set (no approved budget left; Gemini billing error).
- The graph still keeps one write edge per function and table. The tool works around that
  for questions; the planner and the migration steps, which read the graph and not the
  source, still see one write.

## Reproduce

```
make eval-heldout4 MODEL=claude-sonnet-5-5 MAX_COST=20
make eval-heldout4 MODEL=claude-haiku-5-5 MAX_COST=20
uv run lma eval-judge <results>... --out <verdicts.json>
make eval-replay      # offline, scores the saved answers again
```
