# Graph verification: ovl-legacy-solution

Generated 2026-12-07T20:25:10+00:00. Command: `lma verify-graph runs/ovl/targets/ovl-legacy-solution/manifest.yaml --solution Shop.sln`.

## Compiler check: shop (commit `4bd3bce24657`)

CALLS edges re-resolved by Roslyn with one compilation per project and real references (.NET Framework 4.8 reference assemblies, restored NuGet DLLs, project references). Same compiler as the graph build, better inputs.

| Checked | Confirmed | Contradicted | Unverifiable | Confirmed share |
|---:|---:|---:|---:|---:|
| 9 | 8 | 1 | 0 | 88.9% |

In-source calls the compiler finds that the graph lacks: 0 (plus 0 whose caller or callee has no Function node). UNRESOLVED edges: 0, of which the compiler resolves 0 (candidates only; the graph is not changed).

Edges the graph build could not bind (`arity`: the only overload that takes that many arguments): confirmed 1, contradicted 1, unverifiable 0 (included above).

Not checked by a compiler (structure or SQL/route facts): CONTAINS 42, DEPENDS_ON 16, EXPOSES 2, READS 1, WRITES 1.

Contradicted edges (1; first 1):

| Caller | Graph callee | Call site | Compiler says |
|---|---|---|---|
| `Shop.Web.Checkout::Page_Load(object,EventArgs)` | `Shop.Common.Text::Slug(string)` | Shop.Web/Checkout.aspx.cs:L17 | resolves to Shop.Common.Text::Slug(string) declared in Shop.Web/Text.cs; the graph's node is in Shop.Core/Text.cs (one name defined more than once, merged into one node); graph binding: arity |

## build A (seed 11) vs build B (seed 29)

Nodes 46 / 46, edges 72 / 72. Differences: **0**.


## IR vs Neo4j

Nodes 46 / 46, edges 72 / 72. Differences: **0**.


- shop: NuGet packages not restored: run `lma fetch <target> --packages`
