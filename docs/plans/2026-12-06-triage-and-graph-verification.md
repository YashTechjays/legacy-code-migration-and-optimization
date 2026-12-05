# Plan: triage report + graph verification (build order items 1 and 2)

Status: draft, waiting for approval. No code yet.
Every number below was measured on 2026-12-06. Its source is given next to it.

## The finding that shapes the plan

Today the Roslyn sidecar builds **one** compilation of every `.cs` file. The only
reference is the core library (`infra/sidecars/roslyn/Program.cs:27-30`). This has
three consequences:

- Calls into System.Web, EF6, WCF or any NuGet package do not bind. So we cannot yet
  measure which APIs a project uses, and triage needs exactly that.
- `.csproj` files are not parsed. Projects, project references and packages are not
  in the graph (no Module or Package nodes; checked in `lma/` and in Neo4j).
- The graph's CALLS edges already come from Roslyn. Checking them against that same
  compilation would prove nothing.

So both items rest on one new capability: **a per-project compilation with real
references**, built without MSBuild and without a build:

- Read `.csproj` and `packages.config` as XML (old-style and SDK-style).
- Add the .NET Framework reference assemblies (the `Microsoft.NETFramework.ReferenceAssemblies.*`
  packages, which work on Linux), the project references, and the NuGet DLLs.

Triage uses it to see which APIs each method touches. Graph verification uses it as
the stronger resolver to check the existing edges against. It runs on Linux in
Docker, so no Windows host is needed for items 1 and 2.

## Target

**Recommended: Orchard 1.x** (`OrchardCMS/Orchard`, branch `dev`, commit pinned at
fetch). Figures from the GitHub API on 2026-12-06:

| Measure | Value |
|---|---|
| Solutions | 1 (`src/Orchard.sln`) |
| `.csproj` files | 89 |
| `packages.config` files | 83 |
| `.cs` files | 3,675 |
| `Orchard.Framework` target | `<TargetFrameworkVersion>v4.8` |
| Commits on `dev` | 11,875 |
| Last push | 2026-10-22 |
| License | BSD-3-Clause |

It is an MVC 5 + Web API 2 app with old-style csproj files and long history, so it
exercises project parsing, cycles and churn.

**Why not eshop-legacy as the main target.** It stays as a small regression target,
but it does not fit item 1. Measured in `workspaces/eshop-legacy`:

- Its targets are v4.6.1 / v4.7 / v4.7.1 / v4.7.2. None is 4.8.
- Each legacy solution has only 1–3 projects.
- Our clone is shallow (1 commit), so there is no churn to measure.
- Current graph (Neo4j): 393 Function, 112 Class, 119 File, 32 Endpoint, 8 DbTable;
  200 CALLS, 0 UNRESOLVED.

**Alternative: DNN Platform** (MIT). `DotNetNuke.Library.csproj` targets net48 (SDK-style).
It is Web Forms-heavy, so it would cover the "rewrite" bucket better, but the repo is
950,594 KB (GitHub API). Better saved as a later scale test.

The "rewrite" bucket is covered in tests by a fixture solution (below) and by eshop-webforms.

## Graph schema changes

These reuse kinds that already exist in `lma/ir/models.py` wherever possible.

| Change | Detail |
|---|---|
| **Module** node, one per `.csproj` (`NodeKind.MODULE` exists, unused) | Props: `assembly`, `path`, `tfm`, `sdk_style`, `output_type`, `project_type` (mvc / webapi / webforms / wcf-host / winforms / library / console / test, from ProjectTypeGuids + content), `loc`, `files` |
| **Package** node (`NodeKind.PACKAGE` exists, unused; add it to the CLAUDE.md schema) | id `Package:nuget:<id>`, `Package:binary:<dll>` or `Package:gac:<assembly>`. The version sits on the edge, because projects can pin different versions |
| Repo → Module, Module → File | CONTAINS (existing) |
| Module → Module (ProjectReference) | DEPENDS_ON (existing kind; queries filter by node kind) |
| Module → Package | DEPENDS_ON with `version` and `via` (packages.config / PackageReference / HintPath / GAC) |
| Function | `api_tags: list[str]`, e.g. `["webforms", "ef6"]`, so the graph can answer "what touches System.Web" |
| Module triage | `triage_bucket`, `pct_reuse`, `pct_refactor`, `pct_rewrite`, `needs_human`, `triage_reasons` (list) |
| Class / Module hotspot | `fan_in`, `fan_out`, `scc_size`, `churn_commits`, `churn_lines`, `hotspot_score` |
| CALLS / UNRESOLVED edges | `verify` (`confirmed` / `contradicted` / `unverifiable` / `not_checked`) and `verify_run` |

