# Triage report and graph verification (build order 1 and 2)

Plan: `docs/plans/2026-12-06-triage-and-graph-verification.md`. Decisions: D14 to D17 in
`DECISIONS.md`. Every number below is copied from a file in `docs/evidence/triage/` or
`docs/evidence/graph-verification/`, and each file names the command and commit that
produced it.

## What was built

- **`lma triage <target> --solution <sln>`.** Classifies each project in one .NET Framework solution as reuse, refactor or rewrite for path B1 (.NET 10).
  - **Unit of measure:** lines. Each line belongs to the innermost method or type around it. Markup files (`.aspx`, `.cshtml`, `Web.config`, ...) count all their lines.
  - **What classifies a line:** the external APIs its code binds to, found by the Roslyn sidecar's new semantic mode. Rules: `lma/paths/b1_dotnet10/triage_rules.yaml`.
  - **Measured, not looked up in a table:** whether a framework type exists in .NET 10, and whether a NuGet package ships a .NET Standard 2.x or .NET 5+ build.
  - **Per project:** percentages, reasons with file:line examples, bind coverage, compiler errors, a confidence level, and human-review flags (Web Forms, WCF server, Remoting, COM, binary-only references).
  - **Coupling hotspots per class:** fan-in, fan-out, dependency-cycle size and git churn, ranked by mean percentile. The top 10% are marked for review.
  - **Output:** `runs/triage-<project>-<ts>.{md,json}`. The results are also written onto the graph (Module, Function and Class properties). `--explain <Project>` prints the method tags behind one project's numbers.
- **`lma verify-graph <target>`.** Three checks:
  - **Compiler check.** Every CALLS edge is resolved again by Roslyn: one compilation per project, with the real .NET Framework 4.8 reference assemblies, restored NuGet DLLs and project references. Each edge is confirmed, contradicted or unverifiable (with the reason). Calls the compiler finds that the graph lacks are reported too.
  - **Rebuild diff.** A second graph build in a fresh process, with a different hash seed, diffed against the first.
  - **Read-back diff.** Neo4j read back and diffed against the IR.
  - **Output:** the verdicts are written onto the CALLS edges. The report goes to `runs/verify-<project>-<ts>.{md,json}`.
- **Supporting pieces:**
  - `.sln`, `.csproj` and `packages.config` parsing. Module and Package nodes, with DEPENDS_ON edges, are now in the graph.
  - `lma fetch --packages`: restores NuGet `lib/` folders. Network goes to the feed only; analysis stays `--network none`.
  - `history: full` in a manifest, for churn.
  - A fixture solution with hand-counted answers: `tests/fixtures/dotnet/legacy-solution/EXPECTED.md`.

## Run it

```bash
make roslyn && make up
uv run lma fetch real-targets/orchard --packages      # full history + NuGet lib/ folders
uv run lma ingest real-targets/orchard
uv run lma triage real-targets/orchard --solution src/Orchard.sln [--explain Orchard.Warmup]
uv run lma verify-graph real-targets/orchard
# regression target and fixture
uv run lma triage real-targets/eshop-legacy --repo eshop-webforms --solution eShopLegacyWebForms.sln
uv run lma verify-graph real-targets/eshop-legacy
uv run lma verify-graph tests/fixtures/dotnet/legacy-solution.manifest.yaml --no-neo4j
```

## Results

### Orchard CMS 1.x (main target, commit `5953441c0b9e`)

Orchard is 88 projects, all `<TargetFrameworkVersion>v4.8`, with 11,875 commits of history.
Ingest: 89 .NET projects (the repo has one `.csproj` outside the solution), 139 packages,
22,202 nodes and 46,016 edges.

**Triage** (`docs/evidence/triage/orchard.md`):

| | Count | Share |
|---|---:|---:|
| Projects: refactor / reuse / rewrite | 87 / 1 / 0 | 98.9% / 1.1% / 0% |
| Lines: rewrite | 320 | 0.1% |
| Lines: refactor | 123,905 | 48.2% |
| Lines: reuse | 132,589 | 51.6% |
| Projects needing human review | 8 of 88 | |
| Low-confidence projects | 0 of 88 | |

