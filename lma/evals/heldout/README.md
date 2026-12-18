# Held-out sets: measure here, never tune

A held-out set is written from the source and committed **before** the change it will
measure exists. It is then run once without the change and once with it (three passes per
run), and the result is reported as it comes out. Nothing is tuned on it afterwards. Once a
set has been used that way it is spent: a later run on it is a regression check, and it is
labelled as one. The next change gets a new set.

## Run log

Every run of every held-out set, with the file that holds it (all under
`docs/evidence/evals/`). "Clean" means the agent, prompts and checks had never been changed
after a look at this set's results.

| Set | Cases | Committed | Runs | Clean? |
|---|---|---|---|---|
| `heldout.yaml` | 25 | 4a1b75f, 14 Dec | First run, 3 passes: Opus, Sonnet, Haiku, Gemini Flash (`week3-heldout/*-3x25.json`) | Yes |
| | | | After fix 1 and fix 2: Sonnet, Haiku (`week3-heldout/after-fix*-3x25.json`) | **No.** Fix 2 was chosen after this set's failures were seen. Said in the write-up |
| | | | GPT, 16 Dec (`week3-heldout/gpt-6.2-sol-*.json`) | No (model swap on a spent set) |
| `heldout2.yaml` | 16 | 0174a1a, 14 Dec | Before / after the D34 rule change: Sonnet, Haiku; after only: Opus, Gemini Flash, GPT (`week3-heldout2/`) | Yes, once before and once after |
| `heldout3.yaml` | 16 | 12ce022, 17 Dec | Before / with the v9 completeness prompt: Sonnet, Haiku (`week3-heldout3/`). v9 was rejected | Yes |
| | | | With v10 + `read_cited_source` (`week3-heldout4/heldout3-after-*.json`) | No: a regression check, labelled as one |
| `heldout4.yaml` | 16 | 3d1b8db, 17 Dec | Before / after `read_cited_source` + prompt v10: Sonnet, Haiku (`week3-heldout4/`) | Yes, once before and once after. **This is the one run of the final agent on a clean set** |
| | | | Weakened agent, 17 Dec: Haiku with one, two and four retrieval tools taken away, three runs, and Sonnet with two taken away, 18 Dec (`week3-weakened/`) | Not a measurement of the agent: it tests whether the evals notice a broken agent. Nothing was tuned after it |
| `heldout5.yaml` | 12 | 18 Dec, before the retry-prompt change (D39) | Before / after the retry prompt of answerer-v11: Sonnet, Haiku (`week3-heldout5/`) | Yes, once before and once after. `expect_tools` was written before any run |
| `heldout4.yaml` | | | Sonnet with prompt v11, 18 Dec (`week3-heldout5/heldout4-after-sonnet-5-5-3x16.json`) | No: a regression check, labelled as one |
| `heldout6.yaml` | 12 | c4e958e, 18 Dec, before its run | **Run once**: the final agent (v11), one run of three passes on Sonnet and one on Haiku, 18 Dec (`week3-heldout6/sonnet-5-5-3x12.json`, `haiku-5-5-3x12.json`). Sonnet 34/36, Haiku 36/36 | Yes. **Run once, nothing changed afterwards, not to be run again for a number** |

What this log admits:

- The first set was reused after its failures were read. Its "after" numbers are not a
  held-out result, and the write-up says so.
- Sets one to five were each run before and after a change. Only the sixth set is "run
  once" in the plain sense: one run, final agent, no change after it.
- "Once" means one run of three passes per agent version. No set was run repeatedly to
  pick a good pass.
- The final agent is not perfect on its clean set: Haiku fails one of 48 trials on the code
  checks and the judge marks two of its 48 answers down
  (`docs/evidence/evals/week3-heldout4/README.md`).

## Adding a set

1. Write the cases and their `truth` from the source checkout. Run
   `pytest tests/unit/test_eval_heldout.py` (ids and questions unique across all sets, every
   expected path exists, each `truth` passes its own checks).
2. Commit the file before the change.
3. Add a `make eval-heldoutN` target and a row to this log.