No new store: all of this goes through `GraphStore`.

## Files to add or change

**Sidecar (C#, Docker)**

| File | Change |
|---|---|
| `infra/sidecars/roslyn/Program.cs` | Split out new files: `Projects.cs` (csproj / packages.config XML, compile-item globbing for SDK-style), `ApiUsage.cs` (per method: external types referenced, with assembly, count, first line, plus bind statistics), `Verify.cs` (every invocation: caller key, line, resolved target key or null and why). The existing output shape stays the same, so current fixtures still pass |
| `infra/sidecars/roslyn/Dockerfile` | Bake in the net461 / net472 / net48 reference assemblies and a list of type names in .NET 10 (Microsoft.NETCore.App.Ref + WindowsDesktop.App.Ref + Microsoft.Windows.Compatibility). This network use happens at image build only; analysis still runs with `--network none` |

**Python, framework-free (boundary test extended)**

| File | Change |
|---|---|
| `lma/adapters/dotnet/projects.py` (new) | Sidecar `projects[]` → Module / Package nodes, edges, `api_tags` |
| `lma/adapters/dotnet/sidecar.py`, `adapter.py` | Mode flag; read-only mount of the package cache |
| `lma/ingest/manifest.py`, `lma/ingest/git.py` | `history: full` option (no `--depth 1`) for churn |
| `lma/ingest/churn.py` (new) | Parses `git log --numstat` into per-file commits, lines added/deleted, authors and last change, within a time window |
| `lma/paths/b1_dotnet10/api_rules.yaml` + loader (new) | Rule pack data: namespace/type prefix → refactor or rewrite, with reason and replacement |
| `lma/planning/` (new; layer 5 in CLAUDE.md, a new package I'm proposing) | `triage.py`: method tags → project bucket + percentages. `hotspots.py`: iterative Tarjan SCC, fan-in/out, churn join, score. `report.py`: JSON + Markdown, rendered only from the JSON |
| `lma/graph/verify/` (new; layer 4) | `compiler.py`: graph edges vs sidecar verify output. `rebuild.py`: canonicalise + diff two builds, and IR vs Neo4j read-back |
| `lma/graph/build.py`, `lma/graph/store.py` | Wire Module / Package in; batched write-back of the properties above; canonical export |

**Elsewhere**

| File | Change |
|---|---|
| `lma/cli.py` (thin) | `lma triage -p <project> --solution <path.sln> [--explain <Project>]` and `lma verify-graph -p <project>` |
| `real-targets/orchard/manifest.yaml` + `EXPECTED.md` | Only facts I can check by hand, e.g. specific project references |
| `docs/triage-and-verification.md`, `DECISIONS.md` (D14 target, D15 compilation inputs, D16 bucket thresholds) | Method and results |
| `docs/evidence/triage/`, `docs/evidence/graph-verification/` | Run outputs plus the command that made each |

## Triage method (B1: .NET → .NET 10)

1. **Classify each method from the APIs it references.** Every external type a method
   references (now bound with real references) is checked against two sources:
   - the .NET 10 type list, and
   - `api_rules.yaml`.

   That gives each method one of these classes:

   | Class | When |
   |---|---|
   | **rewrite** | Web Forms (`System.Web.UI`), ASMX server, WCF hosting (ServiceHost, `.svc`), Remoting, EnterpriseServices, AppDomain creation, COM interop, or a binary-only DLL |
   | **refactor** | System.Web.Mvc / Http / HttpContext, EF6, System.Data.SqlClient, ConfigurationManager, BinaryFormatter, WinForms, WCF client, OWIN; also any type missing from .NET 10 that has no rule (reported as "unmapped") |
   | **reuse** | Everything else |

2. **Non-C# files count too.** `.aspx`, `.ascx`, `.master` and `.svc` lines count as
   rewrite. `.cshtml` and `Web.config` count as refactor.

3. **Project percentages.** Each project gets the share of method lines in each class.
   The three shares sum to 100.

4. **Project bucket.** Default thresholds (in config, printed in the report):

   | Bucket | Rule |
   |---|---|
   | rewrite | Project type is webforms or wcf-host, or rewrite ≥ 50% |
   | reuse | refactor + rewrite < 5% |
   | refactor | Otherwise |

5. **Reasons and human review.** Reasons are the top tags, with counts and file:line
   evidence. Web Forms, WCF server, COM and binary-only references set `needs_human`
   (CLAUDE.md "Do not").

6. **Bind coverage.** The share of references Roslyn bound is printed per project.
   Low coverage marks that project's triage as low confidence; it is not hidden.

## Hotspot method

- **Unit:** class. It is also rolled up to project.
- **Metrics:**

  | Metric | Definition |
  |---|---|
  | fan_in | Distinct caller classes |
  | fan_out | Distinct callee classes |
  | scc_size | Size of the class dependency cycle the class is in (1 = no cycle) |
  | churn | Commits touching the class's file(s), with lines changed |

- **Score:** the mean of the four percentile ranks.
- **Ranked list:** shows every raw value, so the ranking can be audited. The top 10%
  are marked for human review (default, in config).

## Graph verification method

1. **Compiler check.** Each .NET CALLS edge is re-resolved, at its evidence line, by
   the full per-project compilation. Outcomes:

   | Outcome | Meaning |
   |---|---|
   | confirmed | Same target |
   | contradicted | Different target, e.g. an overload or extension method that only real references reveal |
   | unverifiable | Did not bind; counted separately, never as confirmed |

   Also reported:
   - **missing:** the compiler found an in-source call the graph lacks.
   - **resolvable unresolved:** an UNRESOLVED edge the compiler can resolve. These
     are listed as candidates only; the edge is not changed.

   Result: confirmed share per edge type and per repo.

   Note: this is a stronger compilation from the same compiler, not an independent
   compiler. The report will say so.

2. **Second build diff.** Build the IR twice in separate processes with different
   `PYTHONHASHSEED`s, canonicalise (sorted ids, volatile fields dropped) and diff.
   Then diff the IR against the Neo4j read-back to check the loader.

3. **Out of scope for now.** The second-model spot-check is pending the Gemini
   decision. The runtime comparison needs a running app.

4. **Other edge types.** EXPOSES and READS/WRITES cannot be checked by a compiler;
   only the rebuild diff covers them. The report lists them as "not checked".

## Tests written first

**Unit (no services)**

1. Fixture solution `tests/fixtures/dotnet/legacy-solution/`, 4 tiny net48 projects,
   with the expected buckets written in its `EXPECTED.md`:

   | Project | Contents | Expected bucket |
   |---|---|---|
   | Core | BCL only | reuse |
   | Data | EF6 + SqlClient | refactor |
   | Api | Web API 2 | refactor |
   | Web | Web Forms page | rewrite |

   It also contains a class cycle, a binary-only HintPath DLL and an overload trap
   (an in-source method and a package extension method with the same name).

2. **`test_dotnet_projects.py`:** recorded sidecar fixture → Module, Package,
   CONTAINS and DEPENDS_ON edges; binary-only reference flagged; malformed csproj
   recorded as an error on that project, not a crash.

3. **`test_triage.py`:**
   - tags → classes → percentages that sum to 100
   - thresholds applied
   - `needs_human` set for Web Forms, WCF server, COM and binary-only
   - low bind coverage gives low confidence
   - deterministic order
   - fixture buckets match `EXPECTED.md`

4. **`test_hotspots.py`:**
   - Tarjan finds the planted cycle, including self-loops
   - fan-in/out counts
   - churn join
   - stable ranking with ties
   - raw values present

5. **`test_churn.py`:**
   - a recorded `--numstat` sample, covering renames, binary `-\t-` lines and the
     time window
   - a temporary 3-commit git repo

6. **`test_graph_verify_compiler.py`:**
   - confirmed / contradicted / unverifiable / missing counts on the fixture
   - the overload trap is reported as contradicted
   - UNRESOLVED edges are listed as candidates and left unchanged

7. **`test_graph_rebuild_diff.py`:**
   - volatile fields are ignored
   - a changed evidence line, an extra node and a dropped edge are each detected
   - two builds of demo-targets and the fixture are identical across hash seeds

8. **`test_triage_report.py`:** every number in the Markdown comes from the JSON;
   thresholds and evidence are printed.

9. **Bad input:**
   - unknown project
   - `--solution` outside the workspace is rejected
   - a missing package cache gives a clear message

10. **Framework-boundary test:** extended to `lma/planning` and `lma/graph/verify`.

**Integration (`make test-int`)**

- The sidecar's project and verify modes on the fixture match the recorded JSON,
  with `--network none` and a read-only mount.
- Ingest → triage → verify writes the properties to Neo4j, and a rerun is
  idempotent.

## Phases (one commit each; `make verify` green after each)

| Phase | Work |
|---|---|
| P0 | Fixture solution + `EXPECTED.md` + failing tests |
| P1 | Sidecar project mode + reference assemblies; record fixtures |
| P2 | Module / Package in the graph; `history: full` fetch; churn |
| P3 | Rule pack + triage + report |
| P4 | Hotspots |
| P5 | Sidecar verify mode + compiler check |
| P6 | Rebuild diff + Neo4j read-back |
| P7 | Run on Orchard and eshop-legacy; evidence; DECISIONS.md; README |

## Done means (checks you can run)

1. `make verify` passes, with more tests than the current 136.
2. `make roslyn && make up && make test-int` passes.
3. `uv run lma fetch real-targets/orchard`, then
   `git -C workspaces/orchard/<clone> rev-parse --is-shallow-repository` prints `false`.
4. `uv run lma ingest real-targets/orchard` prints Module and Package counts. The
   Module count equals the number of `.csproj` entries in `src/Orchard.sln` (this is
   checked by parsing the `.sln` separately).
5. `uv run lma triage -p orchard --solution src/Orchard.sln` writes `runs/triage-orchard-<ts>.{json,md}`:
   - every project in the solution has exactly one bucket
   - each project's percentages sum to 100 (±0.1)
   - reasons carry file:line evidence
   - bind coverage is shown per project
   - a ranked top-25 hotspot list shows raw values

   `--explain <Project>` prints the method tags behind that project's numbers.
6. `uv run lma verify-graph -p orchard` (and `-p eshop-legacy`) prints:
   - CALLS edges checked
   - confirmed %, with contradicted / unverifiable / missing counts
   - rebuild diff: 0 differences

   It writes `runs/verify-<project>-<ts>.json`. On the fixture, the planted overload
   trap is reported as contradicted.
7. The evidence files and the commands that made them are in `docs/evidence/`.
   Every number in the docs comes from those files.

## Decisions needed before P0

1. **Target:** Orchard 1.x (recommended), eshop-legacy, or DNN Platform?
2. **NuGet packages:** bind coverage needs the DLLs from `packages.config`.
   - Proposal: a separate restore step, `lma fetch --packages`, with network to
     nuget.org only. It writes `workspaces/<project>/packages/`, which analysis mounts
     read-only (still `--network none`).
   - Client work would use an internal mirror.
   - Without it, framework and project references still bind, but NuGet types do not,
     and coverage drops.
3. **Graph store (open decision):** this work writes new nodes and properties to
   Neo4j through `GraphStore`. Is it OK to build on Neo4j while the Postgres question
   is open?
4. **Second model (open decision):** the spot-check is left out until the Gemini
   decision. Confirm.
5. **Windows build host (open decision):** nothing here needs one, and I am not
   assuming one.

## Status (2026-12-06): done, with these deviations

Results: `docs/triage-and-verification.md`. Decisions: D14 to D17.

- **CLI form.** `lma triage` and `lma verify-graph` take a target directory or a manifest
  file (`lma triage real-targets/orchard --solution src/Orchard.sln`), not `-p <project>`.
  A project id alone does not say where the source is.
- **Check 4.** `lma ingest` reports 89 Modules, not 88: ingest covers every `.csproj` in
  the repo, and one (`Orchard.Messaging.Tests`) is not in `src/Orchard.sln`. Triage with
  `--solution` covers exactly the 88 (`real-targets/orchard/EXPECTED.md`).
- **Fixture.** There is no Web API 2 project, because it would need a NuGet package in the
  fixture. Shop.Data covers the refactor bucket instead.
- **Fixture hand counts.** Two hand counts in `EXPECTED.md` were wrong and were corrected,
  with a dated note: OrderStore spans lines 7-37, and Web.config has 10 lines. The buckets
  did not change.
- **Unplanned fixes.** Running on Orchard found 7 problems, listed in
  `docs/triage-and-verification.md`. All are fixed, with tests.
