# Orchard CMS 1.x: facts to check `lma` against

Pinned commit `5953441c0b9ed91db83c7cd824aa13016f3c7940` (branch `dev`, 2026-10-22).
Every fact below was checked by hand on 2026-12-06 with `git` / `git grep` in the clone
(`workspaces/orchard/Orchard@dev`), not with `lma`. The command is given for each.

## Structure

| Fact | Value | How to check |
|---|---|---|
| Commits in history (needs `history: full`) | 11,875 | `git rev-list --count HEAD` |
| C# projects in `src/Orchard.sln` | 88 | `grep -o '"[^"]*\.csproj"' src/Orchard.sln \| sort -u \| wc -l` |
| `.csproj` files in the repo | 89 | `git ls-files '*.csproj' \| wc -l` |
| The one project not in the solution | `src/Orchard.Web/Modules/Orchard.JobsQueue/Tests/Orchard.Messaging.Tests.csproj` | compare the two lists |
| `.csproj` files with `<TargetFrameworkVersion>v4.8` | 89 | `git ls-files 'src/*.csproj' \| xargs grep -l 'TargetFrameworkVersion>v4.8<' \| wc -l` |
| `src/Orchard/packages.config` entries | 26 | `git grep -c '<package ' -- src/Orchard/packages.config` |

So `lma ingest` must report 89 .NET projects (every `.csproj`), and `lma triage
--solution src/Orchard.sln` must triage exactly 88.

## Traps that a parser has to get right

1. **Path case.** `src/Orchard.Tests.Modules/Orchard.Tests.Modules.csproj` line 323 references
   `..\Orchard.Web\Modules\Orchard.WarmUp\Orchard.Warmup.csproj`; the folder on disk is
   `Orchard.Warmup`. MSBuild on Windows ignores case. If the reference is lost,
   Orchard.Tests.Modules gets 38 errors (35 CS0246, 3 CS0234) naming `Orchard.Warmup` /
   `IWebDownloader`.
2. **Upper-case extension.** Four C# files end in `.CS`:
   `src/Orchard.Web/Modules/Orchard.Blogs/Routing/{ArchiveConstraint,IArchiveConstraint,IRsdConstraint,RsdConstraint}.CS`
   (`git ls-files | grep '\.CS$'`). They must be in the graph.
3. **Portable library references.** `Autofac` 3.5.2 (`src/Orchard/packages.config` line 4)
   references `mscorlib, Version=2.0.5.0, Retargetable=Yes`. Without desktop assembly
   unification every Autofac type fails with CS0012 (632 of them in Orchard.Framework).
4. **NuGet lib folder layouts**: `mono.csharp.4.0.0.143/lib/4.5/` (bare version),
   `orchard.mstranslittools.6.0.0/lib/MSTranslitTools.DLL` (root lib, upper-case extension).

## Human-review facts

| Fact | Where |
|---|---|
| WCF server hosting | `src/Orchard/Wcf/OrchardServiceHostFactory.cs:13` (`: ServiceHostFactory`) |
| .NET Remoting | `System.Runtime.Remoting` used in `src/Orchard/Environment/State/ContextState.cs`, `src/Orchard/Environment/WorkContextAccessor.cs`, `src/Orchard/Environment/IAssemblyNameResolver.cs`, `src/Tools/Orchard/Host/CommandHost.cs` (`git grep -l System.Runtime.Remoting -- '*.cs'`) |
| Web Forms types | `src/Orchard/Mvc/Html/FileRegistrationContext.cs` uses `System.Web.UI.TemplateControl` |
| `.aspx` pages | 5, all under `src/Orchard.Specs/Hosting/Simple.Web/` (`git ls-files '*.aspx'`) |
| Binary-only reference | `lib/sqlce/System.Data.SqlServerCe.dll`, from 6 `.csproj` files (`git grep -l SqlServerCe.dll -- '*.csproj'`); 5 are in the solution (Orchard.Core.Tests, Orchard.Tests.Modules, Orchard.Framework.Tests, Orchard.Projections.Tests, Orchard.Web), the sixth is Orchard.Messaging.Tests |

So, in the solution: Orchard.Framework must be flagged for remoting, wcf-server and
webforms; the `Orchard` command-line tool (src/Tools/Orchard) for remoting; Orchard.Specs
for webforms; the 5 projects above for a binary-only reference. That is 8 projects.

## Not hand-checkable

Percentages, hotspot scores and the share of call edges confirmed come from `lma` runs.
They are in `docs/evidence/`, with the commands that produced them.
