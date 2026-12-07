# Evidence: one graph Function node per C# overload (proposed D28)

This closes the D27 open decision ("Graph Function nodes per overload, or compare compiler and model
checks by method name"). The proposed decision text is in `DECISION-NOTE.md`.

## What changed

- **Id.** A C# Function id is `Function:<repo>:Ns.Type::Method(int,string)`.
  - `name` stays `Ns.Type::Method`, the method group. `signature` = `Method(int,string)`.
  - When a method has more than one overload, `overloads` = N.
  - Each overload node carries its own lines.
  - Parameter types use short names. `ref`/`out`/`in`/`params` and generics are kept.
    IntPtr/UIntPtr are written nint/nuint, so syntax mode (net10 corlib) and semantic mode
    (net48) give the same id. Constructors are `.ctor`/`.cctor`. Explicit interface members
    are `IFoo.M(..)`.
  - PHP ids are unchanged.
- **Sidecar protocol 2** (`infra/sidecars/roslyn`, image `lma-roslyn:2`). Each call records how
  its target was found:
  - `bound`: the compiler's choice;
  - `arity`: the only overload that accepts the argument count;
  - `ambiguous`: the compiler could not choose. The graph gets one `dynamic/low` CALLS edge per
    candidate, with `binding=ambiguous` and `candidates=n`. It never takes the first candidate.
  The semantic mode (`--plan`) emits the same ids.
- **Consumers.**
  - IR / adapter: `lma/adapters/common.py` `overload_key`, `lma/adapters/dotnet/adapter.py`.
  - Triage ids: `lma/planning/triage.py`.
  - Compiler check: `lma/graph/verify/compiler.py`. It is overload-aware: an edge pointing at a
    sibling is reported as "another overload of the same method", and the report breaks results
    down by binding.
  - Spot-check: prompt `spotcheck-v3`. The model confirms only if the call binds to the overload
    shown.
  - MCP tools: `lma/mcp_server/tools.py`.
  - Summaries: `lma/summarise/graphview.py`.
  - B2 spec reach: `lma/modeb/sources/dotnet_spec.py`.
  - Sidecar image selection: `lma/adapters/dotnet/sidecar.py`, `lma/config.py`, `Makefile`.
- **Backward-compatible lookups.** `get_symbol`, `get_callers`, `get_callees`,
  `get_neighbourhood` and `trace_feature` accept any of:
  - an exact overload id;
  - the old id (`Function:<repo>:Ns.Type::Method`);
  - `Ns.Type::Method`;
  - `Type::Method`.

  A method group returns `{method_group, overloads: [...]}` with every overload listed and a
  note. In callers and callees, `of` says which overload each row belongs to.
- **Fixture.** The legacy-solution fixture gained `PriceCalculator.Round(decimal, int)`;
  `Round(decimal)` calls it. EXPECTED.md has a dated "Overloads" section, and the sidecar and
  semantic fixtures were re-recorded.

## Measured results

Orchard (88 projects, commit 5953441c), ingested as project `ovl-orchard`. "Before" is the
previous code with `lma-roslyn:1`. "After" is this branch with `lma-roslyn:ovl` (the protocol-2
build).

| | before | after |
|---|---:|---:|
| nodes | 22,202 | 23,590 |
| edges | 46,016 | 48,755 |
| Function nodes | 13,530 | 14,918 |
| method groups with more than one overload | (merged) | 981, covering 2,368 nodes |
| CALLS | 17,954 | 19,304 |
| CONTAINS | 25,334 | 26,722 |
| EXPOSES | 537 | 538 |
| ambiguous call sites (one edge per candidate) | n/a | 506 |
| verify-graph: checked | 17,953 | 19,303 |
| verify-graph: confirmed share | 99.6% (17,885 / 52 contradicted / 16 unverifiable) | 97.2% (18,756 / 508 / 39) |
| missing in-source calls | 1,201 | 1,239 |
| rebuild diff / IR vs Neo4j | 0 / n/a (`--no-neo4j`) | 0 / 0 |

After, split by how each edge was bound:

| binding | edges | confirmed | contradicted | unverifiable |
|---|---:|---:|---:|---:|
| bound (compiler choice) | 16,864 | 16,862 | **0** | 2 |
| arity | 1,513 | 1,499 | 14 | 0 |
| ambiguous (one edge per candidate, dynamic/low) | 926 | 395 | 494 | 37 |

- The overall share falls from 99.6% to 97.2%. Almost all of the drop is the ambiguous edges,
  which say "one of these candidates" and are labelled low confidence.
- Excluding them, 18,361 of 18,377 edges are confirmed (99.9%).
- The old 99.6% could not see wrong overloads at all; see the negative control below.

### Triage (`lma triage --solution src/Orchard.sln`)

- 14,911 function tag ids. All 14,911 exist as graph nodes, and the write-back updates all of
  them (before the nint fix it was 14,910).
- Buckets are unchanged: 87 refactor, 1 reuse; lines 0.1% rewrite / 48.2% refactor / 51.6% reuse.

### Spot-check (same design as D27)

- Settings: n=100, seed 7, min 8 per stratum, effort medium.
- Model: worker `claude-opus-5-5` via the local Claude Code login. It is a same-vendor check,
  not an independent one.
- Report: `spotcheck-orchard.{md,json}`.

| | D27 (one node per Type::Method) | after (per overload) |
|---|---:|---:|
| share confirmed, as drawn | 68.7% (Wilson 59.0-77.0) | **73.0%** (63.6-80.7) |
| share confirmed, weighted to population | 76.0% (66.8-85.2) | **91.2%** (84.5-97.9) |
| stratum static / compiler-confirmed | 64 / 16 refuted / 4 cannot_tell of 84 (76.2%) | 59 / **0** refuted / 4 of 63 (93.7%) |
| cost | $3.88 (D27, two targets) | $2.53 |

Model verdicts against the compiler verdicts (after):

| compiler verdict | model confirm | model refute | cannot_tell |
|---|---:|---:|---:|
| confirmed | 68 | 0 | 4 |
| contradicted | 0 | 17 | 1 |
| unverifiable | 5 | 3 | 2 |

The model and the compiler no longer disagree on any edge.

- In D27, 16 compiler-confirmed edges were refuted because the node merged several overloads.
  After the change there are 0.
- Every edge the compiler contradicted, the model refuted (or could not tell).
- The 3 model refutations of compiler-unverifiable edges are calls with `dynamic` arguments, which
  are bound at runtime.

### Negative controls (deterministic, no model)

Script: `negative_control.py`. Results: `negative-control-orchard.json` and
`negative-control-legacy-solution.json`.

| control | Orchard | legacy-solution fixture |
|---|---|---|
| baseline (graph as built) | 97.17% confirmed | 8/9 confirmed (the planted Text::Slug duplicate) |
| **collapsed**: overloads merged back into one node, every edge moved onto it | 80.1%; 2,312 contradicted (1,695 named "another overload"); 1,251 unverifiable | 7/9; 2 contradicted (1 "another overload") |
| **sibling**: seeded sample of 190 confirmed, compiler-bound edges pointed at a sibling overload | **190 / 190 contradicted** (157 named "another overload") | 2 / 2 contradicted, both named |
| old check (ids without parameter lists) on the collapsed graph | 99.78% confirmed; 24 contradicted; 0 overload-specific | 8/9 |

The old check passes a collapsed graph at 99.8%. The new check flags it, and it catches every
edge moved to the wrong overload.

### Other targets

- **legacy-solution fixture**, ingested as `ovl-legacy-solution`, with `lma verify-graph ...
  --solution Shop.sln`:
  - 9 checked, 8 confirmed, 1 contradicted (the planted duplicate `Text::Slug`, as in
    EXPECTED.md);
  - rebuild diff 0, IR vs Neo4j 0;
  - `Round(decimal) -> Round(decimal,int)` is confirmed as its own edge.
  - Report: `verify-legacy-solution.md`.
- **PHP**: the canonical graphs of demo-targets (72 nodes / 88 edges) and osCommerce
  (7,265 / 12,395) are byte-identical before and after.

## Commands

```bash
make roslyn-fixture ROSLYN_IMAGE=lma-roslyn:ovl        # build image, re-record fixtures
export LMA_ROSLYN_IMAGE=lma-roslyn:ovl
uv run python docs/evidence/graph-overloads/counts.py <orchard manifest> counts.json
uv run lma ingest <ovl-orchard target>
uv run lma verify-graph <ovl-orchard manifest>
uv run lma triage <ovl-orchard target> --solution src/Orchard.sln
env -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN uv run lma spot-check <ovl-orchard manifest> \
  --n 100 --seed 7 --min-per-stratum 8 --effort medium --max-cost 3.0
uv run python docs/evidence/graph-overloads/negative_control.py <manifest> out.json
uv run lma verify-graph <ovl-legacy-solution manifest> --solution Shop.sln
```

The Orchard manifest used here is a copy of `real-targets/orchard/manifest.yaml` with
`project: ovl-orchard`. Its workspace links to the main checkout's clone and its NuGet packages.

## Tests

- `make verify` (ruff, ruff format, mypy --strict, 436 unit tests): pass. This includes
  `tests/unit/test_overloads.py`, 18 tests covering:
  - id building, node lines and props;
  - bound / arity / ambiguous edges;
  - method_group;
  - triage ids equal graph ids;
  - both negative controls;
  - MCP lookups by exact id, old id, plain name and suffix;
  - `of` on callers and callees.
- `uv run pytest -m "" tests/integration/test_roslyn_sidecar.py
  tests/integration/test_overload_tools.py tests/integration/test_neo4j_tools.py
  tests/integration/test_graph_writeback.py`: 15 passed.
  - `test_overload_tools.py` is new: real Cypher on project `ovl-overloads-it`, removed after
    the test.

## Cost

One live model run, the spot-check: $2.53 (266,038 input / 42,878 output tokens). Everything
else is deterministic.

## Limits

- **The lead must run `make roslyn` after the merge.** Protocol 2 needs `lma-roslyn:2`.
  - The old `lma-roslyn:1` image is rejected by the protocol check.
  - Unit tests that call the sidecar (for example `test_frontend`) need the image, or need
    `LMA_ROSLYN_IMAGE` set.
- **Ambiguous edges lower the headline share** (926 edges, 494 contradicted). They are labelled
  `dynamic/low` with `binding=ambiguous` and must not be read as facts. They are a list of
  candidates, the same precedent as PHP's multi-candidate DYNAMIC edges.
- **14 arity edges are wrong.** These are cases where the only overload in source that accepts
  the argument count is not the one the compiler picks (for example an external instance method
  wins, or an extension in another class). The check flags them.
- **The spot-check ran on the image before the nint/nuint fix.** That fix changed 1 of 14,918
  ids (`HttpResponseBaseWrapper::WriteFile(IntPtr,long,long)`), which no sampled edge involved.
  Node and edge counts and the verify results are identical on both images.
  - The final re-ingest replaced `ovl-orchard`, so the spot-check's verdict properties on the
    edges are no longer in Neo4j. The report files keep them.
- **One spot-check run, same vendor.** The strata are not identical to D27's: ambiguous edges now
  form their own dynamic/low strata. Compare per stratum, not only the headline.
- **The old-check emulation is approximate.** It rewrites the current graph's and semantic
  output's ids to the pre-D28 form. It does not re-run the old sidecar.
- **`dynamic` arguments** stay unverifiable statically: the compiler cannot bind them, and the
  model can only infer them.
- **No cross-model review.** Gemini is not approved (D25), so this is not a cross-model check.
