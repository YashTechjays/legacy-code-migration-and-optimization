# Graph verification: legacy-solution

Generated 2026-12-05T20:38:47+00:00. Command: `lma verify-graph tests/fixtures/dotnet/legacy-solution.manifest.yaml --no-neo4j`.

## Compiler check: shop (commit `ab55d0b1cf63`)

CALLS edges re-resolved by Roslyn with one compilation per project and real references (.NET Framework 4.8 reference assemblies, restored NuGet DLLs, project references). Same compiler as the graph build, better inputs.

| Checked | Confirmed | Contradicted | Unverifiable | Confirmed share |
|---:|---:|---:|---:|---:|
| 8 | 7 | 1 | 0 | 87.5% |

In-source calls the compiler finds that the graph lacks: 0 (plus 0 whose caller or callee has no Function node). UNRESOLVED edges: 0, of which the compiler resolves 0 (candidates only; the graph is not changed).

Not checked by a compiler (structure or SQL/route facts): CONTAINS 41, DEPENDS_ON 16, EXPOSES 2, READS 1, WRITES 1.

Contradicted edges (1; first 1):

| Caller | Graph callee | Call site | Compiler says |
|---|---|---|---|
| `Shop.Web.Checkout::Page_Load` | `Shop.Common.Text::Slug` | Shop.Web/Checkout.aspx.cs:L17 | resolves to Shop.Common.Text::Slug declared in Shop.Web/Text.cs; the graph's node is in Shop.Core/Text.cs (one name defined more than once, merged into one node) |

## build A (seed 11) vs build B (seed 29)

Nodes 45 / 45, edges 70 / 70. Differences: **0**.


- shop: NuGet packages not restored: run `lma fetch <target> --packages`