- **Bind coverage.** 100% on every project except Orchard.Taxonomies (99.97%) and Orchard.Projections (99.99%). Themes has no C# code, so it has no coverage figure.
- **Compiler errors:** 0 in all 88 projects.
- **Largest refactor reasons, in lines:**
  - `aspnet-mvc`: 35,110
  - `package-no-netcore:NUnit` (NUnit 2.x): 35,061
  - `razor`: 25,369
  - `system-web`: 22,664
  - `package-no-netcore:Autofac` (Autofac 3.5): 12,423
  - `package-no-netcore:SpecFlow`: 8,368
  - `config`: 7,238

  A line with several tags counts under each of its tags, so these add up to more than the refactor total.
- **Human review: 8 projects**, all matching `real-targets/orchard/EXPECTED.md`:
  - Orchard.Framework: remoting, wcf-server, webforms
  - the `Orchard` command-line tool: remoting
  - Orchard.Specs: webforms, from its 5 `.aspx` test pages
  - 5 projects with the binary-only `System.Data.SqlServerCe.dll` reference
- **Hotspots:** 4,351 classes were scored and 436 marked for review. Churn comes from `git log --numstat` over all history (11,679 commits). 4 class cycles. The top of the list is `Orchard.ContentManagement.ContentExtensions`: fan-in 266, in a 2-class cycle, 22 commits.

**Reading the buckets.** On Orchard, the project bucket says little: almost every project is
an MVC 5 module, and any controller or view is refactor work, so 87 of 88 projects land in
"refactor". The line split (48.2% refactor, 51.6% reuse) and the per-project percentages are
the informative numbers. Whether the project thresholds should change is a question for
you (see "Open" below); they are flags (`--rewrite-pct`, `--reuse-max-pct`).

**Graph verification** (`docs/evidence/graph-verification/orchard.md`):

| CALLS checked | Confirmed | Contradicted | Unverifiable | Confirmed share |
|---:|---:|---:|---:|---:|
| 17,953 | 17,885 | 52 | 16 | 99.6% |

- **Contradicted (52):**
  - 39 resolve to a different in-source method. Mostly extension-method overloads: the graph picked `ICacheManager::Get` where the compiler picks `CacheManagerExtensions::Get` (17), and `IWorkContextAccessor::GetContext` against `WorkContextExtensions::GetContext` (7).
  - 13 resolve to a framework or package method that the graph build could not see, because it compiles with the core library only. For example, `LinkExtensions::ActionLink` in System.Web.Mvc.
- **Unverifiable (16):** the call does not bind even with the real references.
- **Missing:** 1,201 in-source calls the compiler finds that the graph lacks, plus 2,853 more whose caller or callee has no Function node. These are graph gaps: the build's call resolution has no references. The graph is not changed by verification.
- **UNRESOLVED:** 10 edges. The compiler resolves 0 of them; they are URLs built at runtime and an external host.
- **Rebuild diff:** 0 differences (22,202 nodes, 46,016 edges in both builds).
- **IR vs Neo4j:** 0 differences.

### eShopModernizing legacy apps (regression target, commit `63bc9ec4414d`)

**Triage** (`docs/evidence/triage/eshop-*.md`):

| Project | Rewrite | Refactor | Reuse | Bucket | Human review |
|---|---:|---:|---:|---|---|
| eShopLegacyWebForms | 54.5% | 30.9% | 14.6% | rewrite | webforms |
| eShopLegacyMVC | 0.0% | 84.0% | 16.0% | refactor | |
| eShopPorted | 0.0% | 29.6% | 70.4% | refactor | |
| eShopLegacy.Utilities | 0.0% | 77.8% | 22.2% | refactor | |
| WcfService1 | 18.4% | 33.1% | 48.5% | refactor | wcf-server |
| eShopWinForms | 0.0% | 64.6% | 35.4% | refactor | |

The clone is shallow, so churn is reported as **not measured**, not as zero.

**Graph verification** (`docs/evidence/graph-verification/eshop-legacy.md`):

- eshop-mvc: 95/95 confirmed.
- eshop-webforms: 53/53 confirmed.
- eshop-ntier: 44 of 52 confirmed (84.6%), 0 contradicted, 8 unverifiable, 20 missing.
  - **Unverifiable (8):** all are in `src/eShopWinForms/Helpers/*.cs`. Those files are on disk but not in `eShopWinForms.csproj`, so MSBuild never compiles them, while the graph parses every `.cs` file.
  - **Missing (20):** all are WCF client proxy calls (`base.Channel.X(...)` in `Reference.cs`). The graph build cannot resolve `ClientBase<T>.Channel` without the System.ServiceModel reference.
- **Rebuild diff and IR vs Neo4j:** 0 differences each (771 nodes, 1,247 edges).

### Fixture (`tests/fixtures/dotnet/legacy-solution`)

**Triage** matches `EXPECTED.md` exactly:

| Project | Result |
|---|---|
| Shop.Core | 100% reuse |
| Shop.Data | 83.9% refactor |
| Shop.Web | 59.5% rewrite, Web Forms and binary reference |
| Shop.Services | 71.4% rewrite, WCF server |

**Hotspots:** the PriceCalculator ↔ DiscountPolicy cycle is found.

**Verification:** 8 CALLS edges checked, 7 confirmed, 1 contradicted. The contradicted one is the planted trap: two `Shop.Common.Text::Slug` in different files, merged into one node. Rebuild diff: 0.

## Bugs found by running on Orchard (all fixed, with tests)

Running on a real 88-project solution found problems the fixture did not:

1. **Write-back.** Writing triage results to Neo4j failed with "Writing in read access mode". `set_node_props` reused a read-routed query. Covered by a new integration test, which fails without the fix.
2. **Portable libraries.** Autofac 3.5 references `mscorlib 2.0.5.0, Retargetable=Yes`. Without desktop assembly unification, which `csc` on Windows uses, there were 3,390 compiler errors in 15 projects, nearly all CS0012 and its cascades. After this fix, 61 errors remained in 5 projects; fixes 3 and 4 removed them.
3. **NuGet folder layouts.** `best_lib` missed `lib/4.5`, `lib/net`, `portable-net4+...` and upper-case `.DLL`. It also counted build- or tools-only packages as missing. 7 projects were wrongly "low confidence"; after the fix: 0.
4. **Path case.** `Orchard.WarmUp\Orchard.Warmup.csproj` against the `Orchard.Warmup/` folder. The project reference was dropped silently, which caused 38 errors. Paths from `.sln` and `.csproj` files now resolve case-insensitively, as MSBuild on Windows does. A reference that still does not resolve is now recorded as a project error, never dropped.
5. **Upper-case extension.** 4 `.CS` files in Orchard.Blogs were not in the graph, because the sidecar's file enumeration was case-sensitive.
6. **Stale cache.** The semantic cache did not change when the sidecar image was rebuilt. The image id is now part of the key.
7. **Rule pack v2.** `HtmlTextWriter` and `OutputCacheLocation` live in `System.Web.UI` but are not Web Forms. They are now "refactor"; before, they flagged Orchard.OutputCache and Orchard.Templates as Web Forms rewrites.

## What these numbers are not

- **Not independent proof.** The compiler check uses the same compiler as the graph build, with better inputs, so it catches wrong inputs and wrong name resolution, not compiler bugs. A second-model spot-check and a comparison with runtime calls were left out by decision (no second model is approved yet; nothing runs).
- **A line count, not an estimate of effort.** A refactor line in a Razor view and one in a DI container setup weigh the same.
- **Only checks that ran count.** Churn on a shallow clone is reported as not measured. A project with no semantic data, missing packages, missing project references or bind coverage under 90% is marked low confidence.

## Open

- **Project thresholds.** Keep "rewrite ≥ 50%, reuse < 5%", or add a finer project bucket for MVC-heavy solutions where nearly every project is refactor?
- **Missing edges.** Should ingest take CALLS edges from the semantic mode when packages are restored? That targets the 1,201 missing and 52 contradicted edges on Orchard (not measured yet). It is a graph-build change, so it is not done here.
